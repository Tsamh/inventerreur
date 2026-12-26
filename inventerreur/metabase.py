"""Configuration automatique de Metabase par son API REST.

Crée le compte administrateur au premier lancement, déclare la base MySQL des
contrôles, puis publie les questions SQL du dossier `questions/` sur un tableau
de bord « Qualité de l'inventaire ». Relancer le script met à jour les questions
existantes au lieu de les dupliquer.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

import httpx

DOSSIER_QUESTIONS = Path(__file__).parent / "questions"
NOM_BASE = "Qualité inventaire (MySQL)"
NOM_TABLEAU = "Qualité de l'inventaire"


@dataclass
class Question:
    fichier: str
    titre: str
    affichage: str
    position: tuple[int, int, int, int]  # ligne, colonne, largeur, hauteur
    sql: str


def lire_questions(dossier: Path = DOSSIER_QUESTIONS) -> list[Question]:
    questions = []
    for f in sorted(dossier.glob("*.sql")):
        texte = f.read_text(encoding="utf-8")
        entetes = dict(re.findall(r"^-- (\w+): (.+)$", texte, flags=re.M))
        sql = "\n".join(ligne for ligne in texte.splitlines() if not ligne.startswith("-- ")).strip()
        pos = tuple(int(v) for v in entetes.get("position", "0,0,12,6").split(","))
        questions.append(Question(f.name, entetes["titre"], entetes.get("affichage", "table"), pos, sql))
    return questions


def details_mysql(url: str) -> dict:
    u = urlparse(url)
    return {"host": u.hostname, "port": u.port or 3306, "dbname": u.path.lstrip("/"), "user": u.username,
            "password": u.password, "ssl": False, "additional-options": "allowPublicKeyRetrieval=true"}


class Metabase:
    def __init__(self, url: str, client: httpx.Client | None = None):
        self.http = client or httpx.Client(base_url=url.rstrip("/"), timeout=60)

    def _ok(self, r: httpx.Response) -> dict | list:
        r.raise_for_status()
        return r.json() if r.content else {}

    def connecter(self, email: str, mot_de_passe: str) -> None:
        proprietes = self._ok(self.http.get("/api/session/properties"))
        jeton = proprietes.get("setup-token")
        if jeton and not proprietes.get("has-user-setup"):
            rep = self._ok(self.http.post("/api/setup", json={
                "token": jeton,
                "user": {"email": email, "password": mot_de_passe, "first_name": "Admin", "last_name": "Qualité",
                         "site_name": "Inventerreur"},
                "prefs": {"site_name": "Inventerreur", "site_locale": "fr", "allow_tracking": False},
            }))
        else:
            rep = self._ok(self.http.post("/api/session", json={"username": email, "password": mot_de_passe}))
        self.http.headers["X-Metabase-Session"] = rep["id"]

    def base(self, url_mysql: str) -> int:
        bases = self._ok(self.http.get("/api/database"))
        bases = bases.get("data", bases) if isinstance(bases, dict) else bases
        for b in bases:
            if b["name"] == NOM_BASE:
                return b["id"]
        rep = self._ok(self.http.post("/api/database", json={
            "engine": "mysql", "name": NOM_BASE, "details": details_mysql(url_mysql), "is_full_sync": True}))
        return rep["id"]

    def question(self, q: Question, base_id: int, existantes: dict[str, int]) -> int:
        corps = {"name": q.titre, "display": q.affichage, "visualization_settings": {},
                 "dataset_query": {"type": "native", "database": base_id, "native": {"query": q.sql}},
                 "description": f"Généré depuis {q.fichier}"}
        if q.titre in existantes:
            self._ok(self.http.put(f"/api/card/{existantes[q.titre]}", json=corps))
            return existantes[q.titre]
        return self._ok(self.http.post("/api/card", json=corps))["id"]

    def tableau(self, cartes: list[tuple[int, Question]]) -> int:
        tableaux = self._ok(self.http.get("/api/dashboard"))
        ident = next((t["id"] for t in tableaux if t["name"] == NOM_TABLEAU), None)
        if ident is None:
            ident = self._ok(self.http.post("/api/dashboard", json={
                "name": NOM_TABLEAU, "description": "Résultats des contrôles qualité de l'inventaire"}))["id"]
        dashcards = [{"id": -(i + 1), "card_id": cid, "row": q.position[0], "col": q.position[1],
                      "size_x": q.position[2], "size_y": q.position[3]} for i, (cid, q) in enumerate(cartes)]
        self._ok(self.http.put(f"/api/dashboard/{ident}", json={"dashcards": dashcards}))
        return ident


def configurer(url_metabase: str, email: str, mot_de_passe: str, url_mysql: str,
               client: httpx.Client | None = None) -> int:
    mb = Metabase(url_metabase, client)
    mb.connecter(email, mot_de_passe)
    base_id = mb.base(url_mysql)
    existantes = {c["name"]: c["id"] for c in mb._ok(mb.http.get("/api/card"))}
    cartes = [(mb.question(q, base_id, existantes), q) for q in lire_questions()]
    return mb.tableau(cartes)


def depuis_environnement() -> int:
    """La base est vue par Metabase sous le nom de service Docker (mysql:3306)."""
    return configurer(os.getenv("METABASE_URL", "http://localhost:3000"), os.environ["METABASE_EMAIL"],
                      os.environ["METABASE_PASSWORD"], os.getenv("METABASE_BASE_URL", os.environ["QC_BASE_URL"]))
