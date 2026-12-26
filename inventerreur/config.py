"""Paramètres lus dans l'environnement (fichier .env chargé s'il existe)."""

from __future__ import annotations

import os
from pathlib import Path

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # pragma: no cover
    pass

SOURCE = os.getenv("INVENTAIRE_SOURCE", "donnees/inventaire.csv")
TABLE_SOURCE = os.getenv("INVENTAIRE_TABLE", "inventaire")
BASE_QC = os.getenv("QC_BASE_URL", "sqlite:///donnees/qualite.db")
DOSSIER_RAPPORTS = Path(os.getenv("QC_RAPPORTS", "rapports"))
CRON = os.getenv("QC_CRON", "0 6 * * *")
FUSEAU = os.getenv("QC_FUSEAU", "Africa/Dakar")
