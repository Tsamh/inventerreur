"""Rapports d'anomalies destinés aux équipes opérationnelles (HTML, CSV par entrepôt, JSON)."""

from __future__ import annotations

import html
import json
from pathlib import Path

import pandas as pd

from .referentiel import ENTREPOTS

COULEURS = {"OK": "#1b7f3b", "ALERTE": "#b7791f", "BLOQUANT": "#c53030"}
LIBELLES = {"ligne": "Ligne", "code_regle": "Règle", "severite": "Sévérité", "colonne": "Colonne",
            "valeur": "Valeur constatée", "entrepot_id": "Entrepôt", "sku": "Article", "description": "Règle enfreinte"}


def indicateurs_entrepots(df: pd.DataFrame, resultat) -> pd.DataFrame:
    """Qualité et indicateurs métier par entrepôt du référentiel, calculés sur les lignes saines."""
    lignes_ko = set(resultat.anomalies["ligne"].dropna().astype(int))
    lignes = []
    for code, e in ENTREPOTS.items():
        sous = df[df.get("entrepot_id") == code] if "entrepot_id" in df else df.iloc[0:0]
        if sous.empty:
            continue
        ko = sous["ligne"].isin(lignes_ko)
        sain = sous[~ko]
        stock = pd.to_numeric(sain.get("quantite_stock"), errors="coerce")
        cout = pd.to_numeric(sain.get("cout_unitaire"), errors="coerce")
        seuil = pd.to_numeric(sain.get("seuil_reappro"), errors="coerce")
        lignes.append({
            "entrepot_id": code,
            "ville": e.ville,
            "nb_lignes": int(len(sous)),
            "lignes_en_anomalie": int(ko.sum()),
            "score_qualite": round(100 * (1 - ko.mean()), 2),
            "valeur_stock": float((stock * cout).sum()),
            "articles_sous_seuil": int(((stock <= seuil) & (stock > 0)).sum()),
            "articles_en_rupture": int((stock == 0).sum()),
        })
    return pd.DataFrame(lignes)


def _table(df: pd.DataFrame, max_lignes: int | None = None) -> str:
    if df.empty:
        return "<p class='vide'>Aucune ligne.</p>"
    vue = df.head(max_lignes) if max_lignes else df
    tete = "".join(f"<th>{html.escape(LIBELLES.get(c, c))}</th>" for c in vue.columns)
    corps = []
    for _, lg in vue.iterrows():
        cellules = []
        for c, v in lg.items():
            texte = "" if v is None or (not isinstance(v, str) and pd.isna(v)) else str(v)
            classe = f" class='sev-{texte}'" if c == "severite" else ""
            cellules.append(f"<td{classe}>{html.escape(texte)}</td>")
        corps.append("<tr>" + "".join(cellules) + "</tr>")
    suite = (f"<p class='vide'>{len(df) - len(vue)} lignes supplémentaires dans anomalies.csv.</p>"
             if len(df) > len(vue) else "")
    return f"<table><thead><tr>{tete}</tr></thead><tbody>{''.join(corps)}</tbody></table>{suite}"


