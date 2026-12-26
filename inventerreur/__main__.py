"""Interface en ligne de commande : python -m inventerreur <commande>."""

from __future__ import annotations

import argparse
import logging
from datetime import date
from pathlib import Path

from . import config


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="inventerreur", description="Contrôle qualité des données d'inventaire")
    sous = p.add_subparsers(dest="commande", required=True)

    g = sous.add_parser("generer", help="produit un inventaire de démonstration avec anomalies")
    g.add_argument("--sortie", default="donnees/inventaire.csv")
    g.add_argument("--date", default=date.today().isoformat())
    g.add_argument("--articles", type=int, default=400)
    g.add_argument("--taux", type=float, default=0.04, help="part de lignes à dégrader")
    g.add_argument("--graine", type=int, default=42)

    i = sous.add_parser("importer", help="charge un CSV dans la table source (MySQL, SQLite...)")
    i.add_argument("csv")
    i.add_argument("--base", required=True, help="URL SQLAlchemy de la base source")
    i.add_argument("--table", default=config.TABLE_SOURCE)

    c = sous.add_parser("controler", help="exécute une fois le flux de contrôle")
    c.add_argument("--source", default=config.SOURCE, help="chemin CSV ou URL SQLAlchemy")
    c.add_argument("--base", default=config.BASE_QC, help="base d'historisation des contrôles")
    c.add_argument("--rapports", default=str(config.DOSSIER_RAPPORTS))
    c.add_argument("--date", default=None, help="date d'inventaire à contrôler (source SQL)")
    c.add_argument("--arreter-si-bloquant", action="store_true")

    s = sous.add_parser("servir", help="déploie le flux planifié avec Prefect")
    s.add_argument("--cron", default=config.CRON)
    s.add_argument("--fuseau", default=config.FUSEAU)

    sous.add_parser("metabase", help="configure Metabase (compte, base MySQL, questions, tableau de bord)")

    a = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s - %(message)s")

    if a.commande == "generer":
        from .generateur import ecrire_csv, generer_inventaire

        df, injectes = generer_inventaire(date.fromisoformat(a.date), a.articles, a.taux, a.graine)
        Path(a.sortie).parent.mkdir(parents=True, exist_ok=True)
        ecrire_csv(df, a.sortie)
        print(f"{len(df)} lignes écrites dans {a.sortie} ({len(injectes)} défauts injectés)")
    elif a.commande == "importer":
        from .chargement import importer_csv_en_base

        print(f"{importer_csv_en_base(a.csv, a.base, a.table)} lignes importées dans {a.table}")
    elif a.commande == "controler":
        from .flux import controle_inventaire

        Path("donnees").mkdir(exist_ok=True)
        synthese = controle_inventaire(source=a.source, base=a.base, dossier=a.rapports, date_inventaire=a.date,
                                       arreter_si_bloquant=a.arreter_si_bloquant)
        return 2 if synthese["statut"] == "BLOQUANT" else 0
    elif a.commande == "servir":
        from .flux import servir

        servir(a.cron, a.fuseau)
    elif a.commande == "metabase":
        from .metabase import depuis_environnement

        print(f"Tableau de bord Metabase prêt (id {depuis_environnement()})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
