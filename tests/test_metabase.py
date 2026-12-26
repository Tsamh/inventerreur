import json

import httpx
from sqlalchemy import create_engine, text

from inventerreur.controle import controler
from inventerreur.metabase import configurer, details_mysql, lire_questions
from inventerreur.rapport import indicateurs_entrepots
from inventerreur.stockage import enregistrer


def test_questions_lisibles_et_executables(tmp_path, inventaire_degrade):
    df, _ = inventaire_degrade
    r = controler(df)
    url = f"sqlite:///{tmp_path / 'qc.db'}"
    enregistrer(url, r, indicateurs_entrepots(df, r), "2026-12-26")
    questions = lire_questions()
    assert len(questions) == 7 and all(q.titre and q.sql.upper().startswith("SELECT") for q in questions)
    with create_engine(url).connect() as cnx:
        for q in questions:
            lignes = cnx.execute(text(q.sql)).fetchall()
            assert lignes, q.fichier


def test_details_mysql():
    d = details_mysql("mysql+pymysql://u:secret@mysql:3306/inventaire")
    assert (d["host"], d["port"], d["dbname"], d["user"], d["password"]) == ("mysql", 3306, "inventaire", "u",
                                                                              "secret")


def test_configuration_premier_lancement_puis_relance():
    etat = {"cartes": [], "tableaux": [], "setup": False, "bases": []}
    appels = []

    def repondre(req: httpx.Request) -> httpx.Response:
        corps = json.loads(req.content) if req.content else {}
        appels.append((req.method, req.url.path))
        chemin, m = req.url.path, req.method
        if chemin == "/api/session/properties":
            return httpx.Response(200, json={"setup-token": "tok", "has-user-setup": etat["setup"]})
        if chemin == "/api/setup":
            assert corps["token"] == "tok"
            etat["setup"] = True
            return httpx.Response(200, json={"id": "sess"})
        if chemin == "/api/session":
            return httpx.Response(200, json={"id": "sess2"})
        assert req.headers.get("X-Metabase-Session") in {"sess", "sess2"}
        if chemin == "/api/database" and m == "GET":
            return httpx.Response(200, json={"data": etat["bases"]})
        if chemin == "/api/database":
            etat["bases"].append({"id": 2, "name": corps["name"]})
            return httpx.Response(200, json={"id": 2})
        if chemin == "/api/card" and m == "GET":
            return httpx.Response(200, json=etat["cartes"])
        if chemin == "/api/card":
            etat["cartes"].append({"id": len(etat["cartes"]) + 10, "name": corps["name"]})
            return httpx.Response(200, json={"id": etat["cartes"][-1]["id"]})
        if chemin.startswith("/api/card/") and m == "PUT":
            return httpx.Response(200, json={})
        if chemin == "/api/dashboard" and m == "GET":
            return httpx.Response(200, json=etat["tableaux"])
        if chemin == "/api/dashboard":
            etat["tableaux"].append({"id": 5, "name": corps["name"]})
            return httpx.Response(200, json={"id": 5})
        if chemin == "/api/dashboard/5" and m == "PUT":
            assert len(corps["dashcards"]) == 7
            return httpx.Response(200, json={})
        return httpx.Response(404)

    def client():
        return httpx.Client(base_url="http://mb", transport=httpx.MockTransport(repondre))

    url = "mysql+pymysql://u:p@mysql:3306/inventaire"
    assert configurer("http://mb", "a@b.c", "x", url, client()) == 5
    assert len(etat["cartes"]) == 7 and len(etat["bases"]) == 1
    appels.clear()
    assert configurer("http://mb", "a@b.c", "x", url, client()) == 5
    assert ("POST", "/api/session") in appels and ("POST", "/api/card") not in appels
    assert len(etat["cartes"]) == 7 and len(etat["tableaux"]) == 1
