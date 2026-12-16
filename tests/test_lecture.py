import asyncio
import time
from pathlib import Path

import miniaudio
import pytest

from say4win.lecture import CANAUX, FREQUENCE, SortieMiniaudio, decoder, morceaux

# « Bonjour. » lu par fr-FR-DeniseNeural (environ 1,9 s), produit par edge-tts.
BONJOUR = (Path(__file__).parent / "donnees" / "bonjour.mp3").read_bytes()
DUREE_BONJOUR = 1.872


def test_decoder_donne_du_24_khz_mono():
    echantillons = decoder(BONJOUR)
    assert len(echantillons) / (FREQUENCE * CANAUX) == pytest.approx(DUREE_BONJOUR, abs=0.05)
    assert echantillons.typecode == "h"


def test_decoder_refuse_un_mp3_invalide():
    with pytest.raises(ValueError):
        decoder(b"ceci n'est pas un mp3")


def test_morceaux_respecte_le_nombre_de_trames_demande():
    appels = []
    generateur = morceaux(list(range(10)), lambda: appels.append("fini"))
    next(generateur)
    assert generateur.send(4) == [0, 1, 2, 3]
    assert generateur.send(4) == [4, 5, 6, 7]
    assert generateur.send(4) == [8, 9]
    assert appels == []
    with pytest.raises(StopIteration):
        generateur.send(4)
    assert appels == ["fini"]


# Le pilote NULL de miniaudio simule un périphérique en temps réel, sans carte son :
# ces tests passent aussi dans la CI.
SORTIE_MUETTE = SortieMiniaudio(backends=[miniaudio.Backend.NULL])


def test_jouer_dure_le_temps_du_son():
    debut = time.monotonic()
    asyncio.run(SORTIE_MUETTE.jouer(BONJOUR))
    duree = time.monotonic() - debut
    assert DUREE_BONJOUR - 0.1 < duree < DUREE_BONJOUR + 1.0


def test_annuler_jouer_coupe_le_son_aussitot():
    async def scenario():
        tache = asyncio.create_task(SORTIE_MUETTE.jouer(BONJOUR))
        await asyncio.sleep(0.3)
        debut = time.monotonic()
        tache.cancel()
        with pytest.raises(asyncio.CancelledError):
            await tache
        return time.monotonic() - debut

    # Critère d'acceptation 3 de la conception : arrêt en moins de 200 ms.
    assert asyncio.run(scenario()) < 0.2


def test_jouer_un_son_vide_ne_fait_rien():
    asyncio.run(SORTIE_MUETTE.jouer(b""))
