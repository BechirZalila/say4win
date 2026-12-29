import asyncio
import concurrent.futures
import logging
import re
import threading
import uuid
from pathlib import Path

import pytest

from say4win.application import Bascule, BoucleDeFond, DejaLance, InstanceUnique
from say4win.parametres import charger


@pytest.fixture
def boucle():
    fond = BoucleDeFond()
    yield fond
    fond.fermer()


class LectureControlee:
    """Lecture qui dure jusqu'à ce que le test la libère, et note son annulation."""

    def __init__(self, erreur=None):
        self.textes = []
        self.commencee = threading.Event()
        self.annulee = threading.Event()
        self.erreur = erreur
        self.liberer = None

    async def __call__(self, texte):
        self.textes.append(texte)
        self.liberer = asyncio.Event()
        self.commencee.set()
        if self.erreur:
            raise self.erreur
        try:
            await self.liberer.wait()
        except asyncio.CancelledError:
            self.annulee.set()
            raise


def test_un_appui_lit_la_selection(boucle):
    lecture = LectureControlee()
    bascule = Bascule(lambda: "Bonjour.", lecture, boucle.soumettre)
    assert bascule.appui() == "lecture"
    assert lecture.commencee.wait(2)
    assert lecture.textes == ["Bonjour."]
    assert bascule.en_lecture


def test_un_second_appui_arrete_la_lecture_sans_capturer(boucle):
    captures = []

    def capturer():
        captures.append(1)
        return "Bonjour."

    lecture = LectureControlee()
    bascule = Bascule(capturer, lecture, boucle.soumettre)
    bascule.appui()
    assert lecture.commencee.wait(2)
    assert bascule.appui() == "arret"
    assert lecture.annulee.wait(2)
    assert captures == [1]


def test_apres_l_arret_un_appui_relit(boucle):
    lecture = LectureControlee()
    bascule = Bascule(lambda: "x", lecture, boucle.soumettre)
    bascule.appui()
    lecture.commencee.wait(2)
    bascule.appui()
    lecture.annulee.wait(2)
    lecture.commencee.clear()
    assert bascule.appui() == "lecture"
    assert lecture.commencee.wait(2)
    assert lecture.textes == ["x", "x"]


@pytest.mark.parametrize("selection", [None, "", "   \n\t"])
def test_sans_selection_rien_n_est_lu(boucle, selection):
    signaux = []
    lecture = LectureControlee()
    bascule = Bascule(lambda: selection, lecture, boucle.soumettre, lambda c, e: signaux.append(c))
    assert bascule.appui() == "vide"
    assert lecture.textes == []
    assert signaux == ["selection_vide"]


def test_un_presse_papiers_bloque_ne_fait_pas_tomber_l_application(boucle):
    # Bogue de l'étape 2 : une erreur de capture (OpenClipboard refusé parce qu'une autre
    # application tient le presse-papiers) remontait dans la boucle du raccourci.
    signaux = []

    def capturer():
        raise OSError(5, "OpenClipboard", "Accès refusé.")

    lecture = LectureControlee()
    bascule = Bascule(capturer, lecture, boucle.soumettre, lambda c, e: signaux.append(c))
    assert bascule.appui() == "erreur"
    assert signaux == ["presse_papiers_indisponible"]
    assert lecture.textes == []


def test_un_echec_de_lecture_est_signale(boucle):
    signaux = threading.Event()
    recus = []

    def signaler(code, erreur):
        recus.append((code, erreur))
        signaux.set()

    lecture = LectureControlee(erreur=RuntimeError("pas de réseau"))
    bascule = Bascule(lambda: "x", lecture, boucle.soumettre, signaler)
    bascule.appui()
    assert signaux.wait(2)
    assert recus[0][0] == "echec_lecture"
    assert str(recus[0][1]) == "pas de réseau"
    assert not bascule.en_lecture


def test_fermer_la_boucle_coupe_la_lecture_en_cours():
    fond = BoucleDeFond()
    lecture = LectureControlee()
    Bascule(lambda: "x", lecture, fond.soumettre).appui()
    assert lecture.commencee.wait(2)
    fond.fermer()
    assert lecture.annulee.is_set()


