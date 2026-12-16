"""Tests qui appellent le vrai service de Microsoft : `pytest -m reseau`."""

import asyncio

import pytest

from say4win.lecture import CANAUX, FREQUENCE, decoder
from say4win.synthese import ErreurSynthese, synthetiser

pytestmark = pytest.mark.reseau


@pytest.mark.parametrize(
    ("texte", "voix"),
    [
        ("Bonjour, ceci est un essai.", "fr-FR-DeniseNeural"),
        ("Hello, this is a test.", "en-US-AriaNeural"),
        ("مرحبا، هذا اختبار.", "ar-TN-ReemNeural"),
    ],
)
def test_les_voix_par_defaut_produisent_un_mp3_lisible(texte, voix):
    mp3 = asyncio.run(synthetiser(texte, voix))
    duree = len(decoder(mp3)) / (FREQUENCE * CANAUX)
    assert 0.5 < duree < 10


def test_une_voix_inconnue_echoue_clairement():
    async def sans_attente(_duree):
        pass

    with pytest.raises(ErreurSynthese, match="xx-XX-PersonneNeural"):
        asyncio.run(synthetiser("Bonjour.", "xx-XX-PersonneNeural", dormir=sans_attente))
