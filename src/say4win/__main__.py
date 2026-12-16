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


def _flux(numero: int, mode: str):
    """Flux texte sur la sortie standard `numero` (1 ou 2) héritée du parent, ou None."""
    import ctypes
    import msvcrt

    # STD_OUTPUT_HANDLE = -11, STD_ERROR_HANDLE = -12
    kernel32 = ctypes.windll.kernel32
    kernel32.GetStdHandle.restype = ctypes.c_void_p
    poignee = kernel32.GetStdHandle(-10 - numero)
    if not poignee or poignee == ctypes.c_void_p(-1).value:
        return None
    try:
        descripteur = msvcrt.open_osfhandle(poignee, 0)
        return open(descripteur, mode, encoding="utf-8", errors="replace", closefd=False)
    except OSError:
        return None


def retablir_sorties() -> None:
    """Rend `print` utilisable dans l'exécutable fenêtré, qui n'a ni stdout ni stderr.

    Sortie redirigée (fichier, tube) : on l'utilise ; lancé depuis une console : on s'y
    rattache ; sinon : sortie vers nul, pour qu'aucune exception ne bloque le processus.
    """
    if sys.stdout is not None and sys.stderr is not None:
        return
    import ctypes
    import os

    sortie, erreur = _flux(1, "w"), _flux(2, "w")
    if (sortie is None or erreur is None) and ctypes.windll.kernel32.AttachConsole(-1):
        console = open("CONOUT$", "w", encoding="utf-8", errors="replace")
        sortie, erreur = sortie or console, erreur or console
    sys.stdout = sys.stdout or sortie or open(os.devnull, "w")
    sys.stderr = sys.stderr or erreur or open(os.devnull, "w")


def main(argv: list[str] | None = None) -> int:
    if argv is None:
        argv = sys.argv[1:]
    if argv:
        # Usage en ligne de commande ; sans argument, l'application ne touche à rien.
        retablir_sorties()
    analyseur = argparse.ArgumentParser(prog="say4win", description=t("cli.description"))
    analyseur.add_argument("--version", action="version", version=f"say4win {__version__}")
    analyseur.add_argument("--dire", metavar="TEXTE", help=t("cli.dire"))
    analyseur.add_argument("--voix", help=t("cli.voix"))
    analyseur.add_argument("--debit", help=t("cli.debit"))
    analyseur.add_argument("--raccourci", help=t("cli.raccourci"))
    analyseur.add_argument("--parametres", type=Path, metavar="FICHIER", help=t("cli.parametres"))
    analyseur.add_argument("--diagnostic", action="store_true", help=t("cli.diagnostic"))
    arguments = analyseur.parse_args(argv)

    if arguments.diagnostic:
        from say4win.diagnostic import diagnostiquer

        return diagnostiquer()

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
