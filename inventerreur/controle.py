"""Exécution des contrôles qualité et mise en forme des anomalies ligne à ligne."""

from __future__ import annotations

import logging
import os
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone

import pandas as pd

os.environ.setdefault("GX_ANALYTICS_ENABLED", "false")

import great_expectations as gx  # noqa: E402

from .referentiel import CLE, COLONNES_NUMERIQUES, ENTREPOTS  # noqa: E402
from .regles import CRITIQUE, MAJEURE, REGLES_PANDAS, Regle, regles_inventaire  # noqa: E402

log = logging.getLogger(__name__)

COLONNES_ANOMALIES = ["execution_id", "ligne", "code_regle", "severite", "colonne", "valeur", "entrepot_id", "sku",
                      "description"]
SEUIL_BLOQUANT = 0.05  # part de lignes en anomalie critique au-delà de laquelle le lot est bloqué


@dataclass
class ResultatControle:
    execution_id: str
    horodatage: datetime
    source: str
    nb_lignes: int
    resume: pd.DataFrame
    anomalies: pd.DataFrame
    statistiques: dict = field(default_factory=dict)

    @property
    def lignes_en_anomalie(self) -> int:
        return int(self.anomalies["ligne"].dropna().nunique())

    @property
    def score_qualite(self) -> float:
        """Pourcentage de lignes sans aucune anomalie."""
        if not self.nb_lignes:
            return 0.0
        return round(100 * (1 - self.lignes_en_anomalie / self.nb_lignes), 2)

    @property
    def statut(self) -> str:
        if self.anomalies.empty:
            return "OK"
        critiques = self.anomalies[self.anomalies["severite"] == CRITIQUE]
        structure = critiques["ligne"].isna().any()
        part = critiques["ligne"].dropna().nunique() / max(self.nb_lignes, 1)
        return "BLOQUANT" if structure or part > SEUIL_BLOQUANT else "ALERTE"


def _contexte():
    ctx = gx.get_context(mode="ephemeral")
    try:
        from great_expectations.data_context.types.base import ProgressBarsConfig

        ctx.variables.progress_bars = ProgressBarsConfig(globally=False)
    except Exception:  # pragma: no cover - selon la version
        pass
    return ctx


def _texte(v) -> str | None:
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return None
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def _valider_ge(df: pd.DataFrame, regles: list[Regle]) -> tuple[list[dict], list[dict]]:
    ctx = _contexte()
    actif = ctx.data_sources.add_pandas("inventaire").add_dataframe_asset("releve")
    lot = actif.add_batch_definition_whole_dataframe("lot").get_batch(batch_parameters={"dataframe": df})
    suite = gx.ExpectationSuite(name="inventaire")
    evaluables = {}
    resume, anomalies = [], []
    for r in regles:
        manquantes = [c for c in r.colonnes if c not in df.columns]
        if manquantes:
            resume.append({"code_regle": r.code, "description": r.description, "severite": r.severite,
                           "statut": "non évaluée", "nb_controles": 0, "nb_anomalies": 0})
            continue
        suite.add_expectation(r.attente)
        evaluables[r.code] = r
    suite = ctx.suites.add(suite)
    res = lot.validate(suite, result_format={"result_format": "COMPLETE", "unexpected_index_column_names": ["ligne"]})
    for item in res.results:
        r = evaluables[item.expectation_config.meta["code"]]
        info = item.result or {}
        erreur = (item.exception_info or {}).get("raised_exception")
        n_ko = int(info.get("unexpected_count") or (0 if item.success else 1))
        resume.append({"code_regle": r.code, "description": r.description, "severite": r.severite,
                       "statut": "erreur" if erreur else ("conforme" if item.success else "non conforme"),
                       "nb_controles": int(info.get("element_count") or len(df)), "nb_anomalies": n_ko})
        if item.success:
            continue
        index = info.get("unexpected_index_list")
        if not index:  # règle de niveau table
            detail = info.get("details") or info.get("observed_value")
            anomalies.append({"ligne": None, "code_regle": r.code, "severite": r.severite, "colonne": None,
                              "valeur": _texte(detail)[:250] if detail is not None else None,
                              "description": r.description})
            continue
        for elt in index:
            colonne = r.colonnes[0] if len(r.colonnes) == 1 else ",".join(r.colonnes)
            valeur = " | ".join(_texte(elt.get(c)) or "vide" for c in r.colonnes)
            anomalies.append({"ligne": int(elt["ligne"]), "code_regle": r.code, "severite": r.severite,
                              "colonne": colonne, "valeur": valeur, "description": r.description})
    return resume, anomalies


