"""Télécharge ce que la CI a construit pour un commit poussé.

    python installer/recuperer.py                  # application de HEAD -> dist/say4win
    python installer/recuperer.py 79091a6          # application d'un autre commit
    python installer/recuperer.py --installateur   # installateur de HEAD -> dist/installateur
    python installer/recuperer.py --arm64          # idem pour ARM : dist/say4win-arm64,
                                                   # avec --installateur dist/installateur-arm64

La CI est la construction de référence : elle compile lingua avec Rust, lance PyInstaller
et teste l'exécutable. Le poste n'a besoin que de `gh` (GitHub CLI) connecté au dépôt.
"""

import json
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
FLUX = "tests.yml"


def _sortie(commande: list[str]) -> str:
    return subprocess.run(commande, check=True, capture_output=True, text=True).stdout.strip()


def commit_complet(reference: str, sortie: Callable[[list[str]], str] = _sortie) -> str:
    return sortie(["git", "rev-parse", reference])


def execution_reussie(commit: str, sortie: Callable[[list[str]], str] = _sortie) -> int | None:
    """Identifiant de la dernière exécution réussie de la CI pour ce commit, ou None."""
    texte = sortie(
        [
            "gh",
            "run",
            "list",
            "--workflow",
            FLUX,
            "--commit",
            commit,
            "--status",
            "success",
            "--limit",
            "1",
            "--json",
            "databaseId",
        ]
    )
    executions = json.loads(texte or "[]")
    return executions[0]["databaseId"] if executions else None


def dossier_par_defaut(architecture: str = "x64", installateur: bool = False) -> Path:
    nom = "installateur" if installateur else "say4win"
    return RACINE / "dist" / (nom if architecture == "x64" else f"{nom}-{architecture}")


def recuperer(
    reference: str = "HEAD",
    destination: Path = RACINE / "dist" / "say4win",
    sortie: Callable[[list[str]], str] = _sortie,
    artefact: str = "say4win",
    architecture: str = "x64",
) -> Path:
    commit = commit_complet(reference, sortie)
    # Les artefacts x64 gardent leur nom d'origine ; ceux d'ARM reçoivent un suffixe (CI).
    suffixe = "" if architecture == "x64" else f"-{architecture}"
    identifiant = execution_reussie(commit, sortie)
    if identifiant is None:
        raise SystemExit(
            f"Aucune construction réussie de la CI pour {commit[:7]} : pousser le commit, "
            "attendre la fin de la CI (gh run watch), puis relancer."
        )
    # Renommer d'abord : Windows refuse si un fichier est ouvert (application lancée), et
    # rien n'est supprimé ; un rmtree direct effacerait une partie du dossier avant d'échouer.
    ancien = destination.with_name(destination.name + ".ancien")
    if ancien.exists():
        shutil.rmtree(ancien)
    if destination.exists():
        try:
            destination.rename(ancien)
        except PermissionError as erreur:
            raise SystemExit(
                f"{destination} est en cours d'utilisation. "
                "Quitter say4win (menu de l'icône, Quitter) puis relancer."
            ) from erreur
    sortie(
        [
            "gh",
            "run",
            "download",
            str(identifiant),
            "--name",
            f"{artefact}-{commit}{suffixe}",
            "--dir",
            str(destination),
        ]
    )
    if ancien.exists():
        shutil.rmtree(ancien)
    return destination


if __name__ == "__main__":
    options = ("--installateur", "--arm64")
    arguments = [a for a in sys.argv[1:] if a not in options]
    reference = arguments[0] if arguments else "HEAD"
    architecture = "arm64" if "--arm64" in sys.argv[1:] else "x64"
    installateur = "--installateur" in sys.argv[1:]
    if _sortie(["git", "status", "--porcelain", "--untracked-files=no"]):
        print("Attention : modifications non commitées, absentes de la construction de la CI.")
    print(
        recuperer(
            reference,
            dossier_par_defaut(architecture, installateur),
            artefact="say4win-setup" if installateur else "say4win",
            architecture=architecture,
        )
    )
