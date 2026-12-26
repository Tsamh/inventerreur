from datetime import date

from inventerreur.generateur import DEFAUTS, generer_inventaire
from inventerreur.referentiel import COLONNES


def test_colonnes_et_determinisme():
    a, inj_a = generer_inventaire(date(2026, 12, 1), n_articles=50, graine=1)
    b, inj_b = generer_inventaire(date(2026, 12, 1), n_articles=50, graine=1)
    assert list(a.columns) == COLONNES
    assert a.equals(b) and inj_a == inj_b
    assert (a["date_inventaire"] == "2026-12-01").all()


def test_chaque_type_de_defaut_est_injecte():
    _, injectes = generer_inventaire(n_articles=200, graine=5)
    assert {d for _, d in injectes} == set(DEFAUTS)


def test_sans_anomalie():
    _, injectes = generer_inventaire(n_articles=50, taux_anomalies=0)
    assert injectes == []
