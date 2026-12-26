import os

import pytest

os.environ.setdefault("GX_ANALYTICS_ENABLED", "false")

from inventerreur.chargement import preparer  # noqa: E402
from inventerreur.generateur import generer_inventaire  # noqa: E402

ATTENDU = {
    "doublon": "DUP-01", "sku_manquant": "NUL-03", "quantite_manquante": "NUL-05", "stock_negatif": "VAL-01",
    "reserve_superieur": "COH-01", "sku_mal_forme": "FMT-01", "entrepot_inconnu": "REF-01",
    "categorie_inconnue": "REF-02", "cout_hors_plage": "VAL-05", "prix_inferieur_cout": "COH-02",
    "date_illisible": "FMT-05", "sortie_future": "COH-03", "quantite_aberrante": "VAL-02",
    "fournisseur_mal_forme": "FMT-02",
}


@pytest.fixture(scope="session")
def inventaire_degrade():
    df, injectes = generer_inventaire(n_articles=300, graine=7)
    return preparer(df), injectes


@pytest.fixture(scope="session")
def inventaire_sain():
    df, _ = generer_inventaire(n_articles=120, taux_anomalies=0, graine=3)
    return preparer(df)
