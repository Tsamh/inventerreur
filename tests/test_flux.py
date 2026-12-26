import pytest

from inventerreur.generateur import ecrire_csv, generer_inventaire


@pytest.fixture(scope="module")
def prefect_local():
    from prefect.testing.utilities import prefect_test_harness

    with prefect_test_harness():
        yield


def test_flux_de_bout_en_bout(tmp_path, prefect_local):
    from inventerreur.flux import LotBloquant, controle_inventaire

    df, _ = generer_inventaire(n_articles=60, graine=11)
    csv = tmp_path / "inventaire.csv"
    ecrire_csv(df, csv)
    base = f"sqlite:///{tmp_path / 'qc.db'}"
    synthese = controle_inventaire(source=str(csv), base=base, dossier=str(tmp_path / "rapports"))
    assert synthese["statut"] in {"ALERTE", "BLOQUANT"} and synthese["nb_lignes"] == len(df)
    assert (tmp_path / "rapports").exists()

    df.loc[:, "quantite_stock"] = -5
    ecrire_csv(df, csv)
    with pytest.raises(LotBloquant):
        controle_inventaire(source=str(csv), base=base, dossier=str(tmp_path / "rapports"), arreter_si_bloquant=True)
