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


def test_liste_des_voix_du_service(tmp_path):
    from say4win.voix import catalogue, voix_de_langue

    voix = asyncio.run(catalogue(tmp_path / "voix.json"))
    assert {"en-US-AriaNeural", "ar-TN-ReemNeural"} <= {v.nom for v in voix}
    for code in ("fr", "en", "ar"):
        assert voix_de_langue(voix, code)
    assert (tmp_path / "voix.json").exists()
    # La liste publiée est incomplète : Denise n'y figure plus (décembre 2026) mais
    # fonctionne, voir test_les_voix_par_defaut_produisent_un_mp3_lisible.


@pytest.mark.parametrize("voix", ["fr-FR-HenriNeural", "en-US-GuyNeural", "ar-TN-HediNeural"])
def test_les_voix_alternatives_du_menu_fonctionnent(voix):
    mp3 = asyncio.run(synthetiser("Bonjour. Hello. مرحبا.", voix))
    assert len(mp3) > 1000


def test_recherche_des_mises_a_jour_sur_github():
    from say4win import mises_a_jour

    # Aucune Release plus récente que 99.0.0 : la réponse (404 ou dernière Release) est
    # comprise sans erreur.
    assert mises_a_jour.rechercher("99.0.0") is None
