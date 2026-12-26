import json

from sqlalchemy import create_engine, text

from inventerreur.controle import controler
from inventerreur.rapport import ecrire_rapports, indicateurs_entrepots
from inventerreur.stockage import enregistrer, historique


def test_historisation_idempotente(tmp_path, inventaire_degrade):
    df, _ = inventaire_degrade
    r = controler(df, source="test")
    ind = indicateurs_entrepots(df, r)
    url = f"sqlite:///{tmp_path / 'qc.db'}"
    enregistrer(url, r, ind, "2026-12-26")
    enregistrer(url, r, ind, "2026-12-26")
    with create_engine(url).connect() as cnx:
        assert cnx.execute(text("select count(*) from qc_executions")).scalar() == 1
        assert cnx.execute(text("select count(*) from qc_anomalies")).scalar() == len(r.anomalies)
        assert cnx.execute(text("select count(*) from qc_resultats_regles")).scalar() == len(r.resume)
        assert cnx.execute(text("select count(*) from qc_entrepots")).scalar() == len(ind)
    h = historique(url)
    assert h.loc[0, "statut"] == r.statut and h.loc[0, "score_qualite"] == r.score_qualite


def test_indicateurs_entrepots(inventaire_sain):
    r = controler(inventaire_sain)
    ind = indicateurs_entrepots(inventaire_sain, r)
    assert ind["nb_lignes"].sum() == len(inventaire_sain)
    assert (ind["score_qualite"] == 100).all() and (ind["valeur_stock"] > 0).all()


def test_rapports(tmp_path, inventaire_degrade):
    df, _ = inventaire_degrade
    r = controler(df, source="<script>")
    chemins = ecrire_rapports(df, r, tmp_path)
    page = chemins["html"].read_text(encoding="utf-8")
    assert r.statut in page and "&lt;script&gt;" in page and "<script>" not in page
    resume = json.loads(chemins["resume"].read_text(encoding="utf-8"))
    assert resume["score_qualite"] == r.score_qualite and "DUP-01" in resume["regles_non_conformes"]
    assert chemins["anomalies"].read_bytes().startswith(b"\xef\xbb\xbf")
    assert "anomalies_entrepot_inconnu.csv" in chemins