def _controles_pandas(df: pd.DataFrame) -> tuple[list[dict], list[dict]]:
    resume, anomalies = [], []

    def ajouter(code, lignes: pd.DataFrame, colonne, valeurs, n_controles):
        desc, sev = REGLES_PANDAS[code]
        resume.append({"code_regle": code, "description": desc, "severite": sev,
                       "statut": "non conforme" if len(lignes) else "conforme", "nb_controles": int(n_controles),
                       "nb_anomalies": int(len(lignes))})
        for (_, lg), v in zip(lignes.iterrows(), valeurs):
            anomalies.append({"ligne": None if pd.isna(lg.get("ligne")) else int(lg["ligne"]), "code_regle": code,
                              "severite": sev, "colonne": colonne, "valeur": v, "description": desc,
                              "entrepot_id": lg.get("entrepot_id")})

    if {"date_inventaire", "date_derniere_sortie"} <= set(df.columns):
        d_inv = pd.to_datetime(df["date_inventaire"], format="%Y-%m-%d", errors="coerce")
        d_sortie = pd.to_datetime(df["date_derniere_sortie"], format="%Y-%m-%d", errors="coerce")
        masque = d_sortie > d_inv
        ko = df[masque]
        ajouter("COH-03", ko, "date_derniere_sortie,date_inventaire",
                [f"{a} | {b}" for a, b in zip(ko["date_derniere_sortie"], ko["date_inventaire"])],
                (d_inv.notna() & d_sortie.notna()).sum())

    if {"entrepot_id", "quantite_stock"} <= set(df.columns):
        totaux = df[df["entrepot_id"].isin(ENTREPOTS)].groupby("entrepot_id")["quantite_stock"].sum()
        depasse = [(e, t) for e, t in totaux.items() if t > ENTREPOTS[e].capacite]
        lignes = pd.DataFrame({"ligne": [None] * len(depasse), "entrepot_id": [e for e, _ in depasse]})
        ajouter("CAP-01", lignes, "quantite_stock",
                [f"{int(t)} / {ENTREPOTS[e].capacite}" for e, t in depasse], len(totaux))

    bruts = [c for c in df.columns if c.endswith("_brut")]
    ko_lignes, ko_cols, ko_vals = [], [], []
    for c in bruts:
        for idx in df.index[df[c].notna()]:
            ko_lignes.append(idx)
            ko_cols.append(c.removesuffix("_brut"))
            ko_vals.append(str(df.at[idx, c]))
    sous = df.loc[ko_lignes]
    desc, sev = REGLES_PANDAS["TYP-01"]
    resume.append({"code_regle": "TYP-01", "description": desc, "severite": sev,
                   "statut": "non conforme" if ko_lignes else "conforme",
                   "nb_controles": len(df) * len([c for c in COLONNES_NUMERIQUES if c in df.columns]),
                   "nb_anomalies": len(ko_lignes)})
    for (_, lg), col, v in zip(sous.iterrows(), ko_cols, ko_vals):
        anomalies.append({"ligne": int(lg["ligne"]), "code_regle": "TYP-01", "severite": sev, "colonne": col,
                          "valeur": v, "description": desc})
    return resume, anomalies


def controler(df: pd.DataFrame, source: str = "inconnue", regles: list[Regle] | None = None) -> ResultatControle:
    """Applique toutes les règles à un inventaire préparé par `chargement.preparer`."""
    if "ligne" not in df.columns:
        df = df.copy()
        df.insert(0, "ligne", range(2, len(df) + 2))
    execution_id = uuid.uuid4().hex[:12]
    horodatage = datetime.now(timezone.utc).replace(microsecond=0)
    resume_ge, anom_ge = _valider_ge(df, regles or regles_inventaire())
    resume_pd, anom_pd = _controles_pandas(df)
    resume = pd.DataFrame(resume_ge + resume_pd)
    resume["taux_anomalies"] = (resume["nb_anomalies"] / resume["nb_controles"].clip(lower=1)).round(4)
    anomalies = pd.DataFrame(anom_ge + anom_pd)
    if anomalies.empty:
        anomalies = pd.DataFrame(columns=COLONNES_ANOMALIES)
    else:
        contexte = df.set_index("ligne")[[c for c in ("entrepot_id", "sku") if c in df.columns]]
        for c in ("entrepot_id", "sku"):
            connu = anomalies["ligne"].map(contexte[c]) if c in contexte else None
            anomalies[c] = anomalies[c].fillna(connu) if c in anomalies else connu
        anomalies["ligne"] = anomalies["ligne"].astype("Int64")
        anomalies["execution_id"] = execution_id
        anomalies = anomalies[COLONNES_ANOMALIES].sort_values(["ligne", "code_regle"], na_position="first")
        anomalies = anomalies.reset_index(drop=True)
    stats = {
        "regles_evaluees": int((~resume["statut"].isin(["non évaluée"])).sum()),
        "regles_conformes": int((resume["statut"] == "conforme").sum()),
        "anomalies_critiques": int((anomalies["severite"] == CRITIQUE).sum()),
        "anomalies_majeures": int((anomalies["severite"] == MAJEURE).sum()),
        "doublons": int(df.dropna(subset=CLE).duplicated(subset=CLE, keep="first").sum())
        if all(c in df.columns for c in CLE) else 0,
    }
    resultat = ResultatControle(execution_id, horodatage, source, len(df), resume.reset_index(drop=True),
                                anomalies, stats)
    log.info("Contrôle %s : %s lignes, %s anomalies, score %.2f %%, statut %s", execution_id, len(df),
             len(anomalies), resultat.score_qualite, resultat.statut)
    return resultat