@pytest.mark.windows
def test_une_deuxieme_instance_est_refusee():
    nom = f"Local\\say4win-test-{uuid.uuid4()}"
    premiere = InstanceUnique(nom)
    try:
        with pytest.raises(DejaLance):
            InstanceUnique(nom)
    finally:
        premiere.liberer()
    # Une fois libérée, une nouvelle instance peut démarrer.
    InstanceUnique(nom).liberer()


# Préparation des segments (étape 3)


def test_preparer_associe_a_chaque_segment_la_voix_de_sa_langue(caplog):
    import logging

    from say4win.application import preparer, reglages_depuis
    from say4win.parametres import Parametres

    texte = (
        "Ceci est un texte secret en français. "
        "This is a secret text written in English. "
        "هذا نص سري مكتوب باللغة العربية."
    )
    with caplog.at_level(logging.DEBUG):
        reglages = reglages_depuis(Parametres())
        segments = preparer(texte, reglages.detecteur, reglages.voix)
    assert [voix for _, voix in segments] == [
        "fr-FR-DeniseNeural",
        "en-US-AriaNeural",
        "ar-TN-ReemNeural",
    ]
    assert "fr,en,ar" in caplog.text
    assert "secret" not in caplog.text and "سري" not in caplog.text


def test_voix_unique_pour_toutes_les_langues():
    from say4win.application import reglages_depuis
    from say4win.parametres import Parametres

    reglages = reglages_depuis(Parametres(langues=("fr", "en")), "x-Voix")
    assert reglages.voix == {"fr": "x-Voix", "en": "x-Voix"}


# Paramètres et rechargement (étape 4)


class Signalements(list):
    def __call__(self, code, erreur=None, **valeurs):
        self.append((code, valeurs))

    def codes(self):
        return [code for code, _ in self]


def futur_reussi(texte):
    futur = concurrent.futures.Future()
    futur.set_result(texte)
    return futur


def futur_pris(_texte):
    from say4win.hotkey import RaccourciPris

    futur = concurrent.futures.Future()
    futur.set_exception(RaccourciPris(1409, "pris"))
    return futur


def ecrire_json(chemin, donnees):
    import json

    chemin.write_text(json.dumps(donnees), encoding="utf-8")


@pytest.fixture
def interface_restauree():
    from say4win import i18n

    avant = i18n._langue
    yield
    i18n._langue = avant


@pytest.fixture
def chemin(tmp_path, interface_restauree):
    return tmp_path / "parametres.json"


def test_premier_chargement_cree_le_fichier_sans_signalement(chemin):
    from say4win.application import Rechargeur

    signalements = Signalements()
    rechargeur = Rechargeur(chemin, signaler=signalements)
    assert chemin.exists()
    assert signalements == []
    assert rechargeur.reglages.voix["fr"] == "fr-FR-DeniseNeural"


def test_parametres_invalides_signales_au_demarrage(chemin):
    from say4win.application import Rechargeur

    ecrire_json(chemin, {"debit": "vite", "interface": "fr"})
    signalements = Signalements()
    Rechargeur(chemin, signaler=signalements)
    assert signalements == [("parametres_invalides", {"champs": "debit"})]


def test_fichier_illisible_signale_au_demarrage(chemin):
    from say4win.application import Rechargeur

    chemin.write_text("{ cassé", encoding="utf-8")
    signalements = Signalements()
    rechargeur = Rechargeur(chemin, signaler=signalements)
    assert signalements.codes() == ["parametres_illisibles"]
    assert rechargeur.parametres.debit == "+0%"


def test_rechargement_applique_voix_langues_et_debit(chemin):
    from say4win.application import Rechargeur

    signalements = Signalements()
    rechargeur = Rechargeur(chemin, signaler=signalements)
    ecrire_json(
        chemin,
        {"langues": ["en"], "voix": {"en": "en-GB-SoniaNeural"}, "debit": "+25%"},
    )
    rechargeur.recharger()
    assert rechargeur.reglages.voix == {"en": "en-GB-SoniaNeural"}
    assert rechargeur.reglages.detecteur.langues == ["en"]
    assert rechargeur.reglages.debit == "+25%"
    assert signalements.codes() == ["parametres_recharges"]


