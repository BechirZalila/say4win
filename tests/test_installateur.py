"""Installateur Inno Setup (étape 7).

Les tests sans marqueur vérifient que le script reste cohérent avec l'application. Ceux
marqués `installateur` installent et désinstallent réellement say4win pour l'utilisateur
courant (programme, registre, menu Démarrer) : ils ne tournent que dans la CI.
"""

import os
import re
import subprocess
import sys
import time
import winreg
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "installer"))
import installateur  # noqa: E402

from say4win import __version__  # noqa: E402

ISS = RACINE / "installer" / "say4win.iss"
TEXTE = ISS.read_text(encoding="utf-8-sig")


def reglage(nom: str) -> str:
    trouve = re.search(rf"^{nom}=(.*)$", TEXTE, re.MULTILINE)
    assert trouve, nom
    return trouve.group(1).strip()


def test_script_en_utf8_avec_bom():
    # Sans BOM, Inno Setup lirait les accents comme de l'ANSI.
    assert ISS.read_bytes().startswith(b"\xef\xbb\xbf")


def test_installation_par_utilisateur_sans_droits():
    assert reglage("PrivilegesRequired") == "lowest"
    assert reglage("DefaultDirName") == r"{userpf}\say4win"
    assert reglage("MinVersion") == "10.0.22000"


def test_mutex_de_l_application():
    from say4win.application import NOM_MUTEX

    assert reglage("AppMutex") == NOM_MUTEX


def test_deux_langues_et_messages_traduits():
    assert 'Name: "french"' in TEXTE and 'Name: "english"' in TEXTE
    cles = set(re.findall(r"^(?:french|english)\.(\w+)=", TEXTE, re.MULTILINE))
    for cle in cles:
        assert f"french.{cle}=" in TEXTE and f"english.{cle}=" in TEXTE, cle
    for cle in re.findall(r"\{cm:(\w+)\}", TEXTE):
        assert cle in cles or cle == "LaunchProgram", cle


def test_valeur_run_identique_a_celle_de_l_application(monkeypatch):
    from say4win import demarrage

    app = r"C:\Users\x\AppData\Local\Programs\say4win"
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", app + r"\say4win.exe")
    valeur = re.search(r'ValueName: "say4win"; ValueData: "(.*?)";', TEXTE).group(1)
    valeur = valeur.replace('""', '"').replace("{app}", app)
    assert valeur == demarrage.commande()
    assert f'Subkey: "{demarrage.CLE_RUN}"' in TEXTE


def test_desinstallation_vise_les_dossiers_de_l_application(monkeypatch):
    from say4win import journaux, parametres

    monkeypatch.setenv("APPDATA", r"C:\R")
    monkeypatch.setenv("LOCALAPPDATA", r"C:\L")
    assert parametres.dossier() == Path(r"C:\R\say4win")
    assert journaux.dossier().parent == Path(r"C:\L\say4win")
    assert r"ExpandConstant('{userappdata}\say4win')" in TEXTE
    assert r"ExpandConstant('{localappdata}\say4win')" in TEXTE


def test_empreinte_au_format_sha256sum(tmp_path):
    import hashlib

    from say4win import mises_a_jour

    setup = tmp_path / "say4win-0.2.0-setup.exe"
    setup.write_bytes(b"installateur")
    empreinte = installateur.ecrire_empreinte(setup)
    assert empreinte.name == "say4win-0.2.0-setup.exe.sha256"
    attendu = hashlib.sha256(b"installateur").hexdigest()
    assert empreinte.read_text(encoding="ascii") == f"{attendu}  say4win-0.2.0-setup.exe\n"
    # Relu par l'application : le téléchargement est accepté.
    publication = mises_a_jour.Publication("0.2.0", "p", "i", "e")
    contenus = {"e": empreinte.read_bytes(), "i": setup.read_bytes()}

    def ouvrir(url):
        import io

        return io.BytesIO(contenus[url])

    assert mises_a_jour.telecharger(publication, tmp_path / "t", ouvrir).exists()


