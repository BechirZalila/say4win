"""Empaquetage (étape 6).

Les tests sans marqueur vérifient les outils de construction. Ceux marqués `empaquetage`
vérifient l'application construite par `python installer/construire.py` (dossier
dist/say4win, ou celui de la variable SAY4WIN_DIST) ; ils sont exclus par défaut :
`pytest -m empaquetage` après la construction.
"""

import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "installer"))
import outils  # noqa: E402

from say4win import __version__  # noqa: E402


def test_dependances_d_execution_seulement():
    noms = outils.dependances()
    for attendu in ("say4win", "edge-tts", "pystray", "lingua-language-detector", "miniaudio"):
        assert attendu in noms
    for outil in ("pytest", "ruff", "pyinstaller"):
        assert outil not in noms


@pytest.mark.parametrize(
    ("version", "attendu"),
    [("0.1.0.dev0", (0, 1, 0, 0)), ("1.2.3", (1, 2, 3, 0)), ("2.0", (2, 0, 0, 0))],
)
def test_version_windows(version, attendu):
    assert outils.version_windows(version) == attendu


def test_icone_toutes_tailles(tmp_path):
    chemin = outils.ecrire_icone(tmp_path / "say4win.ico")
    with Image.open(chemin) as icone:
        assert {t for t, _ in icone.info["sizes"]} == set(outils.TAILLES_ICONE)


def test_lingua_compile_avec_les_langues_du_menu():
    from say4win.menu import LANGUES_PROPOSEES

    assert set(outils.NOMS_LINGUA) == set(LANGUES_PROPOSEES)
    options = outils.options_lingua(LANGUES_PROPOSEES)
    assert "python" in options
    assert {"french", "english", "arabic"} <= set(options)
    assert len(options) == 3 + len(LANGUES_PROPOSEES)


def test_lingua_version_installee_correspond_a_l_etiquette():
    # La roue réduite est compilée depuis l'étiquette de lingua-rs de cette version.
    import importlib.metadata

    assert importlib.metadata.version("lingua-language-detector") == outils.LINGUA_VERSION


def verifier_licences(dossier: Path, composants=("python", "pyinstaller", "tcl-tk")) -> None:
    sommaire = (dossier / "README.txt").read_text(encoding="utf-8")
    for nom in outils.dependances():
        assert any((dossier / nom).iterdir()), nom
        assert nom in sommaire
    # Textes LGPL et GPL des bibliothèques LGPL.
    assert "LESSER GENERAL PUBLIC LICENSE" in (dossier / "pystray" / "COPYING.LGPL").read_text(
        encoding="utf-8"
    )
    textes_edge = " ".join(
        f.read_text(encoding="utf-8", errors="replace") for f in (dossier / "edge-tts").iterdir()
    )
    assert "LESSER GENERAL PUBLIC LICENSE" in textes_edge
    assert "GNU GENERAL PUBLIC LICENSE" in textes_edge
    for composant in composants:
        assert any((dossier / composant).iterdir()), composant


def test_copier_licences(tmp_path):
    copies = outils.copier_licences(tmp_path / "licenses")
    assert "edge-tts" in copies and "pystray" in copies
    # PyInstaller n'est installé que pour la construction (extra « build »).
    composants = ["python", "tcl-tk"]
    if importlib.util.find_spec("PyInstaller") is not None:
        composants.append("pyinstaller")
    verifier_licences(tmp_path / "licenses", composants)


# Application construite


DIST = Path(os.environ.get("SAY4WIN_DIST", RACINE / "dist" / "say4win"))
EXE = DIST / "say4win.exe"


def lancer(*arguments: str) -> subprocess.CompletedProcess:
    if not EXE.exists():
        pytest.fail(f"{EXE} absent : lancer d'abord python installer/construire.py")
    return subprocess.run(
        [str(EXE), *arguments], capture_output=True, text=True, encoding="utf-8", timeout=120
    )


@pytest.mark.empaquetage
def test_exe_version():
    resultat = lancer("--version")
    assert resultat.returncode == 0, resultat.stderr
    assert resultat.stdout.strip() == f"say4win {__version__}"


@pytest.mark.empaquetage
def test_exe_de_l_architecture_de_la_construction():
    from say4win import mises_a_jour

    # En-tête PE : champ Machine, juste après la signature « PE\0\0 ».
    donnees = EXE.read_bytes()[:4096]
    decalage = int.from_bytes(donnees[0x3C:0x40], "little")
    machine = int.from_bytes(donnees[decalage + 4 : decalage + 6], "little")
    attendu = {"x64": 0x8664, "arm64": 0xAA64}[mises_a_jour.architecture_courante()]
    assert machine == attendu


@pytest.mark.empaquetage
def test_exe_diagnostic():
    resultat = lancer("--diagnostic")
    assert resultat.returncode == 0, resultat.stdout + resultat.stderr
    assert resultat.stdout.count("ok ") == 6, resultat.stdout


@pytest.mark.empaquetage
def test_exe_nom_affiche_par_windows():
    import win32api

    def champ(nom):
        return win32api.GetFileVersionInfo(str(EXE), rf"\StringFileInfo\040904B0\{nom}")

    assert champ("FileDescription") == "say4win"
    assert champ("ProductName") == "say4win"
    assert champ("FileVersion") == __version__


