"""Modèle du menu de l'icône (CONCEPTION.md, 4.6), indépendant de pystray.

`construire` produit une liste d'`Entree` à partir de l'état de l'application ; `tray.py`
la traduit en menu pystray. Le menu est reconstruit à chaque changement d'état.
"""

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from typing import Protocol

from say4win.i18n import t
from say4win.langues import VOIX_ALTERNATIVES, VOIX_PAR_DEFAUT
from say4win.parametres import Parametres, langue_de_voix
from say4win.voix import Voix, voix_de_langue

LANGUES_PROPOSEES = ("fr", "en", "ar", "es", "de", "it", "pt", "nl", "ru", "tr", "zh", "ja")
DEBITS = ("-25%", "+0%", "+25%", "+50%")
VOIX_MAX = 10


@dataclass(frozen=True)
class Entree:
    libelle: str
    action: Callable[[], None] | None = None
    coche: bool | None = None
    """None : pas de case ; True ou False : case (ou bouton radio) cochée ou non."""
    radio: bool = False
    actif: bool = True
    sous_menu: tuple["Entree", ...] = field(default=())


SEPARATEUR = Entree("-")


class Actions(Protocol):
    def lire_presse_papiers(self) -> None: ...
    def arreter(self) -> None: ...
    def choisir_voix(self, code: str, nom: str) -> None: ...
    def basculer_langue(self, code: str) -> None: ...
    def choisir_debit(self, debit: str) -> None: ...
    def basculer_demarrage(self) -> None: ...
    def basculer_panneau(self) -> None: ...
    def basculer_mises_a_jour(self) -> None: ...
    def rechercher_mises_a_jour(self) -> None: ...
    def installer_mise_a_jour(self) -> None: ...
    def ouvrir_parametres(self) -> None: ...
    def ouvrir_journaux(self) -> None: ...
    def a_propos(self) -> None: ...
    def quitter(self) -> None: ...


@dataclass(frozen=True)
class Etat:
    parametres: Parametres
    raccourci: str
    statut: str = "pret"
    """`pret`, `lecture` ou `erreur`."""
    voix_connues: Sequence[Voix] = ()
    demarrage_actif: bool = False
    mise_a_jour: str | None = None
    """Version plus récente publiée, à installer depuis le menu."""


def joli_raccourci(texte: str) -> str:
    """`alt+esc` → `Alt+Esc`."""
    return "+".join(partie.strip().capitalize() for partie in texte.split("+"))


def libelle_voix(nom: str) -> str:
    """`fr-FR-DeniseNeural` → `Denise (fr-FR)` ; `en-US-AvaMultilingualNeural` →
    `Ava, multilingue (en-US)`."""
    parties = nom.split("-")
    locale = "-".join(parties[:2])
    court = "-".join(parties[2:]).removesuffix("Neural")
    if court.endswith("Multilingual"):
        court = f"{court.removesuffix('Multilingual')}, {t('voix.multilingue')}"
    return f"{court} ({locale})"


def voix_proposees(code: str, choisie: str | None, connues: Iterable[Voix]) -> list[str]:
    """Voix du sous-menu d'une langue : la choisie, celle par défaut et l'alternative de la
    conception toujours présentes, même absentes de la liste publiée (cas de Denise et
    Henri), puis la liste."""
    prioritaires = (choisie, VOIX_PAR_DEFAUT.get(code), VOIX_ALTERNATIVES.get(code))
    noms = [nom for nom in prioritaires if nom]
    noms += [voix.nom for voix in voix_de_langue(connues, code)]
    return list(dict.fromkeys(noms))[:VOIX_MAX]  # les voix prioritaires sont en tête


def voix_pour_activer(code: str, parametres: Parametres, connues: Iterable[Voix]) -> str | None:
    """Voix à utiliser si l'on active la langue : déjà choisie, par défaut ou la première
    de la liste ; None si aucune n'est connue (langue non activable)."""
    deja = parametres.voix.get(code)
    if deja and langue_de_voix(deja) == code:
        return deja
    if code in VOIX_PAR_DEFAUT:
        return VOIX_PAR_DEFAUT[code]
    liste = voix_de_langue(connues, code)
    return liste[0].nom if liste else None


def _libelle_debit(debit: str) -> str:
    if debit == "+0%":
        return t("menu.debit_normal")
    return t("menu.debit_valeur", valeur=debit.removesuffix("%"))


def construire(etat: Etat, actions: Actions) -> list[Entree]:
    p = etat.parametres
    raccourci = joli_raccourci(etat.raccourci)
    statut = {
        "lecture": t("menu.statut_lecture"),
        "erreur": t("menu.statut_erreur", raccourci=raccourci),
    }.get(etat.statut, t("menu.statut_pret", raccourci=raccourci))

    sous_menus_voix = []
    for code in p.langues:
        choisie = p.voix.get(code)
        entrees = tuple(
            Entree(
                libelle_voix(nom),
                lambda code=code, nom=nom: actions.choisir_voix(code, nom),
                coche=nom == choisie,
                radio=True,
            )
            for nom in voix_proposees(code, choisie, etat.voix_connues)
        )
        sous_menus_voix.append(Entree(t(f"langue.{code}"), sous_menu=entrees))

    langues = []
    for code in dict.fromkeys((*p.langues, *LANGUES_PROPOSEES)):
        active = code in p.langues
        possible = voix_pour_activer(code, p, etat.voix_connues) is not None
        langues.append(
            Entree(
                t(f"langue.{code}"),
                lambda code=code: actions.basculer_langue(code),
                coche=active,
                # La dernière langue active ne peut pas être retirée.
                actif=(possible and not active) or (active and len(p.langues) > 1),
            )
        )

    debits = tuple(
        Entree(
            _libelle_debit(debit),
            lambda debit=debit: actions.choisir_debit(debit),
            coche=debit == p.debit,
            radio=True,
        )
        for debit in DEBITS
    )

    mises_a_jour = (
        Entree(t("menu.rechercher_auto"), actions.basculer_mises_a_jour, coche=p.mises_a_jour),
        Entree(t("menu.rechercher_maintenant"), actions.rechercher_mises_a_jour),
    )
    installation = []
    if etat.mise_a_jour:
        installation.append(
            Entree(
                t("menu.installer_version", version=etat.mise_a_jour),
                actions.installer_mise_a_jour,
            )
        )

    return [
        Entree(statut, actif=False),
        SEPARATEUR,
        Entree(t("menu.lire_presse_papiers"), actions.lire_presse_papiers),
        Entree(t("menu.arreter"), actions.arreter, actif=etat.statut == "lecture"),
        SEPARATEUR,
        Entree(t("menu.voix"), sous_menu=tuple(sous_menus_voix)),
        Entree(t("menu.langues"), sous_menu=tuple(langues)),
        Entree(t("menu.debit"), sous_menu=debits),
        SEPARATEUR,
        Entree(t("menu.panneau"), actions.basculer_panneau, coche=p.panneau),
        Entree(t("menu.demarrage"), actions.basculer_demarrage, coche=etat.demarrage_actif),
        Entree(t("menu.mises_a_jour"), sous_menu=mises_a_jour),
        Entree(t("menu.ouvrir_parametres"), actions.ouvrir_parametres),
        Entree(t("menu.ouvrir_journaux"), actions.ouvrir_journaux),
        SEPARATEUR,
        *installation,
        Entree(t("menu.a_propos"), actions.a_propos),
        Entree(t("menu.quitter"), actions.quitter),
    ]
