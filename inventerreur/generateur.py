"""Générateur d'un inventaire réaliste avec anomalies injectées et traçables.

Le jeu produit ressemble à un export d'ERP logistique : un relevé par article et
par entrepôt à une date donnée. Une part contrôlée des lignes reçoit des défauts
typiques (doublons, valeurs manquantes, stock négatif, réservé supérieur au stock,
codes mal formés, dates illisibles, prix incohérents...). La liste des défauts
injectés est renvoyée pour vérifier que le contrôle les retrouve tous.
"""

from __future__ import annotations

import random
from datetime import date, timedelta

import pandas as pd

from .referentiel import CATEGORIES, COLONNES, ENTREPOTS

NOMS = {
    "Alimentaire": ["Riz parfumé 25 kg", "Huile d'arachide 5 L", "Sucre en poudre 1 kg", "Lait en poudre 400 g",
                    "Pâtes 500 g", "Tomate concentrée 400 g", "Farine de mil 1 kg", "Café Touba 250 g"],
    "Boissons": ["Eau minérale 1,5 L", "Jus de bissap 1 L", "Jus de bouye 1 L", "Soda 33 cl", "Thé vert 200 g"],
    "Hygiène": ["Savon 200 g", "Lessive 1 kg", "Dentifrice 75 ml", "Gel douche 250 ml", "Eau de javel 1 L"],
    "Électroménager": ["Réfrigérateur 200 L", "Ventilateur sur pied", "Climatiseur 12000 BTU", "Mixeur 1,5 L",
                       "Télévision 43 pouces"],
    "Informatique": ["Ordinateur portable 15 pouces", "Clé USB 64 Go", "Imprimante laser", "Souris sans fil",
                     "Onduleur 1000 VA"],
    "Textile": ["Pagne wax 6 yards", "Boubou brodé", "T-shirt coton", "Drap 2 places", "Moustiquaire"],
    "Quincaillerie": ["Ciment 50 kg", "Tôle ondulée", "Peinture 20 L", "Cadenas", "Tuyau PVC 3 m"],
}

DEFAUTS = [
    "doublon",
    "sku_manquant",
    "quantite_manquante",
    "stock_negatif",
    "reserve_superieur",
    "sku_mal_forme",
    "entrepot_inconnu",
    "categorie_inconnue",
    "cout_hors_plage",
    "prix_inferieur_cout",
    "date_illisible",
    "sortie_future",
    "quantite_aberrante",
    "fournisseur_mal_forme",
]


def _catalogue(rng: random.Random, n_articles: int) -> list[dict]:
    articles = []
    compteurs = {c: 0 for c in CATEGORIES}
    for _ in range(n_articles):
        categorie = rng.choice(list(CATEGORIES))
        code, cmin, cmax = CATEGORIES[categorie]
        compteurs[categorie] += 1
        cout = round(rng.uniform(cmin, cmax) / 25) * 25
        articles.append({
            "sku": f"SKU-{code}-{compteurs[categorie]:05d}",
            "designation": rng.choice(NOMS[categorie]),
            "categorie": categorie,
            "cout_unitaire": float(cout),
            "prix_vente": float(round(cout * rng.uniform(1.12, 1.6) / 25) * 25),
            "fournisseur_id": f"FRN-{rng.randint(1, 60):03d}",
        })
    return articles


