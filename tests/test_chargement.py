import pandas as pd
from sqlalchemy import create_engine

from inventerreur.chargement import charger_source, importer_csv_en_base, lire_csv, preparer
from inventerreur.generateur import ecrire_csv, generer_inventaire


def test_preparer_typage_tolerant():
    brut = pd.DataFrame({"SKU ": ["SKU-ALI-00001", " SKU-ALI-00002 ", "N/A"],
                         "quantite_stock": ["12", "douze", ""], "cout_unitaire": ["1500.5", "2000", "-"]})
    df = preparer(brut)
    assert list(df["ligne"]) == [2, 3, 4]
    assert df["sku"].tolist() == ["SKU-ALI-00001", "SKU-ALI-00002", None]
    assert df["quantite_stock"].iloc[0] == 12 and pd.isna(df["quantite_stock"].iloc[1])
    assert df["quantite_stock_brut"].iloc[1] == "douze" and pd.isna(df["quantite_stock_brut"].iloc[2])
    assert "cout_unitaire_brut" not in df


def test_csv_point_virgule(tmp_path):
    chemin = tmp_path / "inv.csv"
    chemin.write_text("sku;quantite_stock\nSKU-ALI-00001;5\n", encoding="utf-8")
    df = lire_csv(chemin)
    assert df.loc[0, "quantite_stock"] == 5


def test_aller_retour_base(tmp_path):
    df, _ = generer_inventaire(n_articles=30, graine=2)
    csv = tmp_path / "inv.csv"
    ecrire_csv(df, csv)
    url = f"sqlite:///{tmp_path / 'source.db'}"
    assert importer_csv_en_base(csv, url) == len(df)
    lu = charger_source(url, date_inventaire=df["date_inventaire"].iat[0])
    assert len(lu) == len(df)
    assert lu["quantite_stock"].dtype == "float64"
    assert charger_source(url, date_inventaire="1999-01-01").empty
    create_engine(url).dispose()
