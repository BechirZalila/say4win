"""Mises à jour depuis les Releases GitHub (CONCEPTION.md, 6.4).

Recherche par l'API publique, téléchargement de l'installateur et contrôle de son
empreinte SHA-256, puis lancement de l'installateur en mode silencieux, qui attend la fin
de say4win et le relance. Les accès réseau passent par `ouvrir`, remplaçable en test.
"""

import asyncio
import hashlib
import json
import logging
import os
import platform
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import webbrowser
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import BinaryIO

from say4win import __version__

journal = logging.getLogger(__name__)

DEPOT = "BechirZalila/say4win"
URL_DERNIERE = f"https://api.github.com/repos/{DEPOT}/releases/latest"
VARIABLE_URL = "SAY4WIN_URL_MISES_A_JOUR"
"""Remplace l'adresse de recherche, pour un contrôle manuel avec une Release simulée."""
PREMIERE_RECHERCHE = 30.0
INTERVALLE = 24 * 3600.0
DELAI_RESEAU = 20.0
TAILLE_BLOC = 1 << 16
DELAI_RELAIS = 2.0
"""Attente entre le lancement de l'installateur et la fermeture de say4win."""

Ouvrir = Callable[[str], BinaryIO]


class EmpreinteInvalide(RuntimeError):
    """Installateur téléchargé différent de celui publié (ou empreinte absente)."""


class TelechargementAnnule(Exception):
    """Téléchargement arrêté à la demande de l'utilisateur."""


@dataclass(frozen=True)
class Publication:
    version: str
    page: str
    installateur: str | None
    empreinte: str | None


def cle_version(texte: str) -> tuple | None:
    """`v0.2.0` → (0, 2, 0, 1, '') ; `0.1.0.dev0` → (0, 1, 0, 0, '.dev0') : une version
    suivie d'un suffixe (développement, préversion) précède la version finale."""
    trouve = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)(.*)", texte.strip())
    if not trouve:
        return None
    suffixe = trouve.group(4)
    return (*map(int, trouve.group(1, 2, 3)), 0 if suffixe else 1, suffixe)


def plus_recente(publiee: str, actuelle: str) -> bool:
    """Vrai si la version publiée, finale, est plus récente que la version actuelle."""
    cle, actuelle_cle = cle_version(publiee), cle_version(actuelle)
    if cle is None or actuelle_cle is None or cle[4]:
        return False  # étiquette inconnue ou préversion : jamais proposée
    return cle[:4] > actuelle_cle[:4]


SUFFIXES_INSTALLATEUR = {"x64": "-setup.exe", "arm64": "-setup-arm64.exe"}
"""Le nom x64 reste `say4win-X.Y.Z-setup.exe` : les versions 0.1.0 à 0.1.2 cherchent un fichier
qui se termine par `-setup.exe` et ne doivent jamais tomber sur l'installateur ARM."""


def architecture_courante() -> str:
    """`arm64` pour un Python ARM natif, `x64` sinon (un Python Intel émulé reste `x64`)."""
    return "arm64" if platform.machine().lower() in ("arm64", "aarch64") else "x64"


def nom_installateur(version: str, architecture: str) -> str:
    return f"say4win-{version}{SUFFIXES_INSTALLATEUR[architecture]}"


def lire_publication(donnees: object, architecture: str | None = None) -> Publication | None:
    """Release lue dans la réponse de l'API ; None pour un brouillon, une préversion ou une
    réponse inattendue. `architecture` : celle de la copie installée par défaut."""
    if not isinstance(donnees, dict) or not isinstance(donnees.get("tag_name"), str):
        return None
    if donnees.get("draft") or donnees.get("prerelease"):
        return None
    actifs = {
        a.get("name"): a.get("browser_download_url")
        for a in donnees.get("assets") or []
        if isinstance(a, dict)
    }
    architecture = architecture or architecture_courante()
    installateur = None
    for candidat in (architecture, "x64"):  # ARM : à défaut, l'installateur x64 (émulation)
        suffixe = SUFFIXES_INSTALLATEUR[candidat]
        installateur = next((n for n in actifs if str(n).endswith(suffixe)), None)
        if installateur:
            break
    return Publication(
        version=donnees["tag_name"].removeprefix("v"),
        page=str(donnees.get("html_url") or f"https://github.com/{DEPOT}/releases"),
        installateur=actifs.get(installateur),
        empreinte=actifs.get(f"{installateur}.sha256") if installateur else None,
    )


def requete(url: str) -> urllib.request.Request:
    return urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": f"say4win/{__version__}",
        },
    )


def ouvrir_url(url: str) -> BinaryIO:
    return urllib.request.urlopen(requete(url), timeout=DELAI_RESEAU)


