"""Règles de validation de l'inventaire, exprimées en attentes great_expectations.

Chaque règle porte un code stable, une description lisible par les équipes
opérationnelles et une sévérité (critique, majeure, mineure). Les contrôles
transverses que great_expectations ne couvre pas sur un DataFrame (capacité des
entrepôts, date de sortie postérieure à l'inventaire) sont écrits en pandas
dans controle.py avec le même format de sortie.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import great_expectations.expectations as gxe

from .referentiel import (
    CATEGORIES,
    CLE,
    COLONNES,
    ENTREPOTS,
    FORMAT_DATE,
    QUANTITE_MAX,
    REGEX_EMPLACEMENT,
    REGEX_FOURNISSEUR,
    REGEX_SKU,
)

CRITIQUE, MAJEURE, MINEURE = "critique", "majeure", "mineure"


@dataclass
class Regle:
    code: str
    description: str
    severite: str
    attente: object
    colonnes: list[str] = field(default_factory=list)


def _r(code, description, severite, attente, *colonnes):
    attente.meta = {"code": code}
    return Regle(code, description, severite, attente, list(colonnes))


def regles_inventaire() -> list[Regle]:
    obligatoires = ["date_inventaire", "entrepot_id", "sku", "categorie", "quantite_stock", "cout_unitaire"]
    regles = [
        _r("STR-01", "Toutes les colonnes attendues sont présentes", CRITIQUE,
           gxe.ExpectTableColumnsToMatchSet(column_set=COLONNES, exact_match=False)),
        _r("STR-02", "Le fichier contient au moins une ligne", CRITIQUE,
           gxe.ExpectTableRowCountToBeBetween(min_value=1)),
        _r("DUP-01", "Un seul relevé par article, entrepôt et date", CRITIQUE,
           gxe.ExpectCompoundColumnsToBeUnique(column_list=CLE, ignore_row_if="any_value_is_missing"), *CLE),
    ]
    for i, col in enumerate(obligatoires, start=1):
        regles.append(_r(f"NUL-{i:02d}", f"La colonne {col} est renseignée", CRITIQUE if col in CLE else MAJEURE,
                         gxe.ExpectColumnValuesToNotBeNull(column=col), col))
    regles += [
        _r("VAL-01", "Le stock n'est pas négatif", CRITIQUE,
           gxe.ExpectColumnValuesToBeBetween(column="quantite_stock", min_value=0), "quantite_stock"),
        _r("VAL-02", f"Le stock reste plausible (au plus {QUANTITE_MAX} unités par emplacement)", MAJEURE,
           gxe.ExpectColumnValuesToBeBetween(column="quantite_stock", max_value=QUANTITE_MAX), "quantite_stock"),
        _r("VAL-03", "La quantité réservée est comprise entre 0 et le maximum plausible", MAJEURE,
           gxe.ExpectColumnValuesToBeBetween(column="quantite_reservee", min_value=0, max_value=QUANTITE_MAX),
           "quantite_reservee"),
        _r("VAL-04", "Le seuil de réapprovisionnement est compris entre 0 et 10 000", MINEURE,
           gxe.ExpectColumnValuesToBeBetween(column="seuil_reappro", min_value=0, max_value=10_000), "seuil_reappro"),
        _r("VAL-05", "Le coût unitaire est compris entre 1 et 5 000 000 FCFA", MAJEURE,
           gxe.ExpectColumnValuesToBeBetween(column="cout_unitaire", min_value=1, max_value=5_000_000),
           "cout_unitaire"),
        _r("COH-01", "La quantité réservée ne dépasse pas le stock", CRITIQUE,
           gxe.ExpectColumnPairValuesAToBeGreaterThanB(column_A="quantite_stock", column_B="quantite_reservee",
                                                       or_equal=True, ignore_row_if="either_value_is_missing"),
           "quantite_stock", "quantite_reservee"),
        _r("COH-02", "Le prix de vente n'est pas inférieur au coût unitaire", MAJEURE,
           gxe.ExpectColumnPairValuesAToBeGreaterThanB(column_A="prix_vente", column_B="cout_unitaire",
                                                       or_equal=True, ignore_row_if="either_value_is_missing"),
           "prix_vente", "cout_unitaire"),
        _r("REF-01", "L'entrepôt fait partie du référentiel", CRITIQUE,
           gxe.ExpectColumnValuesToBeInSet(column="entrepot_id", value_set=sorted(ENTREPOTS)), "entrepot_id"),
        _r("REF-02", "La catégorie fait partie du référentiel", MAJEURE,
           gxe.ExpectColumnValuesToBeInSet(column="categorie", value_set=sorted(CATEGORIES)), "categorie"),
        _r("FMT-01", "Le code article suit le format SKU-XXX-00000", MAJEURE,
           gxe.ExpectColumnValuesToMatchRegex(column="sku", regex=REGEX_SKU), "sku"),
        _r("FMT-02", "Le code fournisseur suit le format FRN-000", MINEURE,
           gxe.ExpectColumnValuesToMatchRegex(column="fournisseur_id", regex=REGEX_FOURNISSEUR), "fournisseur_id"),
        _r("FMT-03", "L'emplacement suit le format A00-00", MINEURE,
           gxe.ExpectColumnValuesToMatchRegex(column="emplacement", regex=REGEX_EMPLACEMENT), "emplacement"),
        _r("FMT-04", "La date d'inventaire est au format AAAA-MM-JJ", CRITIQUE,
           gxe.ExpectColumnValuesToMatchStrftimeFormat(column="date_inventaire", strftime_format=FORMAT_DATE),
           "date_inventaire"),
        _r("FMT-05", "La date de dernière sortie est une date valide au format AAAA-MM-JJ", MINEURE,
           gxe.ExpectColumnValuesToMatchStrftimeFormat(column="date_derniere_sortie", strftime_format=FORMAT_DATE),
           "date_derniere_sortie"),
    ]
    return regles


# Contrôles écrits en pandas (code, description, sévérité)
REGLES_PANDAS = {
    "COH-03": ("La date de dernière sortie n'est pas postérieure à la date d'inventaire", MAJEURE),
    "CAP-01": ("Le stock total de l'entrepôt ne dépasse pas sa capacité", MAJEURE),
    "TYP-01": ("Les quantités et les prix sont des nombres lisibles", MAJEURE),
}
