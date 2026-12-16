"""Découpage du texte en phrases, détection de langue et regroupement en segments.

Un segment est une suite de phrases consécutives de même langue, lue d'un seul tenant avec
la voix de cette langue (CONCEPTION.md, section 4.3).
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass

from lingua import IsoCode639_1, Language, LanguageDetectorBuilder

LANGUES_PAR_DEFAUT = ("fr", "en", "ar")
VOIX_PAR_DEFAUT = {
    "fr": "fr-FR-DeniseNeural",
    "en": "en-US-AriaNeural",
    "ar": "ar-TN-ReemNeural",
}
VOIX_ALTERNATIVES = {
    "fr": "fr-FR-HenriNeural",
    "en": "en-US-GuyNeural",
    "ar": "ar-TN-HediNeural",
}
"""« Autre voix de la variante » (CONCEPTION.md, 4.3), toujours proposée dans le menu :
Henri fonctionne mais ne figure plus dans la liste publiée par le service."""

LONGUEUR_MIN = 20
"""En dessous, une phrase prend la langue de sa voisine (trop peu d'indices)."""
CONFIANCE_MIN = 0.5
"""En dessous, la détection est jugée peu sûre et la phrase prend la langue de sa voisine."""
CONFIANCE_CHANGEMENT = 0.8
"""Confiance exigée pour quitter la langue de la phrase précédente. Plus haute que
CONFIANCE_MIN pour qu'un anglicisme (« Le meeting est à 10h. ») ne change pas de voix
(écart à la conception accepté le 16 décembre 2026)."""
ECRITURES = {
    "ar": re.compile("[\u0600-\u06ff\u0750-\u077f\u08a0-\u08ff\ufb50-\ufdff\ufe70-\ufeff]"),
    "ru": re.compile("[\u0400-\u04ff]"),
    "ja": re.compile("[\u3040-\u30ff\u4e00-\u9fff]"),
    "zh": re.compile("[\u4e00-\u9fff]"),
}
"""Alphabets propres à certaines langues ; les langues absentes s'écrivent en latin."""
SEGMENT_MAX = 2000
# Taille minimale (en caractères) des segments suivant le premier.
SEGMENT_SUIVANT_MIN = 150
"""Au-delà, un segment est coupé à une frontière de phrase."""

_PARAGRAPHES = re.compile(r"\n[ \t\r\f\v]*\n\s*")
_ESPACES = re.compile(r"\s+")
_FIN = "[.!?…؟。]"
_FERMANTS = "[\"'»”’)\\]]"
# Une phrase s'arrête après sa ponctuation finale, répétée ou non, suivie de guillemets ou
# de parenthèses fermantes (éventuellement après une espace, comme dans « non. »), quand
# vient une espace ou la fin du paragraphe. « 3.14 » et « www.exemple.fr » ne sont donc
# pas coupés.
_PHRASE = re.compile(rf".+?(?:{_FIN}+(?: ?{_FERMANTS})*(?=\s|$)|$)")
_LETTRE_OU_CHIFFRE = re.compile(r"[^\W_]")


@dataclass(frozen=True)
class Phrase:
    texte: str
    debut_paragraphe: bool = False


def paragraphes(texte: str) -> list[str]:
    """Paragraphes normalisés : retours à la ligne simples et espaces multiples réduits."""
    resultat = []
    for bloc in _PARAGRAPHES.split(texte):
        bloc = _ESPACES.sub(" ", bloc).strip()
        if bloc:
            resultat.append(bloc)
    return resultat


def phrases(texte: str) -> list[Phrase]:
    """Phrases du texte, sans celles qui n'ont ni lettre ni chiffre (« … », « --- »)."""
    resultat = []
    for paragraphe in paragraphes(texte):
        debut = True
        for morceau in _PHRASE.findall(paragraphe):
            morceau = morceau.strip()
            if not _LETTRE_OU_CHIFFRE.search(morceau):
                continue
            resultat.append(Phrase(morceau, debut))
            debut = False
    return resultat


def _langue_lingua(code: str) -> Language:
    try:
        if not re.fullmatch(r"[a-z]{2}", code):
            raise AttributeError(code)
        return Language.from_iso_code_639_1(getattr(IsoCode639_1, code.upper()))
    except (AttributeError, ValueError):
        raise ValueError(f"langue inconnue : {code!r}") from None


def langue_par_ecriture(phrase: str, actives: Sequence[str]) -> str | None:
    """Langue active dont l'alphabet couvre la majorité des lettres, si elle est la seule.

    Une phrase courte en arabe parmi le français et l'anglais n'a pas d'ambiguïté, même
    sous le seuil de longueur (décision du 16 décembre 2026).
    """
    lettres = [c for c in phrase if c.isalpha()]
    if not lettres:
        return None
    candidates = [
        code
        for code in actives
        if code in ECRITURES
        and sum(1 for c in lettres if ECRITURES[code].match(c)) * 2 > len(lettres)
    ]
    return candidates[0] if len(candidates) == 1 else None


def code_valide(code: str) -> bool:
    """Vrai si `code` est un code ISO 639-1 en minuscules connu de la détection."""
    try:
        _langue_lingua(code)
    except ValueError:
        return False
    return True


class Detecteur:
    """Détecteur restreint aux langues actives (codes ISO 639-1, la première sert de repli)."""

    def __init__(self, langues: Sequence[str] = LANGUES_PAR_DEFAUT):
        if not langues:
            raise ValueError("aucune langue active")
        self.langues = [code.lower() for code in langues]
        self.repli = self.langues[0]
        self._lingua = None
        if len(set(self.langues)) > 1:
            modeles = {_langue_lingua(code) for code in self.langues}
            self._lingua = LanguageDetectorBuilder.from_languages(*modeles).build()
        else:
            _langue_lingua(self.repli)

    def langue(self, texte: str) -> tuple[str, float]:
        """Langue la plus probable du texte et sa confiance entre 0 et 1."""
        if self._lingua is None:
            return self.repli, 1.0
        valeurs = self._lingua.compute_language_confidence_values(texte)
        if not valeurs or valeurs[0].value <= 0:
            return self.repli, 0.0
        meilleure = valeurs[0]
        return meilleure.language.iso_code_639_1.name.lower(), meilleure.value

    def estimer(self, phrase: str) -> tuple[str, float] | None:
        """Langue et confiance d'une phrase, ou None si elle est trop courte pour juger."""
        if self._lingua is None:
            return self.repli, 1.0
        if len(phrase) < LONGUEUR_MIN:
            code = langue_par_ecriture(phrase, self.langues)
            return (code, 1.0) if code else None
        return self.langue(phrase)


def _rattacher(estimations: list[tuple[str, float] | None]) -> list[str | None]:
    """Langue de chaque phrase, avec une préférence pour celle de la phrase précédente.

    La première langue retenue demande CONFIANCE_MIN, un changement CONFIANCE_CHANGEMENT.
    Les phrases trop courtes ou peu sûres prennent la langue de la précédente, ou de la
    suivante en début de texte. Tout à None si aucune phrase n'est assez sûre.
    """
    resultat: list[str | None] = []
    courante = None
    for estimation in estimations:
        if estimation is not None:
            code, confiance = estimation
            seuil = CONFIANCE_MIN if courante is None else CONFIANCE_CHANGEMENT
            if code != courante and confiance >= seuil:
                courante = code
        resultat.append(courante)
    premiere = next((code for code in resultat if code is not None), None)
    return [premiere if code is None else code for code in resultat]


def _joindre(groupe: list[Phrase]) -> str:
    texte = groupe[0].texte
    for phrase in groupe[1:]:
        texte += ("\n" if phrase.debut_paragraphe else " ") + phrase.texte
    return texte


def segmenter(
    texte: str, detecteur: Detecteur, *, segment_max: int = SEGMENT_MAX
) -> list[tuple[str, str]]:
    """Découpe le texte en segments `(texte, code de langue)` à lire dans l'ordre.

    Le premier segment ne contient que la première phrase, pour que la lecture commence
    vite. Les segments suivants regroupent les phrases consécutives de même langue, coupées
    à une frontière de phrase. Leur taille croît progressivement (au plus deux fois le
    segment précédent, au moins `SEGMENT_SUIVANT_MIN`, au plus `segment_max`) : la synthèse
    d'un segment, environ trois fois plus rapide que sa lecture, se termine ainsi avant la
    fin du segment précédent.
    """
    liste = phrases(texte)
    if not liste:
        return []
    langues = _rattacher([detecteur.estimer(phrase.texte) for phrase in liste])
    if langues[0] is None:
        # Texte entièrement fait de phrases courtes ou ambiguës : on juge l'ensemble, sans
        # seuil de longueur ; s'il reste incertain, on lit dans la langue de repli.
        code, confiance = detecteur.langue(" ".join(phrase.texte for phrase in liste))
        langues = [code if confiance >= CONFIANCE_MIN else detecteur.repli] * len(liste)

    segments: list[tuple[str, str]] = [(liste[0].texte, langues[0])]
    groupe: list[Phrase] = []
    langue_groupe = None
    taille = 0

    def limite() -> int:
        return min(segment_max, max(SEGMENT_SUIVANT_MIN, 2 * len(segments[-1][0])))

    for phrase, code in zip(liste[1:], langues[1:], strict=True):
        ajout = len(phrase.texte) + (1 if groupe else 0)
        if groupe and (code != langue_groupe or taille + ajout > limite()):
            segments.append((_joindre(groupe), langue_groupe))
            groupe, taille, ajout = [], 0, len(phrase.texte)
        groupe.append(phrase)
        langue_groupe = code
        taille += ajout
    if groupe:
        segments.append((_joindre(groupe), langue_groupe))
    return segments
