"""Outils de construction : icône, ressource de version, licences des dépendances.

Utilisés par `construire.py` et par la spécification PyInstaller ; testés dans
`tests/test_empaquetage.py`. Ne font pas partie de l'application installée.
"""

import hashlib
import importlib.metadata as metadata
import re
import shutil
import subprocess
import sys
from pathlib import Path

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

RACINE = Path(__file__).resolve().parent.parent
TAILLES_ICONE = [16, 20, 24, 32, 40, 48, 64, 128, 256]

# Bibliothèques LGPL : livrées en fichiers source dans le dossier de l'application, pour
# rester remplaçables (CONCEPTION.md, section 5).
MODULES_REMPLACABLES = ["edge_tts", "pystray"]

# lingua recompilé avec les seules langues proposées par le menu : 55 Mo de modèles au
# lieu de 302 Mo. Étiquette de lingua-rs qui correspond à lingua-language-detector 2.2.0.
LINGUA_DEPOT = "https://github.com/pemistahl/lingua-rs.git"
LINGUA_ETIQUETTE = "v1.8.0"
LINGUA_VERSION = "2.2.0"
# Code ISO 639-1 → option de compilation de lingua-rs.
NOMS_LINGUA = {
    "ar": "arabic",
    "de": "german",
    "en": "english",
    "es": "spanish",
    "fr": "french",
    "it": "italian",
    "ja": "japanese",
    "nl": "dutch",
    "pt": "portuguese",
    "ru": "russian",
    "tr": "turkish",
    "zh": "chinese",
}

_LICENCE = re.compile(r"(licen[cs]e|copying|notice|authors)", re.IGNORECASE)


def dependances(racine: str = "say4win") -> list[str]:
    """Distributions installées nécessaires à l'exécution de `racine` (elle comprise)."""
    vues: set[str] = set()
    pile = [canonicalize_name(racine)]
    while pile:
        nom = pile.pop()
        if nom in vues:
            continue
        vues.add(nom)
        for exigence in metadata.distribution(nom).requires or []:
            requise = Requirement(exigence)
            if requise.marker is None or requise.marker.evaluate({"extra": ""}):
                pile.append(canonicalize_name(requise.name))
    return sorted(vues)


def fichiers_licence(nom: str) -> list[Path]:
    """Fichiers de licence fournis par une distribution (dans son dossier dist-info)."""
    distribution = metadata.distribution(nom)
    trouves = []
    for fichier in distribution.files or []:
        chemin = str(fichier)
        if ".dist-info" in chemin and _LICENCE.search(chemin):
            trouves.append(Path(distribution.locate_file(fichier)))
    return trouves


def licence_declaree(nom: str) -> str:
    meta = metadata.distribution(nom).metadata
    texte = meta.get("License-Expression") or meta.get("License") or ""
    premiere = texte.strip().splitlines()[0] if texte.strip() else ""
    if premiere and len(premiere) <= 60:
        return premiere
    classifieurs = [c for c in meta.get_all("Classifier") or [] if c.startswith("License ::")]
    return classifieurs[0].split("::")[-1].strip() if classifieurs else "voir les fichiers"


def _fichiers_hors_distributions() -> dict[str, list[Path]]:
    """Licences des composants qui ne sont pas des distributions Python."""
    base = Path(sys.base_prefix)
    autres = {"python": [base / "LICENSE.txt"]}
    tcl = [base / "tcl" / "tcl8.6" / "license.terms", base / "tcl" / "tk8.6" / "license.terms"]
    autres["tcl-tk"] = [f for f in tcl if f.exists()]
    try:
        autres["pyinstaller"] = [
            f for f in fichiers_licence("pyinstaller") if f.name.upper().startswith("COPYING")
        ]
    except metadata.PackageNotFoundError:
        pass
    return {nom: fichiers for nom, fichiers in autres.items() if fichiers}