def generer_inventaire(
    jour: date | None = None,
    n_articles: int = 400,
    taux_anomalies: float = 0.04,
    graine: int = 42,
) -> tuple[pd.DataFrame, list[tuple[int, str]]]:
    """Renvoie (inventaire, défauts injectés sous forme [(index de ligne, type)])."""
    rng = random.Random(graine)
    jour = jour or date.today()
    articles = _catalogue(rng, n_articles)
    lignes = []
    for art in articles:
        for code in rng.sample(list(ENTREPOTS), rng.randint(1, 4)):
            stock = max(0, int(rng.gauss(400, 300))) if art["cout_unitaire"] < 50_000 else rng.randint(0, 60)
            lignes.append({
                "date_inventaire": jour.isoformat(),
                "entrepot_id": code,
                "sku": art["sku"],
                "designation": art["designation"],
                "categorie": art["categorie"],
                "quantite_stock": stock,
                "quantite_reservee": rng.randint(0, stock) if stock and rng.random() < 0.4 else 0,
                "seuil_reappro": rng.choice([10, 20, 50, 100, 200]),
                "cout_unitaire": art["cout_unitaire"],
                "prix_vente": art["prix_vente"],
                "date_derniere_sortie": (jour - timedelta(days=rng.randint(0, 120))).isoformat(),
                "fournisseur_id": art["fournisseur_id"],
                "emplacement": f"{rng.choice('ABCDEFGH')}{rng.randint(1, 40):02d}-{rng.randint(1, 12):02d}",
            })
    df = pd.DataFrame(lignes, columns=COLONNES).astype({"quantite_stock": "float", "quantite_reservee": "float",
                                                        "seuil_reappro": "float"})
    df = df.astype(object)

    n_defauts = max(len(DEFAUTS), int(len(df) * taux_anomalies)) if taux_anomalies > 0 else 0
    cibles = rng.sample(range(len(df)), n_defauts)
    injectes: list[tuple[int, str]] = []
    doublons = []
    for i, idx in enumerate(cibles):
        defaut = DEFAUTS[i % len(DEFAUTS)]
        ligne = df.loc[idx]
        if defaut == "doublon":
            doublons.append(ligne.copy())
        elif defaut == "sku_manquant":
            df.at[idx, "sku"] = None
        elif defaut == "quantite_manquante":
            df.at[idx, "quantite_stock"] = None
        elif defaut == "stock_negatif":
            df.at[idx, "quantite_stock"] = float(-rng.randint(1, 80))
            df.at[idx, "quantite_reservee"] = 0.0
        elif defaut == "reserve_superieur":
            df.at[idx, "quantite_reservee"] = float(ligne["quantite_stock"] + rng.randint(5, 50))
        elif defaut == "sku_mal_forme":
            df.at[idx, "sku"] = str(ligne["sku"]).replace("SKU-", "sku").lower()
        elif defaut == "entrepot_inconnu":
            df.at[idx, "entrepot_id"] = rng.choice(["MBR-01", "DKR-9", "dkr-01"])
        elif defaut == "categorie_inconnue":
            df.at[idx, "categorie"] = rng.choice(["Divers", "alimentaire", "N/A"])
        elif defaut == "cout_hors_plage":
            df.at[idx, "cout_unitaire"] = rng.choice([0.0, -500.0, 99_000_000.0])
            df.at[idx, "prix_vente"] = 150_000_000.0
        elif defaut == "prix_inferieur_cout":
            df.at[idx, "prix_vente"] = round(float(ligne["cout_unitaire"]) * 0.6, 2)
        elif defaut == "date_illisible":
            df.at[idx, "date_derniere_sortie"] = rng.choice(["31/02/2026", "hier", "2026-13-01"])
        elif defaut == "sortie_future":
            df.at[idx, "date_derniere_sortie"] = (jour + timedelta(days=rng.randint(3, 40))).isoformat()
        elif defaut == "quantite_aberrante":
            df.at[idx, "quantite_stock"] = float(rng.randint(80_000, 900_000))
        elif defaut == "fournisseur_mal_forme":
            df.at[idx, "fournisseur_id"] = rng.choice(["FRN-7", "frn-012", "FOURNISSEUR"])
        if defaut != "doublon":
            injectes.append((idx, defaut))
    if doublons:
        debut = len(df)
        df = pd.concat([df, pd.DataFrame(doublons)], ignore_index=True)
        injectes += [(debut + k, "doublon") for k in range(len(doublons))]
    return df, injectes


def ecrire_csv(df: pd.DataFrame, chemin) -> None:
    df.to_csv(chemin, index=False, encoding="utf-8")
