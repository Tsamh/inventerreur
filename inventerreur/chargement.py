"""Chargement de l'inventaire depuis un fichier CSV ou une base relationnelle.

Les données sont lues en texte puis typées de façon tolérante : une valeur
numérique illisible devient manquante (elle sera signalée par les règles) et sa
valeur d'origine est conservée dans la colonne `<col>_brut` pour le rapport.
Chaque ligne reçoit un identifiant `ligne` (numéro de ligne dans la source).
"""

from __future__ import annotations

import re
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine, text

from .referentiel import COLONNES, COLONNES_NUMERIQUES

VIDES = {"", "na", "n/a", "null", "none", "nan", "-"}


def preparer(brut: pd.DataFrame) -> pd.DataFrame:
    df = brut.copy()
    df.columns = [str(c).strip().lower() for c in df.columns]
    for col in df.columns:
        if df[col].dtype == object:
            df[col] = df[col].map(lambda v: None if v is None or (isinstance(v, str) and v.strip().lower() in VIDES)
                                  else (v.strip() if isinstance(v, str) else v))
    for col in COLONNES_NUMERIQUES:
        if col in df.columns:
            converti = pd.to_numeric(df[col], errors="coerce")
            illisible = converti.isna() & df[col].notna()
            if illisible.any():
                df[f"{col}_brut"] = df[col].where(illisible)
            df[col] = converti.astype("float64")
    # numéro de ligne tel qu'un opérateur le verrait dans le fichier (en-tête = 1)
    df.insert(0, "ligne", range(2, len(df) + 2))
    return df


def lire_csv(chemin: str | Path) -> pd.DataFrame:
    brut = pd.read_csv(chemin, dtype=str, keep_default_na=False, encoding="utf-8-sig", sep=None, engine="python")
    return preparer(brut)


def lire_sql(url: str, table: str = "inventaire", date_inventaire: str | None = None) -> pd.DataFrame:
    """Lit un relevé d'inventaire ; sans date précisée, le plus récent présent dans la table."""
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", table):
        raise ValueError(f"Nom de table invalide : {table!r}")
    with create_engine(url).connect() as cnx:
        if date_inventaire is None:
            date_inventaire = cnx.execute(text(f"SELECT MAX(date_inventaire) FROM {table}")).scalar()
        requete = text(f"SELECT {', '.join(COLONNES)} FROM {table} WHERE date_inventaire = :d")
        brut = pd.read_sql(requete, cnx, params={"d": date_inventaire}, dtype=str)
    return preparer(brut)


def charger_source(source: str, table: str = "inventaire", date_inventaire: str | None = None) -> pd.DataFrame:
    """`source` est un chemin de CSV ou une URL SQLAlchemy (mysql+pymysql://..., sqlite:///...)."""
    if "://" in source:
        return lire_sql(source, table, date_inventaire)
    return lire_csv(source)


def importer_csv_en_base(chemin: str | Path, url: str, table: str = "inventaire") -> int:
    """Charge un export CSV brut dans la table source (simule l'alimentation par l'ERP)."""
    brut = pd.read_csv(chemin, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    brut = brut.replace({"": None})
    moteur = create_engine(url)
    brut.to_sql(table, moteur, if_exists="append", index=False, chunksize=1000)
    return len(brut)