def test_rechargement_d_un_fichier_casse_garde_les_parametres(chemin):
    from say4win.application import Rechargeur

    ecrire_json(chemin, {"debit": "+25%"})
    signalements = Signalements()
    rechargeur = Rechargeur(chemin, signaler=signalements)
    chemin.write_text('{"debit": ', encoding="utf-8")
    rechargeur.recharger()
    assert rechargeur.parametres.debit == "+25%"
    assert "parametres_illisibles" in signalements.codes()


def test_rechargement_change_la_langue_de_l_interface(chemin):
    from say4win.application import Rechargeur
    from say4win.i18n import langue_courante

    ecrire_json(chemin, {"interface": "fr"})
    rechargeur = Rechargeur(chemin, signaler=Signalements())
    assert langue_courante() == "fr"
    ecrire_json(chemin, {"interface": "en"})
    rechargeur.recharger()
    assert langue_courante() == "en"


def test_rechargement_change_le_raccourci(chemin):
    from say4win.application import Rechargeur

    demandes = []
    signalements = Signalements()
    rechargeur = Rechargeur(
        chemin,
        signaler=signalements,
        changer_raccourci=lambda texte: demandes.append(texte) or futur_reussi(texte),
    )
    rechargeur.recharger()  # fichier inchangé : pas de demande
    ecrire_json(chemin, {"raccourci": "ctrl+alt+r"})
    rechargeur.recharger()
    assert demandes == ["ctrl+alt+r"]
    assert ("raccourci_change", {"raccourci": "ctrl+alt+r"}) in signalements


def test_raccourci_pris_au_rechargement_signale_et_ancien_conserve(chemin):
    from say4win.application import Rechargeur

    signalements = Signalements()
    rechargeur = Rechargeur(chemin, signaler=signalements, changer_raccourci=futur_pris)
    ecrire_json(chemin, {"raccourci": "ctrl+alt+r"})
    rechargeur.recharger()
    assert ("raccourci_conserve", {"nouveau": "ctrl+alt+r", "ancien": "alt+esc"}) in signalements


def test_raccourci_impose_en_ligne_de_commande_non_change(chemin):
    from say4win.application import Rechargeur

    demandes = []
    rechargeur = Rechargeur(
        chemin,
        signaler=Signalements(),
        changer_raccourci=lambda texte: demandes.append(texte) or futur_reussi(texte),
        raccourci_impose=True,
    )
    ecrire_json(chemin, {"raccourci": "ctrl+alt+r"})
    rechargeur.recharger()
    assert demandes == []


@pytest.mark.parametrize(
    ("code", "valeurs", "attendu"),
    [
        ("selection_vide", {}, "Aucun texte sélectionné."),
        ("parametres_invalides", {"champs": "debit"}, "valeurs par défaut utilisées pour : debit"),
        ("raccourci_conserve", {"nouveau": "a", "ancien": "b"}, "b reste actif"),
    ],
)
def test_messages_traduits(interface_restauree, code, valeurs, attendu):
    from say4win.application import message
    from say4win.i18n import definir_langue

    definir_langue("fr")
    assert attendu in message(code, **valeurs)


def test_message_d_echec_de_synthese_nomme_la_voix(interface_restauree):
    from say4win.application import message
    from say4win.i18n import definir_langue
    from say4win.synthese import ErreurSynthese

    definir_langue("en")
    texte = message("echec_lecture", ErreurSynthese("réseau", "en-US-AriaNeural"))
    assert texte.startswith("Speech synthesis failed with the voice en-US-AriaNeural")


# Bascule depuis le menu et états affichés (étape 5)


class Etats(list):
    def __init__(self):
        super().__init__()
        self.change = threading.Event()

    def __call__(self, statut):
        self.append(statut)
        self.change.set()

    def attendre(self, statut, delai=2):
        for _ in range(int(delai / 0.01)):
            if self and self[-1] == statut:
                return True
            threading.Event().wait(0.01)
        return False


def test_lancer_lit_un_texte_fourni_et_remplace_la_lecture_en_cours(boucle):
    lecture = LectureControlee()
    etats = Etats()
    bascule = Bascule(lambda: "sélection", lecture, boucle.soumettre, sur_etat=etats)
    bascule.appui()
    assert lecture.commencee.wait(2)
    lecture.commencee.clear()
    assert bascule.lancer("presse-papiers") == "lecture"
    assert lecture.annulee.wait(2)
    assert lecture.commencee.wait(2)
    assert lecture.textes == ["sélection", "presse-papiers"]
    # L'annulation de la première lecture n'a pas fait repasser l'état à « arret ».
    assert etats == ["attente", "lecture", "lecture"]


