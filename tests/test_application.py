import asyncio
import threading
import uuid

import pytest

from say4win.application import Bascule, BoucleDeFond, DejaLance, InstanceUnique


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

    from say4win.application import preparer, voix_par_langue
    from say4win.langues import Detecteur

    texte = (
        "Ceci est un texte secret en français. "
        "This is a secret text written in English. "
        "هذا نص سري مكتوب باللغة العربية."
    )
    with caplog.at_level(logging.DEBUG):
        segments = preparer(texte, Detecteur(), voix_par_langue())
    assert [voix for _, voix in segments] == [
        "fr-FR-DeniseNeural",
        "en-US-AriaNeural",
        "ar-TN-ReemNeural",
    ]
    assert "fr,en,ar" in caplog.text
    assert "secret" not in caplog.text and "سري" not in caplog.text


def test_voix_unique_pour_toutes_les_langues():
    from say4win.application import voix_par_langue
    from say4win.langues import LANGUES_PAR_DEFAUT

    assert voix_par_langue("x-Voix") == {code: "x-Voix" for code in LANGUES_PAR_DEFAUT}