@pytest.mark.parametrize("langue", ["fr", "en"])
def test_page_de_confidentialite_dans_chaque_langue(langue):
    fichier = RACINE / "installer" / f"confidentialite.{langue}.txt"
    assert fichier.read_bytes().startswith(b"\xef\xbb\xbf")  # UTF-8 lu comme tel
    texte = fichier.read_text(encoding="utf-8-sig")
    assert "Microsoft" in texte and "GitHub" in texte and "PRIVACY.md" in texte
    assert f'InfoBeforeFile: "confidentialite.{langue}.txt"' in TEXTE


def test_option_des_mises_a_jour():
    assert re.search(r'^Name: "majauto"; Description: "\{cm:TacheMisesAJour\}"$', TEXTE, re.M)
    assert "WizardIsTaskSelected('majauto')" in TEXTE


def test_meme_nom_et_version_de_produit_que_l_exe():
    # Exigence de SignPath Foundation pour tous les fichiers signés.
    assert reglage("VersionInfoProductName") == "say4win"
    assert reglage("VersionInfoProductTextVersion") == "{#Version}"
    assert reglage("VersionInfoProductVersion") == "{#VersionNum}"
    spec = (RACINE / "installer" / "say4win.spec").read_text(encoding="utf-8")
    assert 'StringStruct("ProductName", "say4win")' in spec
    assert 'StringStruct("ProductVersion", __version__)' in spec


def test_relance_et_attente_dans_le_script():
    assert "Check: OptionPresente('/RELANCER')" in TEXTE
    assert "{param:ATTENDRE|0}" in TEXTE


def test_commande_de_compilation():
    commande = installateur.commande(
        Path("ISCC.exe"), Path(r"C:\depot"), Path(r"C:\i.ico"), architecture="x64"
    )
    assert commande[0] == "ISCC.exe" and commande[-1] == str(ISS)
    assert f"/DVersion={__version__}" in commande
    assert any(re.fullmatch(r"/DVersionNum=\d+\.\d+\.\d+\.\d+", c) for c in commande)
    assert r"/DSource=C:\depot\dist\say4win" in commande
    assert r"/OC:\depot\dist" in commande
    assert "/DArchitectures=x64compatible" in commande
    assert f"/DNomSortie=say4win-{__version__}-setup" in commande


def test_commande_de_compilation_arm64():
    commande = installateur.commande(
        Path("ISCC.exe"), Path(r"C:\depot"), Path(r"C:\i.ico"), architecture="arm64"
    )
    assert "/DArchitectures=arm64" in commande
    assert f"/DNomSortie=say4win-{__version__}-setup-arm64" in commande


def test_le_script_prend_architecture_et_nom_de_sortie_de_la_commande():
    assert reglage("ArchitecturesAllowed") == "{#Architectures}"
    assert reglage("ArchitecturesInstallIn64BitMode") == "{#Architectures}"
    assert reglage("OutputBaseFilename") == "{#NomSortie}"


def test_chemin_de_l_installateur_par_architecture(monkeypatch, tmp_path):
    monkeypatch.setattr(installateur.outils, "RACINE", tmp_path)
    assert installateur.chemin_installateur("x64") == (
        tmp_path / "dist" / f"say4win-{__version__}-setup.exe"
    )
    assert installateur.chemin_installateur("arm64") == (
        tmp_path / "dist" / f"say4win-{__version__}-setup-arm64.exe"
    )


# Installation réelle (CI seulement)

SETUP = Path(os.environ.get("SAY4WIN_SETUP", installateur.chemin_installateur()))
APP = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "say4win"
PARAMETRES = Path(os.environ.get("APPDATA", "")) / "say4win"
JOURNAUX = Path(os.environ.get("LOCALAPPDATA", "")) / "say4win"
RACCOURCI = (
    Path(os.environ.get("APPDATA", ""))
    / "Microsoft"
    / "Windows"
    / "Start Menu"
    / "Programs"
    / "say4win.lnk"
)
CLE_DESINSTALLATION = (
    r"Software\Microsoft\Windows\CurrentVersion\Uninstall"
    r"\{6C1F0B52-8E5B-4C36-9C1F-5A4E2D7B9A31}_is1"
)
CLE_RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"

pytestmark_ci = pytest.mark.skipif(
    not os.environ.get("CI"), reason="installe et désinstalle say4win : CI seulement"
)


