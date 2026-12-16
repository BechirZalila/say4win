"""Point d'entrée : `python -m say4win`."""

import argparse
import asyncio
import logging
import sys

from say4win import __version__
from say4win.lecture import SortieMiniaudio
from say4win.synthese import ErreurSynthese, lire

VOIX_PAR_DEFAUT = "fr-FR-DeniseNeural"


def main(argv: list[str] | None = None) -> int:
    analyseur = argparse.ArgumentParser(prog="say4win", description=__doc__)
    analyseur.add_argument("--version", action="version", version=f"say4win {__version__}")
    analyseur.add_argument("--dire", metavar="TEXTE", help="lit le texte puis s'arrête")
    analyseur.add_argument("--voix", default=VOIX_PAR_DEFAUT, help="voix edge-tts de --dire")
    analyseur.add_argument(
        "--debit", default="+0%", help="débit de --dire, par exemple --debit=-10%%"
    )
    arguments = analyseur.parse_args(argv)
    if arguments.dire is None:
        return 0

    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s : %(message)s")
    try:
        asyncio.run(
            lire([(arguments.dire, arguments.voix)], SortieMiniaudio(), debit=arguments.debit)
        )
    except ErreurSynthese as erreur:
        print(f"say4win : {erreur}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
