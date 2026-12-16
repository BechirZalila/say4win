"""Point d'entrée : `python -m say4win`."""

import argparse

from say4win import __version__


def main(argv: list[str] | None = None) -> int:
    analyseur = argparse.ArgumentParser(prog="say4win", description=__doc__)
    analyseur.add_argument("--version", action="version", version=f"say4win {__version__}")
    analyseur.parse_args(argv)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