def valeur_run() -> str | None:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CLE_RUN) as cle:
            return winreg.QueryValueEx(cle, "say4win")[0]
    except FileNotFoundError:
        return None


def cle_existe(chemin: str) -> bool:
    try:
        winreg.OpenKey(winreg.HKEY_CURRENT_USER, chemin).Close()
        return True
    except FileNotFoundError:
        return False


def attendre(condition, delai=90.0) -> bool:
    fin = time.monotonic() + delai
    while time.monotonic() < fin:
        if condition():
            return True
        time.sleep(0.5)
    return False


def installer(taches: str) -> None:
    assert SETUP.exists(), f"{SETUP} absent : lancer installer/installateur.py"
    subprocess.run(
        [str(SETUP), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", f"/TASKS={taches}"],
        check=True,
        timeout=300,
    )


def desinstaller(*options: str) -> None:
    # Le désinstallateur se recopie dans %TEMP% et rend la main aussitôt : on attend la
    # disparition du dossier et de la clé de désinstallation.
    subprocess.run(
        [str(APP / "unins000.exe"), "/VERYSILENT", "/SUPPRESSMSGBOXES", *options],
        check=True,
        timeout=300,
    )
    assert attendre(lambda: not APP.exists() and not cle_existe(CLE_DESINSTALLATION))


def processus_say4win() -> list[int]:
    sortie = subprocess.run(
        ["tasklist", "/FI", "IMAGENAME eq say4win.exe", "/FO", "CSV", "/NH"],
        capture_output=True,
        text=True,
    ).stdout
    return [
        int(ligne.split('","')[1])
        for ligne in sortie.splitlines()
        if ligne.lower().startswith('"say4win.exe"')
    ]


def creer_donnees() -> None:
    PARAMETRES.mkdir(parents=True, exist_ok=True)
    (PARAMETRES / "parametres.json").write_text("{}", encoding="utf-8")
    (JOURNAUX / "logs").mkdir(parents=True, exist_ok=True)
    (JOURNAUX / "logs" / "say4win.log").write_text("x", encoding="utf-8")


@pytest.mark.installateur
@pytestmark_ci
def test_installer_avec_options_puis_desinstaller_en_gardant_les_parametres():
    installer("demarrage,menudemarrer")
    exe = APP / "say4win.exe"
    assert exe.exists() and (APP / "unins000.exe").exists()
    assert (APP / "licenses" / "README.txt").exists()
    assert valeur_run() == f'"{exe}"'
    assert RACCOURCI.exists()
    assert cle_existe(CLE_DESINSTALLATION)
    resultat = subprocess.run([str(exe), "--version"], capture_output=True, text=True, timeout=60)
    assert resultat.stdout.strip() == f"say4win {__version__}"

    creer_donnees()
    desinstaller()
    assert valeur_run() is None
    assert not RACCOURCI.exists()
    assert not JOURNAUX.exists()  # journaux toujours supprimés
    assert (PARAMETRES / "parametres.json").exists()  # paramètres gardés par défaut


@pytest.mark.installateur
@pytestmark_ci
def test_installer_sans_options_puis_tout_desinstaller():
    installer("")
    assert (APP / "say4win.exe").exists()
    assert valeur_run() is None
    assert not RACCOURCI.exists()

    creer_donnees()
    desinstaller("/SUPPRIMERPARAMETRES")
    assert not PARAMETRES.exists()
    assert not JOURNAUX.exists()


@pytest.mark.installateur
@pytestmark_ci
def test_desinstaller_retire_la_valeur_run_creee_par_le_menu():
    from say4win import demarrage

    installer("")
    # Case « Lancer au démarrage » cochée plus tard dans le menu de l'application.
    demarrage.activer(f'"{APP / "say4win.exe"}"')
    desinstaller()
    assert valeur_run() is None


@pytest.mark.installateur
@pytestmark_ci
def test_desinstaller_laisse_une_valeur_run_etrangere():
    from say4win import demarrage

    installer("")
    autre = r'"C:\ailleurs\say4win.exe"'
    demarrage.activer(autre)
    try:
        desinstaller()
        assert valeur_run() == autre
    finally:
        demarrage.desactiver()


@pytest.mark.installateur
@pytestmark_ci
def test_mise_a_jour_par_dessus_une_installation():
    installer("")
    reste = APP / "_internal" / "fichier_d_une_ancienne_version.txt"
    reste.write_text("x", encoding="utf-8")
    installer("")
    assert (APP / "say4win.exe").exists()
    assert not reste.exists()
    desinstaller("/SUPPRIMERPARAMETRES")


@pytest.mark.installateur
@pytestmark_ci
def test_mise_a_jour_silencieuse_attend_say4win_puis_le_relance():
    from say4win import demarrage, mises_a_jour

    installer("demarrage,menudemarrer")
    demarrage.desactiver()  # case décochée depuis le menu après l'installation
    # Processus qui tient lieu du say4win en train de se fermer.
    ancien = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(5)"])
    debut = time.monotonic()
    subprocess.run(mises_a_jour.commande_installation(SETUP, ancien.pid), check=True, timeout=300)
    try:
        assert time.monotonic() - debut >= 4  # /ATTENDRE
        assert ancien.poll() is not None
        assert attendre(lambda: bool(processus_say4win()), 60)  # /RELANCER
        assert valeur_run() is None  # « Lancer au démarrage » laissé décoché
        assert RACCOURCI.exists()  # tâche « menu Démarrer » de l'installation gardée
    finally:
        for pid in processus_say4win():
            subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True)
        attendre(lambda: not processus_say4win(), 30)
    desinstaller("/SUPPRIMERPARAMETRES")


