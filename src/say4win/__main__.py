"""Point d'entrée : `python -m say4win`."""

import argparse
import asyncio
import logging
import sys
from pathlib import Path

from say4win import __version__
from say4win.application import executer, preparer, reglages_depuis
from say4win.i18n import t
from say4win.lecture import SortieMiniaudio
from say4win.parametres import Parametres
from say4win.synthese import ErreurSynthese, lire


def main(argv: list[str] | None = None) -> int:
    analyseur = argparse.ArgumentParser(prog="say4win", description=t("cli.description"))
    analyseur.add_argument("--version", action="version", version=f"say4win {__version__}")
    analyseur.add_argument("--dire", metavar="TEXTE", help=t("cli.dire"))
    analyseur.add_argument("--voix", help=t("cli.voix"))
    analyseur.add_argument("--debit", help=t("cli.debit"))
    analyseur.add_argument("--raccourci", help=t("cli.raccourci"))
    analyseur.add_argument("--parametres", type=Path, metavar="FICHIER", help=t("cli.parametres"))
    arguments = analyseur.parse_args(argv)

    if arguments.dire is None:
        # L'application configure ses journaux elle-même (fichier et console).
        return executer(arguments.parametres, arguments.raccourci, arguments.voix)

    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s : %(message)s")

    # Commande de démonstration : paramètres par défaut, sans lire ni créer le fichier.
    reglages = reglages_depuis(Parametres(), arguments.voix)
    segments = preparer(arguments.dire, reglages.detecteur, reglages.voix)
    try:
        asyncio.run(lire(segments, SortieMiniaudio(), debit=arguments.debit or reglages.debit))
    except ErreurSynthese as erreur:
        texte = t("notif.synthese_impossible", voix=erreur.voix)
        print(t("app.message", message=texte), file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
