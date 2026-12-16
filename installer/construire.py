"""Construit l'application en mode dossier dans dist/say4win (job `construction` de la CI).

    python installer/construire.py

Les constructions se font dans la CI ; sur le poste, `installer/recuperer.py` télécharge
la construction d'un commit poussé (voir CLAUDE.md).

Étapes :
1. roue de lingua limitée aux langues du menu (compilée avec Rust, gardée dans build/) ;
2. environnement Python de construction build/env : say4win, cette roue, PyInstaller
   (l'environnement de développement garde le lingua complet) ;
3. PyInstaller (installer/say4win.spec) depuis cet environnement ;
4. licences des composants embarqués dans dist/say4win/licenses, LICENSE de say4win.

Si la compilation de lingua échoue sur le poste (un antivirus peut bloquer les programmes
de compilation de Rust), on récupère la roue compilée par la CI avant de relancer :

    gh run download --name lingua-roue --dir build
"""

import shutil
import subprocess
import sys
from pathlib import Path

DOSSIER = Path(__file__).resolve().parent
sys.path.insert(0, str(DOSSIER))
import outils  # noqa: E402

from say4win.menu import LANGUES_PROPOSEES  # noqa: E402


def environnement(build: Path, roue: Path) -> Path:
    """Python de build/env, avec say4win, la roue de lingua et PyInstaller."""
    env = build / "env"
    python = env / "Scripts" / "python.exe"
    if not python.exists():
        outils._executer([sys.executable, "-m", "venv", str(env)])
    outils._executer(
        [str(python), "-m", "pip", "install", "--quiet", "--upgrade", f"{outils.RACINE}[build]"]
    )
    outils._executer(
        [
            str(python),
            "-m",
            "pip",
            "install",
            "--quiet",
            "--force-reinstall",
            "--no-deps",
            str(roue),
        ]
    )
    return python


def construire() -> Path:
    racine = outils.RACINE
    build, dist = racine / "build", racine / "dist"
    roue = outils.roue_lingua(build, LANGUES_PROPOSEES)
    python = environnement(build, roue)
    outils._executer(
        [
            str(python),
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--clean",
            "--distpath",
            str(dist),
            "--workpath",
            str(build / "pyinstaller"),
            str(DOSSIER / "say4win.spec"),
        ]
    )
    application = dist / "say4win"
    licences = application / "licenses"
    if licences.exists():
        shutil.rmtree(licences)
    # Licences des versions réellement embarquées : lues dans l'environnement de construction.
    subprocess.run(
        [
            str(python),
            "-c",
            "import sys; sys.path.insert(0, sys.argv[1]); import outils; "
            "outils.copier_licences(__import__('pathlib').Path(sys.argv[2]))",
            str(DOSSIER),
            str(licences),
        ],
        check=True,
    )
    shutil.copyfile(racine / "LICENSE", application / "LICENSE")
    return application


if __name__ == "__main__":
    print(construire())