def copier_licences(destination: Path) -> list[str]:
    """Copie les licences dans `destination/<composant>/` et écrit un sommaire.

    Renvoie les composants copiés. Échoue si une dépendance n'a aucun fichier de licence.
    """
    destination.mkdir(parents=True, exist_ok=True)
    lignes = [
        "say4win bundles the following components, each under its own license.",
        "say4win itself is distributed under the MIT license (LICENSE, next to say4win.exe).",
        "",
        "edge-tts and pystray are licensed under the LGPL-3.0. They are shipped as",
        "plain Python source files in the _internal/edge_tts and _internal/pystray",
        "folders, which you may replace with modified versions.",
        "",
    ]
    copies = []
    for nom in dependances():
        fichiers = fichiers_licence(nom)
        if not fichiers:
            raise FileNotFoundError(f"Aucun fichier de licence pour {nom}")
        _copier(fichiers, destination / nom)
        version = metadata.version(nom)
        lignes.append(f"{nom} {version}: {licence_declaree(nom)}")
        copies.append(nom)
    for nom, fichiers in _fichiers_hors_distributions().items():
        _copier(fichiers, destination / nom)
        lignes.append(f"{nom}: see {nom}/")
        copies.append(nom)
    (destination / "README.txt").write_text("\n".join(lignes) + "\n", encoding="utf-8")
    return copies


def _copier(fichiers: list[Path], dossier: Path) -> None:
    dossier.mkdir(parents=True, exist_ok=True)
    for fichier in fichiers:
        cible = dossier / fichier.name
        # Deux fichiers de même nom (sous-dossiers différents) : on garde les deux.
        rang = 2
        while cible.exists():
            cible = dossier / f"{fichier.stem}-{rang}{fichier.suffix}"
            rang += 1
        shutil.copyfile(fichier, cible)


def version_windows(version: str) -> tuple[int, int, int, int]:
    """`0.1.0.dev0` → (0, 1, 0, 0) : quatre entiers pour la ressource de version."""
    nombres = [int(n) for n in re.findall(r"\d+", version.split(".dev")[0].split("+")[0])]
    nombres = (nombres + [0, 0, 0, 0])[:4]
    return (nombres[0], nombres[1], nombres[2], nombres[3])


def ecrire_icone(chemin: Path) -> Path:
    """Icône de l'application, toutes tailles, dessinée comme celle de la zone de notification."""
    from say4win.tray import image

    chemin.parent.mkdir(parents=True, exist_ok=True)
    grande = image("pret", 256)
    grande.save(chemin, format="ICO", sizes=[(t, t) for t in TAILLES_ICONE])
    return chemin


def options_lingua(langues) -> list[str]:
    """Options de compilation de lingua-rs pour le module Python limité à `langues`."""
    return [
        "python",
        "pyo3/extension-module",
        "pyo3/generate-import-lib",
        *sorted(NOMS_LINGUA[code] for code in langues),
    ]


def _executer(commande: list[str], **options) -> None:
    print("+", " ".join(commande), flush=True)
    subprocess.run(commande, check=True, **options)


def roue_lingua(dossier: Path, langues) -> Path:
    """Roue de lingua limitée à `langues`, compilée une fois puis gardée dans `dossier`."""
    options = options_lingua(langues)
    empreinte = hashlib.sha256(f"{LINGUA_ETIQUETTE}|{','.join(options)}".encode()).hexdigest()[:12]
    roues = dossier / f"lingua-{LINGUA_VERSION}-{empreinte}"
    existantes = sorted(roues.glob("lingua_language_detector-*.whl"))
    if existantes:
        return existantes[-1]
    sources = dossier / f"lingua-rs-{LINGUA_ETIQUETTE}"
    if not (sources / "Cargo.toml").exists():
        _executer(
            [
                "git",
                "clone",
                "--depth",
                "1",
                "--branch",
                LINGUA_ETIQUETTE,
                LINGUA_DEPOT,
                str(sources),
            ]
        )
    _executer(
        [
            sys.executable,
            "-m",
            "maturin",
            "build",
            "--release",
            "--no-default-features",
            "--features",
            ",".join(options),
            "--interpreter",
            sys.executable,
            "--out",
            str(roues),
        ],
        cwd=sources,
    )
    return sorted(roues.glob("lingua_language_detector-*.whl"))[-1]