def test_etats_attente_lecture_puis_arret(boucle):
    lecture = LectureControlee()
    etats = Etats()
    bascule = Bascule(lambda: "x", lecture, boucle.soumettre, sur_etat=etats)
    bascule.appui()
    assert lecture.commencee.wait(2)
    assert etats[:2] == ["attente", "lecture"]
    assert bascule.arreter() is True
    assert etats.attendre("arret")
    assert bascule.arreter() is False


def test_etat_erreur_apres_un_echec(boucle):
    etats = Etats()
    bascule = Bascule(
        lambda: "x", LectureControlee(RuntimeError("panne")), boucle.soumettre, sur_etat=etats
    )
    bascule.appui()
    assert etats.attendre("erreur")


def test_lancer_un_texte_vide_signale_sans_lire(boucle):
    signalements = Signalements()
    bascule = Bascule(lambda: None, LectureControlee(), boucle.soumettre, signalements)
    assert bascule.lancer("  ") == "vide"
    assert signalements.codes() == ["selection_vide"]


# Rechargeur.modifier et Controleur (menu)


def test_modifier_ecrit_le_fichier_et_applique_sans_signalement(chemin):
    import json

    from say4win.application import Rechargeur

    signalements = Signalements()
    appels = []
    rechargeur = Rechargeur(chemin, signaler=signalements)
    rechargeur.apres_ecriture = lambda: appels.append("ecrit")
    rechargeur.sur_changement = lambda: appels.append("change")
    rechargeur.modifier(debit="+25%")
    assert json.loads(chemin.read_text(encoding="utf-8"))["debit"] == "+25%"
    assert rechargeur.reglages.debit == "+25%"
    assert appels == ["ecrit", "change"]
    assert signalements == []


class FauxDemarrage:
    def __init__(self, actif=False):
        self.actif = actif

    def est_active(self):
        return self.actif

    def definir(self, actif):
        self.actif = actif
        return actif


class FausseBascule:
    def __init__(self):
        self.appels = []
        self.signalements = Signalements()

    def lancer(self, texte):
        self.appels.append(("lancer", texte))

    def arreter(self):
        self.appels.append(("arreter",))

    def signaler(self, *args, **kwargs):
        self.signalements(*args, **kwargs)


@pytest.fixture
def controleur(chemin):
    from say4win.application import Controleur, Rechargeur

    rechargeur = Rechargeur(chemin, signaler=Signalements())
    affichages = []
    c = Controleur(
        rechargeur,
        FausseBascule(),
        lire_presse_papiers=lambda: "texte copié",
        demarrage=FauxDemarrage(),
        ouvrir_parametres=lambda: None,
        ouvrir_journaux=lambda: None,
        a_propos=lambda: None,
        quitter=lambda: None,
        raccourci=lambda: "alt+esc",
    )
    c.afficher = affichages.append
    rechargeur.sur_changement = c.rafraichir
    c.affichages = affichages
    return c


def test_menu_lire_le_presse_papiers(controleur):
    controleur.lire_presse_papiers()
    assert controleur.bascule.appels == [("lancer", "texte copié")]


def test_menu_presse_papiers_indisponible_signale(controleur):
    def bloque():
        raise OSError("accès refusé")

    controleur._lire_presse_papiers = bloque
    controleur.lire_presse_papiers()
    assert controleur.bascule.appels == []
    assert controleur.bascule.signalements.codes() == ["presse_papiers_indisponible"]


def test_menu_choisir_une_voix(controleur):
    controleur.choisir_voix("fr", "fr-FR-HenriNeural")
    assert controleur.rechargeur.parametres.voix["fr"] == "fr-FR-HenriNeural"
    assert controleur.rechargeur.reglages.voix["fr"] == "fr-FR-HenriNeural"
    assert controleur.affichages[-1].parametres.voix["fr"] == "fr-FR-HenriNeural"


