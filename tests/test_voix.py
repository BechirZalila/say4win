import asyncio
import json

import pytest

from say4win.voix import VALIDITE, Voix, catalogue, voix_de_langue

BRUTES = [
    {"ShortName": "fr-CA-SylvieNeural", "Locale": "fr-CA", "Gender": "Female"},
    {"ShortName": "fr-FR-HenriNeural", "Locale": "fr-FR", "Gender": "Male"},
    {"ShortName": "fr-FR-DeniseNeural", "Locale": "fr-FR", "Gender": "Female"},
    {"ShortName": "en-US-AriaNeural", "Locale": "en-US", "Gender": "Female"},
    {"ShortName": "ar-EG-SalmaNeural", "Locale": "ar-EG", "Gender": "Female"},
    {"ShortName": "ar-TN-ReemNeural", "Locale": "ar-TN", "Gender": "Female"},
]


class FauxService:
    def __init__(self, reponse=BRUTES):
        self.reponse = reponse
        self.appels = 0

    async def __call__(self):
        self.appels += 1
        if isinstance(self.reponse, Exception):
            raise self.reponse
        return self.reponse


@pytest.fixture
def chemin(tmp_path):
    return tmp_path / "say4win" / "voix.json"


def charger(chemin, service, maintenant):
    return asyncio.run(catalogue(chemin, lister=service, maintenant=lambda: maintenant))


def test_premier_appel_interroge_le_service_et_ecrit_le_cache(chemin):
    service = FauxService()
    voix = charger(chemin, service, 1000.0)
    assert service.appels == 1
    assert Voix("fr-FR-DeniseNeural", "fr-FR", "Female") in voix
    assert json.loads(chemin.read_text(encoding="utf-8"))["date"] == 1000.0


def test_cache_recent_utilise_sans_reseau(chemin):
    charger(chemin, FauxService(), 1000.0)
    service = FauxService()
    voix = charger(chemin, service, 1000.0 + VALIDITE - 1)
    assert service.appels == 0
    assert len(voix) == len(BRUTES)


def test_cache_perime_rafraichi(chemin):
    charger(chemin, FauxService(), 1000.0)
    service = FauxService(BRUTES[:2])
    voix = charger(chemin, service, 1000.0 + VALIDITE + 1)
    assert service.appels == 1
    assert len(voix) == 2


def test_cache_perime_garde_si_le_service_est_injoignable(chemin):
    charger(chemin, FauxService(), 1000.0)
    voix = charger(chemin, FauxService(ConnectionError("hors ligne")), 1000.0 + VALIDITE + 1)
    assert len(voix) == len(BRUTES)


def test_ni_cache_ni_reseau_liste_vide(chemin):
    assert charger(chemin, FauxService(ConnectionError("hors ligne")), 1000.0) == []
    assert not chemin.exists()


def test_reponse_vide_ne_remplace_pas_le_cache(chemin):
    charger(chemin, FauxService(), 1000.0)
    voix = charger(chemin, FauxService([]), 1000.0 + VALIDITE + 1)
    assert len(voix) == len(BRUTES)


def test_cache_corrompu_ignore(chemin):
    chemin.parent.mkdir(parents=True)
    chemin.write_text("{ cassé", encoding="utf-8")
    service = FauxService()
    assert len(charger(chemin, service, 1000.0)) == len(BRUTES)
    assert service.appels == 1


def test_horloge_reculee_rafraichit(chemin):
    charger(chemin, FauxService(), 5000.0)
    service = FauxService()
    charger(chemin, service, 1000.0)
    assert service.appels == 1


def test_voix_d_une_langue_region_principale_en_tete():
    voix = [Voix(v["ShortName"], v["Locale"], v["Gender"]) for v in BRUTES]
    assert [v.nom for v in voix_de_langue(voix, "fr")] == [
        "fr-FR-DeniseNeural",
        "fr-FR-HenriNeural",
        "fr-CA-SylvieNeural",
    ]
    assert [v.nom for v in voix_de_langue(voix, "ar")] == [
        "ar-TN-ReemNeural",
        "ar-EG-SalmaNeural",
    ]
    assert voix_de_langue(voix, "de") == []