def rapport_html(resultat, indicateurs: pd.DataFrame) -> str:
    r = resultat
    couleur = COULEURS.get(r.statut, "#444")
    regles = r.resume[["code_regle", "description", "severite", "statut", "nb_anomalies", "taux_anomalies"]].copy()
    ordre_statut = {"non conforme": 0, "erreur": 1, "non évaluée": 2, "conforme": 3}
    ordre_sev = {"critique": 0, "majeure": 1, "mineure": 2}
    regles = regles.assign(_s=regles["statut"].map(ordre_statut), _g=regles["severite"].map(ordre_sev))
    regles = regles.sort_values(["_s", "_g", "code_regle"]).drop(columns=["_s", "_g"])
    regles.columns = ["Règle", "Description", "Sévérité", "Statut", "Anomalies", "Taux"]
    regles["Taux"] = (regles["Taux"] * 100).round(2).astype(str) + " %"
    ind = indicateurs.copy()
    if not ind.empty:
        ind["valeur_stock"] = ind["valeur_stock"].map(lambda v: f"{v:,.0f} FCFA".replace(",", " "))
        ind.columns = ["Entrepôt", "Ville", "Lignes", "En anomalie", "Score qualité (%)", "Valeur du stock sain",
                       "Sous le seuil", "En rupture"]
    anomalies = r.anomalies.drop(columns=["execution_id"], errors="ignore")
    tuiles = [("Statut", r.statut), ("Score qualité", f"{r.score_qualite:.2f} %"), ("Lignes contrôlées", r.nb_lignes),
              ("Lignes en anomalie", r.lignes_en_anomalie), ("Anomalies critiques",
                                                              r.statistiques.get("anomalies_critiques", 0)),
              ("Doublons", r.statistiques.get("doublons", 0))]
    tuiles_html = "".join(f"<div class='tuile'><span>{html.escape(str(t))}</span><strong>{html.escape(str(v))}"
                          f"</strong></div>" for t, v in tuiles)
    return f"""<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8"><title>Contrôle qualité de l'inventaire - {r.execution_id}</title>
<style>
body{{font-family:Segoe UI,Arial,sans-serif;margin:2rem;color:#1a202c;background:#f7fafc}}
h1{{margin-bottom:.2rem}} .meta{{color:#4a5568}}
.badge{{display:inline-block;padding:.2rem .8rem;border-radius:1rem;color:#fff;background:{couleur};font-weight:600}}
.tuiles{{display:flex;gap:1rem;flex-wrap:wrap;margin:1.5rem 0}}
.tuile{{background:#fff;border:1px solid #e2e8f0;border-radius:.5rem;padding:.8rem 1.2rem;min-width:9rem}}
.tuile span{{display:block;color:#718096;font-size:.85rem}} .tuile strong{{font-size:1.4rem}}
table{{border-collapse:collapse;width:100%;background:#fff;margin-bottom:1.5rem;font-size:.9rem}}
th,td{{border:1px solid #e2e8f0;padding:.35rem .6rem;text-align:left}} th{{background:#edf2f7}}
.sev-critique{{color:#c53030;font-weight:600}} .sev-majeure{{color:#b7791f;font-weight:600}}
.sev-mineure{{color:#4a5568}} .vide{{color:#718096}}
</style></head><body>
<h1>Contrôle qualité de l'inventaire</h1>
<p class="meta">Exécution {r.execution_id} - {r.horodatage:%d/%m/%Y %H:%M} UTC - source : {html.escape(r.source)}
 - <span class="badge">{r.statut}</span></p>
<div class="tuiles">{tuiles_html}</div>
<h2>Par entrepôt</h2>{_table(ind)}
<h2>Résultat des règles</h2>{_table(regles)}
<h2>Anomalies à traiter</h2>{_table(anomalies, 300)}
</body></html>"""


def ecrire_rapports(df: pd.DataFrame, resultat, dossier: str | Path,
                    indicateurs: pd.DataFrame | None = None) -> dict[str, Path]:
    """Écrit le rapport d'une exécution dans `dossier/<date>_<id>/` et renvoie les chemins produits."""
    indicateurs = indicateurs_entrepots(df, resultat) if indicateurs is None else indicateurs
    cible = Path(dossier) / f"{resultat.horodatage:%Y-%m-%d_%H%M}_{resultat.execution_id}"
    cible.mkdir(parents=True, exist_ok=True)
    chemins = {"html": cible / "rapport.html", "anomalies": cible / "anomalies.csv", "resume": cible / "resume.json"}
    chemins["html"].write_text(rapport_html(resultat, indicateurs), encoding="utf-8")
    # point-virgule et BOM : le fichier s'ouvre directement dans Excel en français
    resultat.anomalies.to_csv(chemins["anomalies"], sep=";", index=False, encoding="utf-8-sig")
    for code, groupe in resultat.anomalies.groupby("entrepot_id"):
        nom = f"anomalies_{code}.csv" if code in ENTREPOTS else "anomalies_entrepot_inconnu.csv"
        chemin = cible / nom
        groupe.to_csv(chemin, sep=";", index=False, encoding="utf-8-sig",
                      mode="a" if chemin.exists() else "w", header=not chemin.exists())
        chemins[nom] = chemin
    resume = {
        "execution_id": resultat.execution_id,
        "horodatage": resultat.horodatage.isoformat(),
        "source": resultat.source,
        "statut": resultat.statut,
        "score_qualite": resultat.score_qualite,
        "nb_lignes": resultat.nb_lignes,
        "lignes_en_anomalie": resultat.lignes_en_anomalie,
        "statistiques": resultat.statistiques,
        "regles_non_conformes": resultat.resume.loc[resultat.resume["statut"] == "non conforme", "code_regle"].tolist(),
    }
    chemins["resume"].write_text(json.dumps(resume, ensure_ascii=False, indent=2), encoding="utf-8")
    return chemins
