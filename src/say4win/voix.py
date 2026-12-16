"""Liste des voix du service, en cache dans `%APPDATA%\\say4win\\voix.json` (CONCEPTION.md, 4.6).

Le cache est rafraîchi au plus une fois par semaine. Sans réseau, l'ancien cache sert,
même périmé ; sans cache ni réseau, la liste est vide et rien n'est refusé.
"""

import json
import logging
import os
import tempfile
import time
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import asdict, dataclass
from pathlib import Path

import edge_tts

from say4win.langues import VOIX_PAR_DEFAUT

journal = logging.getLogger(__name__)

NOM_CACHE = "voix.json"
VALIDITE = 7 * 24 * 3600


@dataclass(frozen=True)
class Voix:
    nom: str
    locale: str
    genre: str

    @property
    def langue(self) -> str:
        return self.locale.split("-")[0].lower()


def _lire_cache(chemin: Path) -> tuple[float, list[Voix]] | None:
    try:
        donnees = json.loads(chemin.read_text(encoding="utf-8"))
        return float(donnees["date"]), [Voix(**voix) for voix in donnees["voix"]]
    except FileNotFoundError:
        return None
    except (OSError, ValueError, KeyError, TypeError) as erreur:
        journal.warning("Cache des voix illisible, ignoré : %r", erreur)
        return None


def _ecrire_cache(chemin: Path, date: float, voix: list[Voix]) -> None:
    chemin.parent.mkdir(parents=True, exist_ok=True)
    texte = json.dumps({"date": date, "voix": [asdict(v) for v in voix]}, ensure_ascii=False)
    descripteur, temporaire = tempfile.mkstemp(dir=chemin.parent, suffix=".tmp")
    try:
        with os.fdopen(descripteur, "w", encoding="utf-8", newline="\n") as fichier:
            fichier.write(texte)
        os.replace(temporaire, chemin)
    except BaseException:
        Path(temporaire).unlink(missing_ok=True)
        raise


async def catalogue(
    chemin: Path,
    *,
    lister: Callable[[], Awaitable[list[dict]]] = edge_tts.list_voices,
    maintenant: Callable[[], float] = time.time,
    validite: float = VALIDITE,
) -> list[Voix]:
    """Voix connues : le cache s'il a moins de `validite` secondes, sinon le service."""
    cache = _lire_cache(chemin)
    if cache is not None and 0 <= maintenant() - cache[0] < validite:
        return cache[1]
    try:
        brutes = await lister()
        voix = [Voix(v["ShortName"], v["Locale"], v.get("Gender", "")) for v in brutes]
        if not voix:
            raise ValueError("liste de voix vide")
    except Exception as erreur:
        journal.warning("Liste des voix indisponible : %r", erreur)
        return cache[1] if cache is not None else []
    try:
        _ecrire_cache(chemin, maintenant(), voix)
    except OSError as erreur:
        journal.warning("Écriture du cache des voix impossible : %r", erreur)
    journal.info("Liste des voix rafraîchie : %d voix", len(voix))
    return voix


def voix_de_langue(voix: Iterable[Voix], code: str) -> list[Voix]:
    """Voix d'une langue, celles de la région principale en tête (fr-FR, en-US, ar-TN…)."""
    defaut = VOIX_PAR_DEFAUT.get(code, "")
    principale = "-".join(defaut.split("-")[:2]) if defaut else f"{code}-{code.upper()}"
    retenues = [v for v in voix if v.langue == code]
    return sorted(retenues, key=lambda v: (v.locale != principale, v.locale, v.nom))
