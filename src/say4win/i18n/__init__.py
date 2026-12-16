"""Traductions de l'interface : `t(clé, valeur=...)` dans la langue choisie.

Les textes sont dans `fr.json` et `en.json` (CONCEPTION.md, section 4.7 bis). La langue
suit celle de Windows (français si Windows est en français, anglais sinon), sauf si le
paramètre `interface` impose `fr` ou `en`.
"""

import ctypes
import json
from functools import cache
from importlib import resources

LANGUES = ("fr", "en")
REPLI = "en"
_LANG_FRANCAIS = 0x0C  # identifiant de langue principal (PRIMARYLANGID) du français

_langue: str | None = None


def langue_windows() -> str:
    """`fr` si la langue d'affichage de Windows est le français, `en` sinon."""
    try:
        identifiant = ctypes.windll.kernel32.GetUserDefaultUILanguage()
    except (AttributeError, OSError):
        return REPLI
    return "fr" if identifiant & 0x3FF == _LANG_FRANCAIS else "en"


def choisir_langue(interface: str = "auto") -> str:
    """Langue de l'interface pour le paramètre `interface` (`auto`, `fr` ou `en`)."""
    return interface if interface in LANGUES else langue_windows()


def definir_langue(code: str) -> None:
    global _langue
    if code not in LANGUES:
        raise ValueError(f"langue d'interface inconnue : {code!r}")
    _langue = code


def langue_courante() -> str:
    global _langue
    if _langue is None:
        _langue = choisir_langue()
    return _langue


@cache
def catalogue(code: str) -> dict[str, str]:
    texte = resources.files(__package__).joinpath(f"{code}.json").read_text(encoding="utf-8")
    return json.loads(texte)


def t(cle: str, **valeurs: object) -> str:
    """Texte de `cle` dans la langue courante, en anglais à défaut, sinon la clé elle-même."""
    modele = catalogue(langue_courante()).get(cle) or catalogue(REPLI).get(cle) or cle
    return modele.format(**valeurs) if valeurs else modele
