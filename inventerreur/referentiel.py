"""Référentiel métier : entrepôts, catégories et colonnes attendues."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Entrepot:
    code: str
    ville: str
    capacite: int  # nombre maximal d'unités stockables


ENTREPOTS = {
    e.code: e
    for e in (
        Entrepot("DKR-01", "Dakar", 400_000),
        Entrepot("DKR-02", "Diamniadio", 300_000),
        Entrepot("THS-01", "Thiès", 150_000),
        Entrepot("STL-01", "Saint-Louis", 120_000),
        Entrepot("KLK-01", "Kaolack", 120_000),
        Entrepot("ZIG-01", "Ziguinchor", 80_000),
    )
}

# catégorie -> (code SKU, coût unitaire min, coût unitaire max) en FCFA
CATEGORIES = {
    "Alimentaire": ("ALI", 150, 15_000),
    "Boissons": ("BOI", 200, 12_000),
    "Hygiène": ("HYG", 300, 20_000),
    "Électroménager": ("ELM", 15_000, 900_000),
    "Informatique": ("INF", 5_000, 1_500_000),
    "Textile": ("TEX", 1_000, 60_000),
    "Quincaillerie": ("QUI", 500, 150_000),
}

COLONNES = [
    "date_inventaire",
    "entrepot_id",
    "sku",
    "designation",
    "categorie",
    "quantite_stock",
    "quantite_reservee",
    "seuil_reappro",
    "cout_unitaire",
    "prix_vente",
    "date_derniere_sortie",
    "fournisseur_id",
    "emplacement",
]

COLONNES_NUMERIQUES = [
    "quantite_stock",
    "quantite_reservee",
    "seuil_reappro",
    "cout_unitaire",
    "prix_vente",
]

CLE = ["date_inventaire", "entrepot_id", "sku"]

REGEX_SKU = r"^SKU-[A-Z]{3}-\d{5}$"
REGEX_FOURNISSEUR = r"^FRN-\d{3}$"
REGEX_EMPLACEMENT = r"^[A-H]\d{2}-\d{2}$"
FORMAT_DATE = "%Y-%m-%d"
QUANTITE_MAX = 50_000
