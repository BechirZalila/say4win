"""Paramètres de l'utilisateur : `%APPDATA%\\say4win\\parametres.json` (CONCEPTION.md, 4.7).

Un champ invalide prend sa valeur par défaut et il est signalé, sans empêcher le
démarrage. Un champ absent prend sa valeur par défaut sans être signalé.
"""

import json
import logging
import os
import re
import tempfile
import threading
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass, field
from pathlib import Path

from say4win.hotkey import RaccourciInvalide, analyser
from say4win.langues import LANGUES_PAR_DEFAUT, VOIX_PAR_DEFAUT, code_valide

journal = logging.getLogger(__name__)

VERSION = 1
NOM_FICHIER = "parametres.json"
INTERFACES = ("auto", "fr", "en")
DEBIT_MIN, DEBIT_MAX = -50, 100

_DEBIT = re.compile(r"^([+-])(\d{1,3})%$")
# fr-FR-DeniseNeural, en-US-AvaMultilingualNeural, zh-CN-liaoning-XiaobeiNeural…
_VOIX = re.compile(r"^([a-z]{2,3})-[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*Neural$")


def dossier() -> Path:
    return Path(os.environ.get("APPDATA") or Path.home()) / "say4win"


def chemin_par_defaut() -> Path:
    return dossier() / NOM_FICHIER


@dataclass(frozen=True)
class Parametres:
    raccourci: str = "alt+esc"
    langues: tuple[str, ...] = LANGUES_PAR_DEFAUT
    voix: Mapping[str, str] = field(default_factory=lambda: dict(VOIX_PAR_DEFAUT))
    debit: str = "+0%"
    demarrage_auto: bool = True
    interface: str = "auto"
    panneau: bool = True
    panneau_position: tuple[int, int] | None = None
    mises_a_jour: bool = True

    def en_json(self) -> dict:
        donnees = {"version": VERSION} | asdict(self)
        donnees["langues"] = list(self.langues)
        if self.panneau_position is not None:
            donnees["panneau_position"] = list(self.panneau_position)
        donnees["voix"] = dict(self.voix)
        return donnees


@dataclass
class Chargement:
    parametres: Parametres
    invalides: list[str] = field(default_factory=list)
    """Champs remplacés par leur valeur par défaut (`voix.de` pour une voix)."""
    illisible: bool = False
    """Fichier présent mais illisible (JSON invalide) : tout est par défaut."""


def langue_de_voix(nom: str) -> str | None:
    correspondance = _VOIX.match(nom)
    return correspondance.group(1) if correspondance else None


def _raccourci(valeur: object) -> str | None:
    if not isinstance(valeur, str):
        return None
    try:
        analyser(valeur)
    except RaccourciInvalide:
        return None
    return valeur.strip().lower()


def _langues(valeur: object) -> tuple[str, ...] | None:
    if not isinstance(valeur, list) or not valeur:
        return None
    if not all(isinstance(code, str) and code_valide(code.lower()) for code in valeur):
        return None
    return tuple(dict.fromkeys(code.lower() for code in valeur))


def _debit(valeur: object) -> str | None:
    if not isinstance(valeur, str):
        return None
    correspondance = _DEBIT.match(valeur.strip())
    if not correspondance:
        return None
    signe, nombre = correspondance.groups()
    pourcentage = int(nombre) * (-1 if signe == "-" else 1)
    if not DEBIT_MIN <= pourcentage <= DEBIT_MAX:
        return None
    return f"{pourcentage:+d}%"


def _position(valeur: object) -> tuple[int, int] | None | bool:
    """Deux entiers (coordonnées écran), ou None. Renvoie False si invalide."""
    if valeur is None:
        return None
    if (
        isinstance(valeur, list)
        and len(valeur) == 2
        and all(isinstance(v, int) and not isinstance(v, bool) for v in valeur)
        and all(abs(v) < 100_000 for v in valeur)
    ):
        return (valeur[0], valeur[1])
    return False


def _voix_valide(code: str, nom: object) -> bool:
    # Seule la forme du nom est vérifiée : la liste publiée par le service est incomplète
    # (fr-FR-DeniseNeural fonctionne sans y figurer). Une voix inexistante est signalée à
    # la synthèse.
    return isinstance(nom, str) and langue_de_voix(nom) == code