@pytest.mark.empaquetage
def test_exe_traductions_embarquees():
    for langue in ("fr", "en"):
        assert (DIST / "_internal" / "say4win" / "i18n" / f"{langue}.json").exists()


@pytest.mark.empaquetage
@pytest.mark.parametrize("module", outils.MODULES_REMPLACABLES)
def test_bibliotheques_lgpl_remplacables(module):
    # Fichiers source à côté de l'exécutable, pas dans l'archive interne de PyInstaller.
    assert (DIST / "_internal" / module / "__init__.py").exists()


@pytest.mark.empaquetage
def test_licences_livrees():
    assert (DIST / "LICENSE").read_text(encoding="utf-8").startswith("MIT License")
    verifier_licences(DIST / "licenses")


def taille_mo(chemin: Path) -> float:
    return sum(f.stat().st_size for f in chemin.rglob("*") if f.is_file()) / 1e6


@pytest.mark.empaquetage
def test_taille_reduite():
    # lingua complet : 291 Mo ; limité aux 12 langues du menu : environ 55 Mo.
    assert taille_mo(DIST / "_internal" / "lingua") < 80
    assert taille_mo(DIST) < 130
    for inutile in ("_avif", "_imagingft", "_webp", "_imagingcms"):
        assert not list((DIST / "_internal" / "PIL").glob(f"{inutile}*.pyd")), inutile
    assert not (DIST / "_internal" / "_tcl_data" / "tzdata").exists()


# Récupération de la construction de la CI


class FausseConsole:
    def __init__(self, executions="[]"):
        self.executions = executions
        self.commandes = []

    def __call__(self, commande):
        self.commandes.append(commande)
        if commande[:2] == ["git", "rev-parse"]:
            return "a" * 40
        if commande[:3] == ["gh", "run", "list"]:
            return self.executions
        return ""


def test_recuperer_telecharge_l_artefact_du_commit(tmp_path):
    import recuperer

    console = FausseConsole('[{"databaseId": 42}]')
    (tmp_path / "say4win").mkdir()
    (tmp_path / "say4win" / "ancien.txt").write_text("x")
    recuperer.recuperer("HEAD", tmp_path / "say4win", console)
    liste, telechargement = console.commandes[1], console.commandes[2]
    assert liste[liste.index("--commit") + 1] == "a" * 40
    assert liste[liste.index("--status") + 1] == "success"
    assert telechargement[:4] == ["gh", "run", "download", "42"]
    assert telechargement[telechargement.index("--name") + 1] == "say4win-" + "a" * 40
    # L'ancienne construction est retirée (la fausse console ne télécharge rien).
    assert not (tmp_path / "say4win").exists()
    assert not (tmp_path / "say4win.ancien").exists()


def test_recuperer_sans_construction_reussie(tmp_path):
    import recuperer

    with pytest.raises(SystemExit, match="Aucune construction"):
        recuperer.recuperer("HEAD", tmp_path / "say4win", FausseConsole("[]"))


def test_recuperer_pendant_que_l_application_tourne(tmp_path, monkeypatch):
    import recuperer

    def verrouille(_chemin, _cible):
        raise PermissionError(5, "Accès refusé")

    (tmp_path / "say4win").mkdir()
    (tmp_path / "say4win" / "say4win.exe").write_text("x")
    monkeypatch.setattr(Path, "rename", verrouille)
    with pytest.raises(SystemExit, match="Quitter say4win"):
        recuperer.recuperer("HEAD", tmp_path / "say4win", FausseConsole('[{"databaseId": 1}]'))
    # Rien n'a été supprimé.
    assert (tmp_path / "say4win" / "say4win.exe").exists()


def test_recuperer_l_installateur(tmp_path):
    import recuperer

    console = FausseConsole('[{"databaseId": 7}]')
    recuperer.recuperer("HEAD", tmp_path / "installateur", console, artefact="say4win-setup")
    telechargement = console.commandes[2]
    assert telechargement[telechargement.index("--name") + 1] == "say4win-setup-" + "a" * 40
    assert telechargement[telechargement.index("--dir") + 1] == str(tmp_path / "installateur")


def test_recuperer_la_construction_arm64(tmp_path):
    import recuperer

    console = FausseConsole('[{"databaseId": 7}]')
    recuperer.recuperer("HEAD", tmp_path / "say4win-arm64", console, architecture="arm64")
    recuperer.recuperer(
        "HEAD", tmp_path / "i", console, artefact="say4win-setup", architecture="arm64"
    )
    noms = [
        c[c.index("--name") + 1] for c in console.commandes if c[:3] == ["gh", "run", "download"]
    ]
    assert noms == ["say4win-" + "a" * 40 + "-arm64", "say4win-setup-" + "a" * 40 + "-arm64"]


def test_destination_par_defaut_selon_l_architecture():
    import recuperer

    assert (
        recuperer.dossier_par_defaut("x64", installateur=False)
        == recuperer.RACINE / "dist" / "say4win"
    )
    assert recuperer.dossier_par_defaut("arm64", installateur=False) == (
        recuperer.RACINE / "dist" / "say4win-arm64"
    )
    assert recuperer.dossier_par_defaut("arm64", installateur=True) == (
        recuperer.RACINE / "dist" / "installateur-arm64"
    )