def test_menu_retirer_puis_ajouter_une_langue(controleur):
    from say4win.voix import Voix

    controleur.basculer_langue("ar")
    assert controleur.rechargeur.parametres.langues == ("fr", "en")
    controleur.definir_voix_connues([Voix("de-DE-KatjaNeural", "de-DE", "Female")])
    controleur.basculer_langue("de")
    p = controleur.rechargeur.parametres
    assert p.langues == ("fr", "en", "de")
    assert p.voix["de"] == "de-DE-KatjaNeural"
    assert controleur.rechargeur.reglages.detecteur.langues == ["fr", "en", "de"]


def test_menu_langue_sans_voix_connue_ignoree(controleur):
    controleur.basculer_langue("ja")
    assert controleur.rechargeur.parametres.langues == ("fr", "en", "ar")


def test_menu_derniere_langue_non_retiree(controleur):
    controleur.basculer_langue("ar")
    controleur.basculer_langue("en")
    controleur.basculer_langue("fr")
    assert controleur.rechargeur.parametres.langues == ("fr",)


def test_menu_debit(controleur):
    controleur.choisir_debit("+50%")
    assert controleur.rechargeur.reglages.debit == "+50%"


def test_menu_demarrage_suit_le_registre_et_le_parametre(controleur):
    controleur.basculer_demarrage()
    assert controleur.demarrage.actif is True
    assert controleur.rechargeur.parametres.demarrage_auto is True
    assert controleur.etat().demarrage_actif is True
    controleur.basculer_demarrage()
    assert controleur.rechargeur.parametres.demarrage_auto is False
    assert controleur.etat().demarrage_actif is False


def test_etat_erreur_si_aucun_raccourci_enregistre(controleur):
    assert controleur.etat().statut == "pret"
    controleur._raccourci_actif = lambda: False
    assert controleur.etat().statut == "erreur"
    controleur.sur_etat("lecture")
    assert controleur.etat().statut == "lecture"


def test_menu_arreter(controleur):
    controleur.arreter()
    assert controleur.bascule.appels == [("arreter",)]


def test_lancer_un_texte_vide_pendant_une_lecture_revient_a_arret(boucle):
    lecture = LectureControlee()
    etats = Etats()
    bascule = Bascule(lambda: "x", lecture, boucle.soumettre, sur_etat=etats)
    bascule.appui()
    assert lecture.commencee.wait(2)
    assert bascule.lancer("") == "vide"
    assert lecture.annulee.wait(2)
    assert etats.attendre("arret")


def test_fin_normale_de_la_lecture(boucle):
    etats = Etats()

    async def courte(_texte):
        await asyncio.sleep(0)

    bascule = Bascule(lambda: "x", courte, boucle.soumettre, sur_etat=etats)
    bascule.appui()
    assert etats.attendre("fin")
    assert etats == ["attente", "lecture", "fin"]


def test_selection_vide_passe_par_attente_puis_arret(boucle):
    etats = Etats()
    bascule = Bascule(lambda: "", LectureControlee(), boucle.soumettre, sur_etat=etats)
    assert bascule.appui() == "vide"
    assert etats == ["attente", "arret"]


def test_capture_en_erreur_passe_par_attente_puis_arret(boucle):
    def bloque():
        raise OSError("presse-papiers tenu")

    etats = Etats()
    bascule = Bascule(bloque, LectureControlee(), boucle.soumettre, sur_etat=etats)
    assert bascule.appui() == "erreur"
    assert etats == ["attente", "arret"]


# Panneau de lecture piloté par le Controleur (étape 5 bis)


class FauxPanneau:
    def __init__(self):
        self.appels = []

    def __getattr__(self, nom):
        return lambda *args: self.appels.append((nom, *args))


class FausseSortie:
    def __init__(self):
        self.en_pause = False

    def pause(self):
        self.en_pause = True

    def reprendre(self):
        self.en_pause = False


@pytest.fixture
def avec_panneau(controleur):
    controleur.panneau = FauxPanneau()
    controleur.sortie = FausseSortie()
    controleur.bascule.en_lecture = True
    return controleur


@pytest.mark.parametrize(
    ("etat", "appel", "statut"),
    [
        ("attente", ("montrer",), "lecture"),
        ("lecture", ("montrer",), "lecture"),
        ("fin", ("fermer", 1.0), "pret"),
        ("arret", ("fermer", 0.0), "pret"),
        ("erreur", ("fermer", 0.0), "erreur"),
    ],
)
def test_panneau_suit_l_etat_de_la_lecture(avec_panneau, etat, appel, statut):
    avec_panneau.sur_etat(etat)
    assert avec_panneau.panneau.appels == [appel]
    assert avec_panneau.etat().statut == statut


