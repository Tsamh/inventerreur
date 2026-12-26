"""Orchestration Prefect : charger, contrôler, historiser et publier le rapport d'anomalies."""

from __future__ import annotations


import pandas as pd
from prefect import flow, get_run_logger, task
from prefect.artifacts import create_markdown_artifact, create_table_artifact

from . import config
from .chargement import charger_source
from .controle import ResultatControle, controler
from .rapport import ecrire_rapports, indicateurs_entrepots
from .stockage import enregistrer


class LotBloquant(RuntimeError):
    """Levée quand l'option d'arrêt est active et que le lot ne doit pas être utilisé."""


@task(name="charger-inventaire", retries=2, retry_delay_seconds=30)
def charger(source: str, table: str, date_inventaire: str | None) -> pd.DataFrame:
    df = charger_source(source, table, date_inventaire)
    get_run_logger().info("%s lignes chargées depuis %s", len(df), source)
    return df


@task(name="controler-inventaire")
def valider(df: pd.DataFrame, source: str) -> ResultatControle:
    return controler(df, source=source)


@task(name="historiser-controle", retries=2, retry_delay_seconds=20)
def historiser(resultat: ResultatControle, indicateurs: pd.DataFrame, base: str, date_inventaire: str | None):
    enregistrer(base, resultat, indicateurs, date_inventaire)


@task(name="publier-rapport")
def publier(df: pd.DataFrame, resultat: ResultatControle, indicateurs: pd.DataFrame, dossier: str) -> str:
    chemins = ecrire_rapports(df, resultat, dossier, indicateurs)
    regles = resultat.resume[resultat.resume["statut"] == "non conforme"]
    create_table_artifact(
        key="regles-inventaire",
        table=regles[["code_regle", "description", "severite", "nb_anomalies"]].to_dict(orient="records"),
        description="Règles non conformes au dernier contrôle",
    )
    create_markdown_artifact(
        key="qualite-inventaire",
        markdown=(f"## Contrôle {resultat.execution_id} : {resultat.statut}\n\n"
                  f"- Score qualité : **{resultat.score_qualite:.2f} %**\n"
                  f"- Lignes contrôlées : {resultat.nb_lignes}\n"
                  f"- Lignes en anomalie : {resultat.lignes_en_anomalie}\n"
                  f"- Rapport : `{chemins['html']}`\n"),
        description="Synthèse du contrôle qualité de l'inventaire",
    )
    return str(chemins["html"])


@flow(name="controle-qualite-inventaire", log_prints=True)
def controle_inventaire(
    source: str | None = None,
    base: str | None = None,
    dossier: str | None = None,
    table: str | None = None,
    date_inventaire: str | None = None,
    arreter_si_bloquant: bool = False,
) -> dict:
    source = source or config.SOURCE
    base = base or config.BASE_QC
    dossier = dossier or str(config.DOSSIER_RAPPORTS)
    table = table or config.TABLE_SOURCE
    df = charger(source, table, date_inventaire)
    resultat = valider(df, source)
    indicateurs = indicateurs_entrepots(df, resultat)
    if date_inventaire is None and "date_inventaire" in df and df["date_inventaire"].notna().any():
        date_inventaire = str(df["date_inventaire"].mode().iat[0])
    historiser(resultat, indicateurs, base, date_inventaire)
    rapport = publier(df, resultat, indicateurs, dossier)
    synthese = {"execution_id": resultat.execution_id, "statut": resultat.statut,
                "score_qualite": resultat.score_qualite, "nb_lignes": resultat.nb_lignes,
                "nb_anomalies": len(resultat.anomalies), "rapport": rapport}
    print(f"Contrôle {resultat.execution_id} : {resultat.statut}, score {resultat.score_qualite:.2f} %, "
          f"{len(resultat.anomalies)} anomalies - rapport {rapport}")
    if arreter_si_bloquant and resultat.statut == "BLOQUANT":
        raise LotBloquant(f"Lot bloqué : {resultat.statistiques.get('anomalies_critiques')} anomalies critiques")
    return synthese


def servir(cron: str | None = None, fuseau: str | None = None) -> None:
    """Déploie le flux avec une planification cron (exécution quotidienne par défaut)."""
    from prefect.schedules import Cron

    controle_inventaire.serve(
        name="controle-quotidien",
        schedule=Cron(cron or config.CRON, timezone=fuseau or config.FUSEAU),
        tags=["qualite", "inventaire"],
    )


__all__ = ["controle_inventaire", "servir", "LotBloquant"]