def lire_parametres():
    from say4win.parametres import charger

    return charger(PARAMETRES / "parametres.json")


@pytest.mark.installateur
@pytestmark_ci
def test_option_mises_a_jour_decochee_sans_parametres():
    import shutil

    shutil.rmtree(PARAMETRES, ignore_errors=True)
    installer("menudemarrer")
    try:
        chargement = lire_parametres()
        assert not chargement.illisible and not chargement.invalides
        assert chargement.parametres.mises_a_jour is False
    finally:
        desinstaller("/SUPPRIMERPARAMETRES")


@pytest.mark.installateur
@pytestmark_ci
def test_option_mises_a_jour_decochee_garde_les_autres_parametres():
    import dataclasses

    from say4win.parametres import Parametres, ecrire

    ecrire(dataclasses.replace(Parametres(), debit="+25%"), PARAMETRES / "parametres.json")
    installer("")
    try:
        parametres = lire_parametres().parametres
        assert parametres.mises_a_jour is False
        assert parametres.debit == "+25%"
    finally:
        desinstaller("/SUPPRIMERPARAMETRES")


@pytest.mark.installateur
@pytestmark_ci
def test_option_mises_a_jour_cochee_ne_touche_pas_aux_parametres():
    import shutil

    shutil.rmtree(PARAMETRES, ignore_errors=True)
    installer("majauto")
    try:
        assert not (PARAMETRES / "parametres.json").exists()
    finally:
        desinstaller("/SUPPRIMERPARAMETRES")


@pytest.mark.installateur
@pytestmark_ci
def test_mise_a_jour_silencieuse_ne_reecrit_pas_le_choix_du_menu():
    import dataclasses

    from say4win import mises_a_jour
    from say4win.parametres import Parametres, ecrire

    installer("")  # option décochée à l'installation
    # Recherche réactivée ensuite depuis le menu.
    ecrire(dataclasses.replace(Parametres(), mises_a_jour=True), PARAMETRES / "parametres.json")
    commande = [c for c in mises_a_jour.commande_installation(SETUP, 0) if c != "/RELANCER"]
    subprocess.run(commande, check=True, timeout=300)
    try:
        assert lire_parametres().parametres.mises_a_jour is True
    finally:
        desinstaller("/SUPPRIMERPARAMETRES")


# Signature dans la CI (CONCEPTION.md 6.3)

FLUX = (RACINE / ".github" / "workflows" / "tests.yml").read_text(encoding="utf-8")


def etape(nom: str) -> str:
    """Texte d'une étape du flux, de son `- name:` au suivant."""
    debut = FLUX.index(f"- name: {nom}")
    suite = FLUX.find("\n      - ", debut + 1)
    return FLUX[debut : suite if suite != -1 else len(FLUX)]