def test_panneau_desactive_ne_s_affiche_pas(avec_panneau):
    avec_panneau.basculer_panneau()
    assert avec_panneau.rechargeur.parametres.panneau is False
    avec_panneau.sur_etat("attente")
    assert avec_panneau.panneau.appels == []


def test_premier_son_anime_le_panneau(avec_panneau):
    avec_panneau.son_commence()
    assert avec_panneau.panneau.appels == [("jouer",)]


def test_pause_et_reprise_depuis_le_panneau(avec_panneau):
    avec_panneau.basculer_pause()
    assert avec_panneau.sortie.en_pause
    avec_panneau.basculer_pause()
    assert not avec_panneau.sortie.en_pause
    assert avec_panneau.panneau.appels == [("pause", True), ("pause", False)]


def test_pause_sans_lecture_ignoree(avec_panneau):
    avec_panneau.bascule.en_lecture = False
    avec_panneau.basculer_pause()
    assert not avec_panneau.sortie.en_pause


def test_nouvelle_lecture_et_arret_levent_la_pause(avec_panneau):
    avec_panneau.basculer_pause()
    avec_panneau.sur_etat("attente")
    assert not avec_panneau.sortie.en_pause
    avec_panneau.basculer_pause()
    avec_panneau.sur_etat("arret")
    assert not avec_panneau.sortie.en_pause


def test_position_du_panneau_memorisee(avec_panneau):
    avec_panneau.memoriser_position(120, -40)
    assert avec_panneau.rechargeur.parametres.panneau_position == (120, -40)


# Mises à jour (CONCEPTION.md, 6.4)


class FauxService:
    def __init__(self, publication=None, installee=True, echec=None):
        from say4win.mises_a_jour import Publication

        self.publication = publication or Publication("0.2.0", "https://page", "u", "e")
        self.resultat = self.publication
        self._installee = installee
        self.echec = echec
        self.appels = []
        self.pendant = lambda: None  # ce qui arrive pendant le téléchargement

    def rechercher(self):
        self.appels.append("rechercher")
        if isinstance(self.resultat, Exception):
            raise self.resultat
        return self.resultat

    def telecharger(self, publication, progression, annule):
        self.appels.append(("telecharger", publication.version))
        progression(10, 100)
        self.pendant()
        if annule():
            from say4win.mises_a_jour import TelechargementAnnule

            raise TelechargementAnnule
        if self.echec:
            raise self.echec
        return Path(r"C:\temp\say4win-0.2.0-setup.exe")

    def installee(self):
        return self._installee

    def installer(self, chemin):
        self.appels.append(("installer", chemin))

    def ouvrir_page(self, url):
        self.appels.append(("ouvrir_page", url))


@pytest.fixture
def avec_service(controleur):
    service = FauxService()
    controleur.mises_a_jour = service
    controleur.en_fond = lambda fonction: fonction()  # synchrone en test
    return controleur, service


def test_case_des_mises_a_jour(controleur):
    assert controleur.rechargeur.parametres.mises_a_jour
    controleur.basculer_mises_a_jour()
    assert not controleur.rechargeur.parametres.mises_a_jour
    assert not charger(controleur.rechargeur.chemin).parametres.mises_a_jour


def test_recherche_manuelle_trouve_une_version(avec_service):
    controleur, service = avec_service
    controleur.rechercher_mises_a_jour()
    assert controleur.etat().mise_a_jour == "0.2.0"
    assert controleur.bascule.signalements == [("maj_disponible", {"version": "0.2.0"})]


def test_recherche_manuelle_deja_a_jour(avec_service):
    controleur, service = avec_service
    service.resultat = None
    controleur.rechercher_mises_a_jour()
    assert controleur.etat().mise_a_jour is None
    assert controleur.bascule.signalements.codes() == ["maj_a_jour"]


def test_recherche_manuelle_sans_reseau(avec_service):
    controleur, service = avec_service
    service.resultat = OSError("réseau")
    controleur.rechercher_mises_a_jour()
    assert controleur.bascule.signalements.codes() == ["maj_echec"]


