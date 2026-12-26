"""Historisation des contrôles dans la base relationnelle (MySQL en production, SQLite en test).

Quatre tables alimentent le tableau de bord Metabase :
- qc_executions : une ligne par exécution (score, statut, volumes) ;
- qc_resultats_regles : le résultat de chaque règle à chaque exécution ;
- qc_anomalies : le détail ligne à ligne, exploitable par les équipes ;
- qc_entrepots : les indicateurs par entrepôt (qualité, valeur du stock, ruptures).
"""

from __future__ import annotations

import pandas as pd
from sqlalchemy import (Column, DateTime, Float, Integer, MetaData, String, Table, create_engine, delete, select)
from sqlalchemy.engine import Engine

meta = MetaData()

executions = Table(
    "qc_executions", meta,
    Column("execution_id", String(12), primary_key=True),
    Column("horodatage", DateTime, nullable=False, index=True),
    Column("date_inventaire", String(10), index=True),
    Column("source", String(255)),
    Column("nb_lignes", Integer),
    Column("nb_anomalies", Integer),
    Column("lignes_en_anomalie", Integer),
    Column("anomalies_critiques", Integer),
    Column("anomalies_majeures", Integer),
    Column("doublons", Integer),
    Column("score_qualite", Float),
    Column("statut", String(10)),
)

resultats_regles = Table(
    "qc_resultats_regles", meta,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("execution_id", String(12), index=True, nullable=False),
    Column("code_regle", String(10), nullable=False),
    Column("description", String(255)),
    Column("severite", String(10)),
    Column("statut", String(15)),
    Column("nb_controles", Integer),
    Column("nb_anomalies", Integer),
    Column("taux_anomalies", Float),
)

anomalies = Table(
    "qc_anomalies", meta,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("execution_id", String(12), index=True, nullable=False),
    Column("ligne", Integer),
    Column("code_regle", String(10), index=True),
    Column("severite", String(10)),
    Column("colonne", String(80)),
    Column("valeur", String(255)),
    Column("entrepot_id", String(20), index=True),
    Column("sku", String(40)),
    Column("description", String(255)),
)

entrepots = Table(
    "qc_entrepots", meta,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("execution_id", String(12), index=True, nullable=False),
    Column("entrepot_id", String(20)),
    Column("ville", String(60)),
    Column("nb_lignes", Integer),
    Column("lignes_en_anomalie", Integer),
    Column("score_qualite", Float),
    Column("valeur_stock", Float),
    Column("articles_sous_seuil", Integer),
    Column("articles_en_rupture", Integer),
)


def moteur(url: str) -> Engine:
    eng = create_engine(url, pool_pre_ping=True)
    meta.create_all(eng)
    return eng


def _enregistrements(df: pd.DataFrame) -> list[dict]:
    propre = df.astype(object).where(df.notna(), None)
    return propre.to_dict(orient="records")


def enregistrer(url: str, resultat, indicateurs: pd.DataFrame, date_inventaire: str | None = None) -> None:
    """Écrit une exécution complète dans une seule transaction (idempotent sur execution_id)."""
    eng = moteur(url)
    eid = resultat.execution_id
    with eng.begin() as cnx:
        for t in (anomalies, resultats_regles, entrepots, executions):
            cnx.execute(delete(t).where(t.c.execution_id == eid))
        cnx.execute(executions.insert(), [{
            "execution_id": eid,
            "horodatage": resultat.horodatage.replace(tzinfo=None),
            "date_inventaire": date_inventaire,
            "source": resultat.source[:255],
            "nb_lignes": resultat.nb_lignes,
            "nb_anomalies": len(resultat.anomalies),
            "lignes_en_anomalie": resultat.lignes_en_anomalie,
            "anomalies_critiques": resultat.statistiques.get("anomalies_critiques", 0),
            "anomalies_majeures": resultat.statistiques.get("anomalies_majeures", 0),
            "doublons": resultat.statistiques.get("doublons", 0),
            "score_qualite": resultat.score_qualite,
            "statut": resultat.statut,
        }])
        regles = resultat.resume.assign(execution_id=eid)
        cnx.execute(resultats_regles.insert(), _enregistrements(regles[[c.name for c in resultats_regles.c
                                                                         if c.name != "id"]]))
        if not resultat.anomalies.empty:
            anom = resultat.anomalies.copy()
            anom["valeur"] = anom["valeur"].astype("string").str.slice(0, 255)
            cnx.execute(anomalies.insert(), _enregistrements(anom[[c.name for c in anomalies.c if c.name != "id"]]))
        if not indicateurs.empty:
            ind = indicateurs.assign(execution_id=eid)
            cnx.execute(entrepots.insert(), _enregistrements(ind[[c.name for c in entrepots.c if c.name != "id"]]))


def historique(url: str, limite: int = 30) -> pd.DataFrame:
    eng = moteur(url)
    with eng.connect() as cnx:
        req = select(executions).order_by(executions.c.horodatage.desc()).limit(limite)
        return pd.read_sql(req, cnx)
