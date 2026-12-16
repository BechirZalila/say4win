"""Compile l'installateur Inno Setup à partir de dist/say4win (job `construction` de la CI).

    python installer/installateur.py      # après installer/construire.py

Produit dist/say4win-<version>-setup.exe. Inno Setup 6 est préinstallé sur l'image
windows-latest de GitHub Actions ; il n'est pas installé sur le poste (voir CLAUDE.md).
"""

import os
import subprocess
import sys
from pathlib import Path

DOSSIER = Path(__file__).resolve().parent
sys.path.insert(0, str(DOSSIER))
import outils  # noqa: E402

from say4win import __version__  # noqa: E402

EMPLACEMENTS_ISCC = [
    Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Inno Setup 6",
    Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Inno Setup 6",
]


def iscc() -> Path:
    """Compilateur d'Inno Setup : variable ISCC, sinon emplacements habituels."""
    if os.environ.get("ISCC"):
        return Path(os.environ["ISCC"])
    for dossier in EMPLACEMENTS_ISCC:
        if (dossier / "ISCC.exe").exists():
            return dossier / "ISCC.exe"
    raise SystemExit("ISCC.exe introuvable : l'installateur se compile dans la CI.")


def commande(compilateur: Path, racine: Path, icone: Path, version: str = __version__) -> list:
    numero = ".".join(str(n) for n in outils.version_windows(version))
    return [
        str(compilateur),
        "/Q",
        f"/DVersion={version}",
        f"/DVersionNum={numero}",
        f"/DSource={racine / 'dist' / 'say4win'}",
        f"/DIcone={icone}",
        f"/DLicence={racine / 'LICENSE'}",
        f"/O{racine / 'dist'}",
        str(DOSSIER / "say4win.iss"),
    ]


def compiler() -> Path:
    racine = outils.RACINE
    if not (racine / "dist" / "say4win" / "say4win.exe").exists():
        raise SystemExit("dist/say4win absent : lancer d'abord installer/construire.py.")
    icone = outils.ecrire_icone(racine / "build" / "say4win.ico")
    subprocess.run(commande(iscc(), racine, icone), check=True)
    return racine / "dist" / f"say4win-{__version__}-setup.exe"


if __name__ == "__main__":
    print(compiler())