def test_recherche_automatique_notifie_une_seule_fois_par_version(avec_service):
    controleur, service = avec_service
    controleur.publication_trouvee(service.publication)
    controleur.publication_trouvee(service.publication)
    controleur.publication_trouvee(None)  # sans réseau ou à jour : rien
    assert controleur.bascule.signalements.codes() == ["maj_disponible"]
    assert controleur.etat().mise_a_jour == "0.2.0"
    # Aucune lecture interrompue sans clic.
    assert controleur.bascule.appels == []
    assert len(controleur.affichages) >= 1


def test_installer_arrete_la_lecture_telecharge_puis_installe(avec_service):
    controleur, service = avec_service
    controleur.publication_trouvee(service.publication)
    controleur.installer_mise_a_jour()
    assert controleur.bascule.appels == [("arreter",)]
    assert service.appels == [
        ("telecharger", "0.2.0"),
        ("installer", Path(r"C:\temp\say4win-0.2.0-setup.exe")),
    ]
    assert controleur.bascule.signalements.codes() == ["maj_disponible", "maj_telechargement"]


def test_installer_refuse_un_fichier_corrompu(avec_service):
    from say4win.mises_a_jour import EmpreinteInvalide

    controleur, service = avec_service
    service.echec = EmpreinteInvalide("empreinte différente")
    controleur.publication_trouvee(service.publication)
    controleur.installer_mise_a_jour()
    assert ("installer", Path(r"C:\temp\say4win-0.2.0-setup.exe")) not in service.appels
    assert controleur.bascule.signalements.codes()[-1] == "maj_corrompue"


def test_installer_sans_reseau(avec_service):
    controleur, service = avec_service
    service.echec = OSError("réseau")
    controleur.publication_trouvee(service.publication)
    controleur.installer_mise_a_jour()
    assert controleur.bascule.signalements.codes()[-1] == "maj_impossible"
    assert service.appels == [("telecharger", "0.2.0")]


def test_copie_non_installee_ouvre_la_page(avec_service):
    controleur, service = avec_service
    service._installee = False
    controleur.publication_trouvee(service.publication)
    controleur.installer_mise_a_jour()
    assert service.appels == [("ouvrir_page", "https://page")]
    assert controleur.bascule.appels == []


def test_installer_sans_version_disponible_ne_fait_rien(avec_service):
    controleur, service = avec_service
    controleur.installer_mise_a_jour()
    assert service.appels == []


def test_messages_des_mises_a_jour():
    from say4win.application import message

    for code, valeurs in [
        ("maj_disponible", {"version": "0.2.0"}),
        ("maj_a_jour", {"version": "0.1.0"}),
        ("maj_echec", {}),
        ("maj_telechargement", {"version": "0.2.0"}),
        ("maj_corrompue", {}),
        ("maj_impossible", {}),
    ]:
        texte = message(code, OSError("x"), **valeurs)
        assert texte != code and "{" not in texte


def test_delai_du_premier_son_journalise_une_fois_par_appui(controleur, caplog):
    # Critère d'acceptation 1 (moins d'une seconde et demie) : mesuré dans le journal.
    with caplog.at_level(logging.INFO, logger="say4win.application"):
        controleur.son_commence()  # sans appui (menu) : pas de mesure
        controleur.sur_etat("attente")
        controleur.son_commence()
        controleur.son_commence()  # segment suivant : pas de nouvelle mesure
    mesures = [r.getMessage() for r in caplog.records if "Premier son" in r.getMessage()]
    assert len(mesures) == 1
    assert re.fullmatch(r"Premier son \d+ ms après l'appui", mesures[0])


# Fenêtre de progression de la mise à jour (étape 12)


class FausseFenetre:
    def __init__(self, version, sur_annulation, ouvrable=True):
        self.version = version
        self.annuler = sur_annulation
        self.ouvrable = ouvrable
        self.appels = []

    def demarrer(self):
        return self.ouvrable

    def avancer(self, recus, total):
        self.appels.append(("avancer", recus, total))

    def installer(self):
        self.appels.append("installer")

    def echouer(self, texte):
        self.appels.append(("echouer", texte))

    def fermer(self):
        self.appels.append("fermer")