def test_signature_seulement_sur_etiquette_et_si_configuree():
    activation = etape("Signature active ?")
    assert "startsWith(github.ref, 'refs/tags/v')" in activation
    assert "vars.SIGNPATH_ORGANIZATION_ID != ''" in activation
    for nom in ("Signature de say4win.exe", "Signature de l'installateur"):
        texte = etape(nom)
        assert "steps.signature.outputs.active == 'true'" in texte
        assert "signpath/github-action-submit-signing-request@v3" in texte
        assert "secrets.SIGNPATH_API_TOKEN" in texte
        assert "wait-for-completion-timeout-in-seconds: 3600" in texte  # approbation


def test_ordre_des_etapes_de_signature():
    ordre = [
        "Tests de l'application construite",
        "Signature de say4win.exe",
        "Exe signé dans dist",
        "Installateur (Inno Setup)",
        "Signature de l'installateur",
        "Installateur signé et empreinte",
        "Tests de l'installateur",
        "Release",
    ]
    positions = [FLUX.index(f"- name: {nom}") for nom in ordre]
    assert positions == sorted(positions)
    assert "installer/installateur.py --empreinte" in etape("Installateur signé et empreinte")


@pytest.mark.parametrize("nom", ["application", "installateur"])
def test_configurations_d_artefacts_signpath(nom):
    import xml.etree.ElementTree as ET

    chemin = RACINE / "installer" / "signpath" / f"{nom}.xml"
    racine = ET.parse(chemin).getroot()
    assert racine.tag == "{http://signpath.io/artifact-configuration/v1}artifact-configuration"
    texte = chemin.read_text(encoding="utf-8")
    assert 'product-name="say4win"' in texte and 'product-version="${version}"' in texte
    assert f"artifact-configuration-slug: {nom}" in FLUX


def test_empreinte_recalculee(tmp_path, monkeypatch):
    setup = tmp_path / "dist" / installateur.chemin_installateur().name
    setup.parent.mkdir()
    setup.write_bytes(b"signe")
    monkeypatch.setattr(installateur.outils, "RACINE", tmp_path)
    assert installateur.principal(["--empreinte"]) == setup
    assert setup.with_name(setup.name + ".sha256").exists()


# Construction pour Intel et ARM dans la CI (étape 11)


def test_construction_pour_intel_et_arm():
    assert "windows-latest" in FLUX and "windows-11-arm" in FLUX
    construction = FLUX[FLUX.index("\n  construction:") : FLUX.index("\n  publication:")]
    assert "matrix:" in construction and "${{ matrix.os }}" in construction
    assert "architecture: ${{ matrix.architecture }}" in construction  # setup-python


def test_artefacts_distincts_par_architecture():
    # Même nom pour x64 qu'avant (recuperer.py) ; ARM reçoit un suffixe.
    assert "name: say4win-${{ github.sha }}${{ matrix.suffixe }}" in FLUX
    assert "name: say4win-setup-${{ github.sha }}${{ matrix.suffixe }}" in FLUX
    for nom in ("Exe à signer", "Installateur à signer"):
        assert "${{ matrix.architecture }}" in etape(nom)


def test_publication_unique_avec_les_deux_installateurs():
    publication = FLUX[FLUX.index("\n  publication:") :]
    assert "needs: construction" in publication
    assert "startsWith(github.ref, 'refs/tags/v')" in publication
    assert "pattern: say4win-setup-${{ github.sha }}*" in publication
    assert "merge-multiple: true" in publication
    assert FLUX.count("gh release create") == 1
    assert "dist/say4win-*-setup.exe" in publication
    assert "dist/say4win-*-setup-arm64.exe" in publication


def test_signature_couvre_les_deux_installateurs():
    texte = (RACINE / "installer" / "signpath" / "installateur.xml").read_text(encoding="utf-8")
    assert '<include path="say4win-*-setup*.exe" />' in texte  # x64 et arm64
    assert "say4win-*-setup*.exe" in etape("Installateur à signer")
    assert "say4win-*-setup*.exe" in etape("Installateur signé et empreinte")
