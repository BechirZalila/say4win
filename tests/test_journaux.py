import asyncio
import logging
import logging.handlers
import threading

import pytest

from say4win import journaux
from say4win.application import Bascule, BoucleDeFond, preparer, reglages_depuis
from say4win.parametres import Parametres
from say4win.synthese import ErreurSynthese, lire

SECRET = (
    "Le code du coffre est quarante-deux. "
    "The vault password is swordfish. "
    "كلمة السر هي البحر الأزرق العميق."
)
MOTS_SECRETS = ["coffre", "quarante", "swordfish", "vault", "البحر"]


@pytest.fixture
def journal(tmp_path):
    racine = logging.getLogger()
    avant = list(racine.handlers), racine.level
    chemin = journaux.configurer(tmp_path / "logs", logging.DEBUG)
    yield chemin
    for gestionnaire in list(racine.handlers):
        if getattr(gestionnaire, "_say4win", False):
            racine.removeHandler(gestionnaire)
            gestionnaire.close()
    racine.handlers[:], racine.level = avant


def contenu(chemin):
    for gestionnaire in logging.getLogger().handlers:
        gestionnaire.flush()
    return chemin.read_text(encoding="utf-8") if chemin.exists() else ""


def test_dossier_dans_localappdata(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert journaux.dossier() == tmp_path / "say4win" / "logs"


def test_les_messages_vont_dans_le_fichier(journal):
    logging.getLogger("say4win.essai").info("message de test")
    assert "message de test" in contenu(journal)


def test_configurer_deux_fois_ne_double_pas_les_lignes(journal, tmp_path):
    journaux.configurer(tmp_path / "logs", logging.DEBUG)
    logging.getLogger("say4win.essai").info("une seule fois")
    assert contenu(journal).count("une seule fois") == 1


def test_rotation_trois_fichiers_au_plus(journal):
    gestionnaire = next(
        h
        for h in logging.getLogger().handlers
        if isinstance(h, logging.handlers.RotatingFileHandler)
    )
    gestionnaire.maxBytes = 2000
    for numero in range(200):
        logging.getLogger("say4win.essai").info("ligne %d %s", numero, "x" * 50)
    fichiers = sorted(p.name for p in journal.parent.iterdir())
    assert fichiers == ["say4win.log", "say4win.log.1", "say4win.log.2"]


class SortieMuette:
    async def jouer(self, mp3):
        await asyncio.sleep(0)


def test_aucun_texte_lu_dans_les_journaux(journal):
    """Test de non-fuite : capture, segmentation, synthèse ratée puis réussie, arrêt."""
    echecs = {"restants": 1}

    async def synthetiseur(texte, voix, debit, recevoir):
        logging.getLogger("say4win.synthese").warning(
            "Échec de synthèse (voix %s, %d caractères)", voix, len(texte)
        )
        if echecs["restants"]:
            echecs["restants"] -= 1
            raise ErreurSynthese("synthèse impossible avec la voix " + voix, voix)
        recevoir(b"mp3")

    reglages = reglages_depuis(Parametres())
    fond = BoucleDeFond()
    fin = threading.Event()
    signalements = []
    try:

        async def lire_texte(texte):
            segments = preparer(texte, reglages.detecteur, reglages.voix)
            try:
                await lire(segments, SortieMuette(), synthetiseur=synthetiseur)
            finally:
                fin.set()

        bascule = Bascule(
            lambda: SECRET,
            lire_texte,
            fond.soumettre,
            lambda code, erreur=None, **v: signalements.append(code),
        )
        for _ in range(2):  # une lecture en échec, puis une lecture complète
            fin.clear()
            assert bascule.appui() == "lecture"
            assert fin.wait(5)
            while bascule.en_lecture:
                threading.Event().wait(0.01)
    finally:
        fond.fermer()
    texte = contenu(journal)
    assert "caractères" in texte and "fr,en,ar" in texte
    for mot in MOTS_SECRETS:
        assert mot not in texte
    assert signalements == ["echec_lecture"]