def rechercher(actuelle: str = __version__, ouvrir: Ouvrir = ouvrir_url) -> Publication | None:
    """Release plus récente que `actuelle`, ou None. Lève OSError sans réseau."""
    url = os.environ.get(VARIABLE_URL) or URL_DERNIERE
    try:
        with ouvrir(url) as reponse:
            donnees = json.loads(reponse.read().decode("utf-8"))
    except urllib.error.HTTPError as erreur:
        if erreur.code == 404:  # aucune Release publiée
            return None
        raise
    publication = lire_publication(donnees)
    if publication is None or not plus_recente(publication.version, actuelle):
        journal.info("Mises à jour : aucune version plus récente que %s", actuelle)
        return None
    journal.info("Mises à jour : version %s disponible", publication.version)
    return publication


def telecharger(
    publication: Publication,
    dossier: Path | None = None,
    ouvrir: Ouvrir = ouvrir_url,
    progression: Callable[[int, int | None], None] = lambda _recus, _total: None,
    annule: Callable[[], bool] = lambda: False,
) -> Path:
    """Télécharge l'installateur et vérifie son empreinte ; le fichier n'est gardé que si
    elle correspond.

    `progression` reçoit les octets reçus et le total (None si le serveur ne l'annonce
    pas) ; `annule` est consulté entre deux blocs.
    """
    if not publication.installateur or not publication.empreinte:
        raise EmpreinteInvalide("installateur ou empreinte absents de la Release")
    with ouvrir(publication.empreinte) as reponse:
        texte = reponse.read(4096).decode("ascii", "replace")
    attendue = texte.split()[0].lower() if texte.split() else ""
    if not re.fullmatch(r"[0-9a-f]{64}", attendue):
        raise EmpreinteInvalide("empreinte illisible")

    dossier = Path(dossier or tempfile.mkdtemp(prefix="say4win-"))
    dossier.mkdir(parents=True, exist_ok=True)
    nom = publication.installateur.rsplit("/", 1)[-1]
    chemin = dossier / nom
    calcul = hashlib.sha256()
    try:
        with ouvrir(publication.installateur) as reponse, open(chemin, "wb") as fichier:
            taille = str(getattr(reponse, "headers", {}).get("Content-Length") or "")
            total = int(taille) if taille.isdigit() else None
            recus = 0
            progression(recus, total)
            while bloc := reponse.read(TAILLE_BLOC):
                if annule():
                    raise TelechargementAnnule
                calcul.update(bloc)
                fichier.write(bloc)
                recus += len(bloc)
                progression(recus, total)
        if annule():
            raise TelechargementAnnule
        if calcul.hexdigest() != attendue:
            raise EmpreinteInvalide("empreinte différente de celle publiée")
    except BaseException:
        chemin.unlink(missing_ok=True)
        raise
    journal.info("Mises à jour : installateur %s téléchargé et vérifié", nom)
    return chemin


def commande_installation(chemin: Path, pid: int) -> list[str]:
    """Installation silencieuse avec barre de progression (installer/say4win.iss)."""
    return [
        str(chemin),
        "/SILENT",
        "/SUPPRESSMSGBOXES",
        "/NORESTART",
        # Garde les tâches de l'installation précédente, sauf « Lancer au démarrage » et
        # « Rechercher les mises à jour », que l'utilisateur a pu changer depuis le menu :
        # la première décochée n'écrit pas la valeur Run, la seconde cochée ne modifie pas
        # les paramètres.
        "/MERGETASKS=!demarrage,majauto",
        "/RELANCER",
        f"/ATTENDRE={pid}",
    ]


def lancer_installation(chemin: Path, pid: int | None = None, popen=subprocess.Popen) -> None:
    """Lance l'installateur, détaché : il survit à la fermeture de say4win."""
    popen(
        commande_installation(chemin, os.getpid() if pid is None else pid),
        creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP,
        close_fds=True,
    )


def installee() -> bool:
    """Vrai pour une copie posée par l'installateur (désinstallateur à côté de l'exe)."""
    if not getattr(sys, "frozen", False):
        return False
    return (Path(sys.executable).parent / "unins000.exe").exists()


@dataclass
class Service:
    """Ce dont le contrôleur a besoin ; `installer` est fourni par l'application (libérer
    l'instance unique, lancer l'installateur, quitter)."""

    installer: Callable[[Path], None]
    rechercher: Callable[[], Publication | None] = field(default=rechercher)
    telecharger: Callable[..., Path] = field(default=telecharger)
    installee: Callable[[], bool] = field(default=installee)
    ouvrir_page: Callable[[str], object] = field(default=webbrowser.open)


async def rechercher_periodiquement(
    rechercher: Callable[[], Publication | None],
    sur_resultat: Callable[[Publication | None], None],
    actif: Callable[[], bool],
    dormir: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> None:
    """Recherche après `PREMIERE_RECHERCHE` secondes puis toutes les 24 heures, tant que la
    case du menu est cochée. Un échec est seulement journalisé."""
    await dormir(PREMIERE_RECHERCHE)
    while True:
        if actif():
            try:
                resultat = await asyncio.to_thread(rechercher)
            except Exception as erreur:
                journal.warning("Recherche des mises à jour impossible : %r", erreur)
            else:
                sur_resultat(resultat)
        await dormir(INTERVALLE)
