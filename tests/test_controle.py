import pandas as pd
from conftest import ATTENDU

from inventerreur.chargement import preparer
from inventerreur.controle import controler


def test_tous_les_defauts_injectes_sont_detectes(inventaire_degrade):
    df, injectes = inventaire_degrade
    r = controler(df, source="test")
    a = r.anomalies.dropna(subset=["ligne"])
    trouves = set(zip(a["ligne"].astype(int), a["code_regle"]))
    manquants = [(i, d) for i, d in injectes if (i + 2, ATTENDU[d]) not in trouves]
    assert manquants == []
    assert r.statut == "ALERTE"
    assert 90 < r.score_qualite < 100
    assert r.statistiques["doublons"] == sum(d == "doublon" for _, d in injectes)
    assert set(a["entrepot_id"].dropna()) and a["sku"].notna().any()


def test_inventaire_sain(inventaire_sain):
    r = controler(inventaire_sain)
    assert r.anomalies.empty
    assert r.statut == "OK" and r.score_qualite == 100
    assert (r.resume["statut"] == "conforme").all()


def test_colonne_manquante_bloque_le_lot(inventaire_sain):
    r = controler(inventaire_sain.drop(columns=["cout_unitaire"]))
    statuts = r.resume.set_index("code_regle")["statut"]
    assert statuts["STR-01"] == "non conforme"
    assert statuts["VAL-05"] == "non évaluée" and statuts["COH-02"] == "non évaluée"
    assert r.statut == "BLOQUANT"


def test_valeur_illisible_et_capacite(inventaire_sain):
    brut = inventaire_sain.drop(columns=["ligne"]).astype(object)
    brut.loc[0, "quantite_stock"] = "beaucoup"
    brut.loc[1, "quantite_stock"] = 450_000
    r = controler(preparer(brut.astype(str)))
    codes = set(r.anomalies["code_regle"])
    assert {"TYP-01", "NUL-05", "VAL-02", "CAP-01"} <= codes
    typ = r.anomalies[r.anomalies["code_regle"] == "TYP-01"].iloc[0]
    assert typ["ligne"] == 2 and typ["valeur"] == "beaucoup"
    cap = r.anomalies[r.anomalies["code_regle"] == "CAP-01"].iloc[0]
    assert pd.isna(cap["ligne"]) and cap["entrepot_id"] == brut.loc[1, "entrepot_id"]


def test_part_critique_elevee_bloque(inventaire_sain):
    df = inventaire_sain.copy()
    df.loc[df.index[:20], "quantite_stock"] = -1.0
    assert controler(df).statut == "BLOQUANT"
