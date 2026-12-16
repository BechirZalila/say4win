"""Point d'entrée : `python -m say4win`."""

import argparse
import asyncio
import logging
import sys

from say4win import __version__
from say4win.application import RACCOURCI_PAR_DEFAUT, executer, preparer, voix_par_langue
from say4win.langues import LANGUES_PAR_DEFAUT, Detecteur
from say4win.lecture import SortieMiniaudio
from say4win.synthese import ErreurSynthese, lire


def main(argv: list[str] | None = None) -> int:
    analyseur = argparse.ArgumentParser(prog="say4win", description=__doc__)
    analyseur.add_argument("--version", action="version", version=f"say4win {__version__}")
    analyseur.add_argument("--dire", metavar="TEXTE", help="lit le texte puis s'arrête")
    analyseur.add_argument(
        "--voix", help="voix edge-tts unique pour tout le texte (sinon : voix par langue)"
    )
    analyseur.add_argument(
        "--debit", default="+0%", help="débit de --dire, par exemple --debit=-10%%"
    )
    analyseur.add_argument(
        "--raccourci", default=RACCOURCI_PAR_DEFAUT, help="raccourci global, ex. alt+esc"
    )
    arguments = analyseur.parse_args(argv)
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s : %(message)s")

    if arguments.dire is None:
        return executer(arguments.raccourci, arguments.voix)

    segments = preparer(
        arguments.dire, Detecteur(LANGUES_PAR_DEFAUT), voix_par_langue(arguments.voix)
    )
    try:
        asyncio.run(lire(segments, SortieMiniaudio(), debit=arguments.debit))
    except ErreurSynthese as erreur:
        print(f"say4win : {erreur}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