@pytest.fixture
def avec_fenetre(avec_service):
    controleur, service = avec_service
    fenetres = []

    def creer(version, sur_annulation):
        fenetres.append(FausseFenetre(version, sur_annulation))
        return fenetres[-1]

    controleur.creer_fenetre_maj = creer
    controleur.publication_trouvee(service.publication)
    controleur.bascule.signalements.clear()
    return controleur, service, fenetres


def test_la_mise_a_jour_montre_sa_progression(avec_fenetre):
    controleur, service, fenetres = avec_fenetre
    controleur.installer_mise_a_jour()
    assert [f.version for f in fenetres] == ["0.2.0"]
    # Elle reste ouverte pendant le lancement de l'installateur.
    assert fenetres[0].appels == [("avancer", 10, 100), "installer"]
    assert service.appels[-1][0] == "installer"
    # La fenêtre remplace la notification.
    assert controleur.bascule.signalements.codes() == []


def test_annuler_la_mise_a_jour_n_installe_rien(avec_fenetre):
    controleur, service, fenetres = avec_fenetre
    service.pendant = lambda: fenetres[0].annuler()
    controleur.installer_mise_a_jour()
    assert service.appels == [("telecharger", "0.2.0")]
    assert fenetres[0].appels[-1] == "fermer"
    assert controleur.bascule.signalements.codes() == []
    # Annulée, elle reste proposée et peut être relancée.
    assert controleur.etat().mise_a_jour == "0.2.0"
    service.pendant = lambda: None
    controleur.installer_mise_a_jour()
    assert service.appels[-1][0] == "installer"


def test_un_second_clic_ne_telecharge_pas_deux_fois(avec_fenetre):
    controleur, service, fenetres = avec_fenetre
    service.pendant = controleur.installer_mise_a_jour
    controleur.installer_mise_a_jour()
    assert len(fenetres) == 1
    assert [a[0] for a in service.appels] == ["telecharger", "installer"]


def test_un_echec_reste_affiche_dans_la_fenetre(avec_fenetre):
    controleur, service, fenetres = avec_fenetre
    service.echec = OSError("réseau")
    controleur.installer_mise_a_jour()
    nom, texte = fenetres[0].appels[-1]
    assert nom == "echouer" and "réseau" in texte
    assert controleur.bascule.signalements.codes() == ["maj_impossible"]


def test_relancer_apres_un_echec_ferme_l_ancienne_fenetre(avec_fenetre):
    controleur, service, fenetres = avec_fenetre
    service.echec = OSError("réseau")
    controleur.installer_mise_a_jour()
    service.echec = None
    controleur.installer_mise_a_jour()
    assert fenetres[0].appels[-1] == "fermer"
    assert fenetres[1].appels[-1] == "installer"


def test_installateur_impossible_a_lancer(avec_fenetre):
    controleur, service, fenetres = avec_fenetre

    def refuser(_chemin):
        raise OSError("bloqué")

    service.installer = refuser
    controleur.installer_mise_a_jour()
    assert fenetres[0].appels[-1][0] == "echouer"
    assert controleur.bascule.signalements.codes() == ["maj_impossible"]


def test_sans_fenetre_la_notification_reste(avec_fenetre):
    controleur, service, _ = avec_fenetre
    controleur.creer_fenetre_maj = lambda v, a: FausseFenetre(v, a, ouvrable=False)
    controleur.installer_mise_a_jour()
    assert controleur.bascule.signalements.codes() == ["maj_telechargement"]
    assert service.appels[-1][0] == "installer"


def test_quitter_annule_le_telechargement(avec_fenetre):
    controleur, service, fenetres = avec_fenetre
    service.pendant = controleur.abandonner_mise_a_jour
    controleur.installer_mise_a_jour()
    assert service.appels == [("telecharger", "0.2.0")]
    assert "fermer" in fenetres[0].appels


def test_seule_l_annonce_d_une_version_est_cliquable(avec_service):
    controleur, service = avec_service
    controleur.publication_trouvee(service.publication)
    assert controleur.action_de_notification("maj_a_jour") is None
    assert controleur.action_de_notification("selection_vide") is None
    controleur.action_de_notification("maj_disponible")()
    assert service.appels[-1][0] == "installer"