def valider(donnees: Mapping[str, object]) -> tuple[Parametres, list[str]]:
    """Paramètres issus du JSON et liste des champs invalides remplacés."""
    defaut = Parametres()
    invalides: list[str] = []
    valeurs: dict[str, object] = {}

    if "version" in donnees and donnees["version"] != VERSION:
        invalides.append("version")

    simples: dict[str, Callable[[object], object | None]] = {
        "raccourci": _raccourci,
        "langues": _langues,
        "debit": _debit,
        "demarrage_auto": lambda v: v if isinstance(v, bool) else None,
        "interface": lambda v: v if v in INTERFACES else None,
        "panneau": lambda v: v if isinstance(v, bool) else None,
        "mises_a_jour": lambda v: v if isinstance(v, bool) else None,
    }
    for nom, verifier in simples.items():
        if nom not in donnees:
            continue
        valeur = verifier(donnees[nom])
        if valeur is None:
            invalides.append(nom)
        else:
            valeurs[nom] = valeur

    if "panneau_position" in donnees:
        position = _position(donnees["panneau_position"])
        if position is False:
            invalides.append("panneau_position")
        else:
            valeurs["panneau_position"] = position

    langues = valeurs.get("langues", defaut.langues)
    voix_lues = donnees.get("voix", {})
    if not isinstance(voix_lues, Mapping):
        invalides.append("voix")
        voix_lues = {}
    voix: dict[str, str] = {}
    for code, nom in voix_lues.items():
        if _voix_valide(code, nom):
            voix[code] = nom
        elif code in langues:
            invalides.append(f"voix.{code}")
    actives = []
    for code in langues:
        if code not in voix and code in VOIX_PAR_DEFAUT:
            voix[code] = VOIX_PAR_DEFAUT[code]
        if code in voix:
            actives.append(code)
        elif f"voix.{code}" not in invalides:
            # Langue sans voix connue : elle ne peut pas être lue, on la désactive.
            invalides.append(f"voix.{code}")
    if not actives:
        actives = list(defaut.langues)
        voix |= {code: VOIX_PAR_DEFAUT[code] for code in actives if code not in voix}
    valeurs["langues"] = tuple(actives)
    valeurs["voix"] = voix
    return Parametres(**valeurs), invalides


def charger(chemin: Path) -> Chargement:
    """Lit le fichier. Absent, il est créé avec les valeurs par défaut."""
    try:
        texte = chemin.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        parametres = Parametres()
        try:
            ecrire(parametres, chemin)
        except OSError as erreur:
            journal.warning("Création de %s impossible : %r", chemin, erreur)
        return Chargement(parametres)
    except OSError as erreur:
        journal.warning("Lecture de %s impossible : %r", chemin, erreur)
        return Chargement(Parametres(), illisible=True)
    try:
        donnees = json.loads(texte)
    except ValueError:
        donnees = None
    if not isinstance(donnees, dict):
        journal.warning("Fichier de paramètres illisible : %s", chemin)
        return Chargement(Parametres(), illisible=True)
    parametres, invalides = valider(donnees)
    if invalides:
        journal.warning("Paramètres invalides remplacés : %s", ", ".join(invalides))
    return Chargement(parametres, invalides)


def ecrire(parametres: Parametres, chemin: Path) -> None:
    """Écrit le fichier d'un coup (fichier temporaire puis remplacement)."""
    chemin.parent.mkdir(parents=True, exist_ok=True)
    texte = json.dumps(parametres.en_json(), ensure_ascii=False, indent=2) + "\n"
    descripteur, temporaire = tempfile.mkstemp(dir=chemin.parent, suffix=".tmp")
    try:
        with os.fdopen(descripteur, "w", encoding="utf-8", newline="\n") as fichier:
            fichier.write(texte)
        os.replace(temporaire, chemin)
    except BaseException:
        Path(temporaire).unlink(missing_ok=True)
        raise


class Surveillant:
    """Appelle `rappel` quand le fichier change (date ou taille), par scrutation.

    Le rappel n'est appelé qu'une fois le fichier stable pendant une période, pour ne pas
    lire un fichier à moitié écrit par un éditeur.
    """

    def __init__(self, chemin: Path, rappel: Callable[[], None], *, periode: float = 1.0):
        self.chemin = chemin
        self.rappel = rappel
        self.periode = periode
        self._arret = threading.Event()
        self._fil = threading.Thread(target=self._boucle, name="parametres", daemon=True)
        self._connu = self._etat()

    def _etat(self) -> tuple[int, int] | None:
        try:
            infos = self.chemin.stat()
        except OSError:
            return None
        return infos.st_mtime_ns, infos.st_size

    def demarrer(self) -> None:
        self._connu = self._etat()
        self._fil.start()

    def connaitre(self) -> None:
        """Prend l'état actuel du fichier pour connu (écriture faite par l'application)."""
        self._connu = self._etat()

    def _boucle(self) -> None:
        en_attente = None
        while not self._arret.wait(self.periode):
            etat = self._etat()
            if etat == self._connu:
                en_attente = None
                continue
            if etat != en_attente:
                en_attente = etat  # changement vu : on attend qu'il se stabilise
                continue
            self._connu = etat
            en_attente = None
            try:
                self.rappel()
            except Exception:
                journal.exception("Échec du rechargement des paramètres")

    def arreter(self) -> None:
        self._arret.set()
        if self._fil.is_alive():
            self._fil.join(5)
