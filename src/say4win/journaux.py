"""Journaux : `%LOCALAPPDATA%\\say4win\\logs\\say4win.log` (CONCEPTION.md, 4.8).

Rotation à 1 Mo, trois fichiers en tout. Le texte lu n'y est jamais écrit, seulement sa
longueur et les langues détectées.
"""

import logging
import logging.handlers
import os
import sys
from pathlib import Path

NOM_FICHIER = "say4win.log"
TAILLE_MAX = 1_000_000
ANCIENS = 2  # say4win.log + say4win.log.1 + say4win.log.2
FORMAT = "%(asctime)s %(levelname)s %(name)s : %(message)s"


def dossier() -> Path:
    base = os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local"
    return Path(base) / "say4win" / "logs"


def configurer(repertoire: Path | None = None, niveau: int = logging.INFO) -> Path:
    """Dirige les journaux vers le fichier tournant (et la console si elle existe)."""
    repertoire = repertoire or dossier()
    repertoire.mkdir(parents=True, exist_ok=True)
    chemin = repertoire / NOM_FICHIER
    racine = logging.getLogger()
    for ancien in [h for h in racine.handlers if getattr(h, "_say4win", False)]:
        racine.removeHandler(ancien)
        ancien.close()
    fichier = logging.handlers.RotatingFileHandler(
        chemin, maxBytes=TAILLE_MAX, backupCount=ANCIENS, encoding="utf-8", delay=True
    )
    fichier.setFormatter(logging.Formatter(FORMAT))
    fichier._say4win = True
    racine.addHandler(fichier)
    # Avec pythonw (sans console), sys.stderr vaut None : pas de sortie console.
    if sys.stderr is not None:
        console = logging.StreamHandler()
        console.setLevel(logging.WARNING)
        console.setFormatter(logging.Formatter("%(levelname)s %(name)s : %(message)s"))
        console._say4win = True
        racine.addHandler(console)
    racine.setLevel(niveau)
    return chemin
