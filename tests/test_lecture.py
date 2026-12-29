import asyncio
import threading
import time
from pathlib import Path

import miniaudio
import pytest

from say4win.lecture import CANAUX, FREQUENCE, SortieMiniaudio, decoder, decoder_flux, morceaux
from say4win.synthese import FluxMp3

# « Bonjour. » lu par fr-FR-DeniseNeural (environ 1,9 s), produit par edge-tts.
BONJOUR = (Path(__file__).parent / "donnees" / "bonjour.mp3").read_bytes()
DUREE_BONJOUR = 1.872


def complet(mp3):
    flux = FluxMp3()
    flux.ajouter(mp3)
    flux.terminer()
    return flux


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
    asyncio.run(SORTIE_MUETTE.jouer(complet(BONJOUR)))
    duree = time.monotonic() - debut
    assert DUREE_BONJOUR - 0.1 < duree < DUREE_BONJOUR + 1.0


def test_annuler_jouer_coupe_le_son_aussitot():
    async def scenario():
        tache = asyncio.create_task(SORTIE_MUETTE.jouer(complet(BONJOUR)))
        await asyncio.sleep(0.3)
        debut = time.monotonic()
        tache.cancel()
        with pytest.raises(asyncio.CancelledError):
            await tache
        return time.monotonic() - debut

    # Critère d'acceptation 3 de la conception : arrêt en moins de 200 ms.
    assert asyncio.run(scenario()) < 0.2


def test_jouer_un_son_vide_ne_fait_rien():
    asyncio.run(SORTIE_MUETTE.jouer(complet(b"")))


# Pause et premier son (étape 5 bis)


def test_morceaux_en_pause_rend_du_silence_sans_avancer():
    pause = {"active": False}
    generateur = morceaux(list(range(1, 7)), lambda: None, lambda: pause["active"])
    next(generateur)
    assert generateur.send(2) == [1, 2]
    pause["active"] = True
    assert generateur.send(2) == [0, 0]
    assert generateur.send(3) == [0, 0, 0]
    pause["active"] = False
    assert generateur.send(2) == [3, 4]


def test_silence_du_meme_type_que_les_echantillons():
    import array

    generateur = morceaux(array.array("h", [5, 6]), lambda: None, lambda: True)
    next(generateur)
    silence = generateur.send(3)
    assert silence == array.array("h", [0, 0, 0])


def test_la_pause_allonge_la_lecture_et_signale_le_son():
    import miniaudio

    debuts = []
    sortie = SortieMiniaudio(backends=[miniaudio.Backend.NULL], sur_son=lambda: debuts.append(1))

    async def scenario():
        tache = asyncio.create_task(sortie.jouer(complet(BONJOUR)))
        await asyncio.sleep(0.3)
        sortie.pause()
        assert sortie.en_pause
        await asyncio.sleep(0.8)
        sortie.reprendre()
        await tache

    debut = time.monotonic()
    asyncio.run(scenario())
    duree = time.monotonic() - debut
    assert duree > DUREE_BONJOUR + 0.6
    assert debuts == [1]


def test_annuler_pendant_la_pause_coupe_aussitot():
    import miniaudio

    sortie = SortieMiniaudio(backends=[miniaudio.Backend.NULL])

    async def scenario():
        tache = asyncio.create_task(sortie.jouer(complet(BONJOUR)))
        await asyncio.sleep(0.2)
        sortie.pause()
        await asyncio.sleep(0.2)
        debut = time.monotonic()
        tache.cancel()
        with pytest.raises(asyncio.CancelledError):
            await tache
        return time.monotonic() - debut

    assert asyncio.run(scenario()) < 0.2


# Lecture en flux (étape 12)


def test_le_son_commence_avant_la_fin_du_flux():
    debuts = []
    sortie = SortieMiniaudio(
        backends=[miniaudio.Backend.NULL], sur_son=lambda: debuts.append(time.monotonic())
    )

    async def scenario():
        flux = FluxMp3()
        tache = asyncio.create_task(sortie.jouer(flux))
        await asyncio.sleep(0.1)
        assert debuts == []  # rien à jouer : le premier son n'est pas annoncé
        flux.ajouter(BONJOUR[: len(BONJOUR) // 2])
        await asyncio.sleep(0.4)
        avant_la_fin = len(debuts)
        flux.ajouter(BONJOUR[len(BONJOUR) // 2 :])
        flux.terminer()
        await tache
        return avant_la_fin

    assert asyncio.run(scenario()) == 1
    assert len(debuts) == 1


def test_un_flux_en_retard_rend_du_silence_puis_reprend():
    echantillons = [1, 2]
    etat = {"complet": False}
    generateur = morceaux(echantillons, lambda: None, complet=lambda: etat["complet"])
    next(generateur)
    assert generateur.send(2) == [1, 2]
    assert generateur.send(2) == [0, 0]
    echantillons.extend([3, 4])
    assert generateur.send(2) == [3, 4]
    etat["complet"] = True
    with pytest.raises(StopIteration):
        generateur.send(2)


def test_annuler_pendant_l_attente_du_flux_libere_le_decodage():
    async def scenario():
        tache = asyncio.create_task(SORTIE_MUETTE.jouer(FluxMp3()))
        await asyncio.sleep(0.1)
        debut = time.monotonic()
        tache.cancel()
        with pytest.raises(asyncio.CancelledError):
            await tache
        return time.monotonic() - debut

    assert asyncio.run(scenario()) < 0.2
    fin = time.monotonic() + 2
    while any(fil.name == "decodage" for fil in threading.enumerate()):
        assert time.monotonic() < fin, "le fil de décodage attend toujours"
        time.sleep(0.01)


def test_un_flux_illisible_est_une_erreur():
    with pytest.raises(ValueError):
        asyncio.run(SORTIE_MUETTE.jouer(complet(b"ceci n'est pas un mp3")))


@pytest.mark.parametrize("pas", [100, 720, 5000, len(BONJOUR)])
def test_le_decodage_au_fil_du_flux_est_fidele(pas):
    """Mêmes échantillons que le décodage d'un bloc, sans perte à la fin, quel que soit le
    découpage. Seules les deux trames de silence d'en-tête (48 ms) sont retirées."""
    reference = miniaudio.decode(BONJOUR, nchannels=CANAUX, sample_rate=FREQUENCE).samples
    flux = FluxMp3()

    def remplir():
        for debut in range(0, len(BONJOUR), pas):
            flux.ajouter(BONJOUR[debut : debut + pas])
            time.sleep(0.001)
        flux.terminer()

    threading.Thread(target=remplir).start()
    obtenus = [echantillon for bloc in decoder_flux(flux) for echantillon in bloc]
    assert len(obtenus) == len(reference) - 1152
    # Les toutes premières trames dépendent du point d'entrée du décodeur.
    assert obtenus[3000:] == list(reference[3000 + 1152 :])


def test_le_decodage_n_attend_pas_la_suite_du_flux():
    """Le décodeur ne garde pas en réserve ce qui est déjà arrivé."""
    flux = FluxMp3()
    flux.ajouter(BONJOUR[:4320])  # 30 trames, 0,72 s
    echantillons = []

    def decoder_blocs():
        for bloc in decoder_flux(flux):
            echantillons.extend(bloc)

    fil = threading.Thread(target=decoder_blocs)
    fil.start()
    time.sleep(0.3)
    avant = len(echantillons)
    flux.terminer()
    fil.join(2)
    assert avant / FREQUENCE > 0.5


# Changement de sortie audio pendant la lecture (étape 12)


@pytest.fixture
def peripheriques(monkeypatch):
    """Périphériques démarrés pendant le test, dans l'ordre."""
    demarres = []
    demarrer = miniaudio.PlaybackDevice.start

    def noter(self, generateur):
        demarres.append(self)
        demarrer(self, generateur)

    monkeypatch.setattr(miniaudio.PlaybackDevice, "start", noter)
    return demarres


def jouer_et_perturber(perturber, delai=DUREE_BONJOUR + 4):
    """Durée de la lecture de BONJOUR, `perturber` étant appelé au bout de 0,5 s."""

    async def scenario():
        debut = time.monotonic()
        tache = asyncio.create_task(
            SortieMiniaudio(backends=[miniaudio.Backend.NULL]).jouer(complet(BONJOUR))
        )
        await asyncio.sleep(0.5)
        await asyncio.to_thread(perturber)
        await asyncio.wait_for(tache, delai)
        return time.monotonic() - debut

    return asyncio.run(scenario())


def test_la_lecture_continue_quand_la_sortie_change(peripheriques):
    """Windows change de sortie par défaut : miniaudio arrête le périphérique, l'oriente
    vers la nouvelle sortie et le redémarre lui-même."""

    def changer():
        miniaudio.lib.ma_device_stop(peripheriques[0]._device)
        miniaudio.lib.ma_device_start(peripheriques[0]._device)

    duree = jouer_et_perturber(changer)
    assert DUREE_BONJOUR - 0.5 < duree < DUREE_BONJOUR + 1.5
    assert len(peripheriques) == 1


def test_une_sortie_muette_est_rouverte(peripheriques):
    """Sortie débranchée sans que miniaudio ne la redémarre : la lecture reprend où elle en
    était sur un nouveau périphérique."""
    duree = jouer_et_perturber(lambda: miniaudio.lib.ma_device_stop(peripheriques[0]._device))
    assert len(peripheriques) == 2
    assert duree > DUREE_BONJOUR  # la suite est jouée, pas sautée


def test_sans_aucune_sortie_la_lecture_echoue(peripheriques, monkeypatch):
    monkeypatch.setattr("say4win.lecture.ATTENTE_SORTIE", 1.0)

    def tout_debrancher():
        def refuser(*_args, **_options):
            raise miniaudio.MiniaudioError("aucun périphérique")

        monkeypatch.setattr("say4win.lecture.Peripherique", refuser)
        miniaudio.lib.ma_device_stop(peripheriques[0]._device)

    with pytest.raises(miniaudio.MiniaudioError):
        jouer_et_perturber(tout_debrancher)


def test_une_longue_pause_ne_rouvre_pas_la_sortie(peripheriques):
    sortie = SortieMiniaudio(backends=[miniaudio.Backend.NULL])

    async def scenario():
        tache = asyncio.create_task(sortie.jouer(complet(BONJOUR)))
        await asyncio.sleep(0.2)
        sortie.pause()
        await asyncio.sleep(2)
        sortie.reprendre()
        await tache

    asyncio.run(scenario())
    assert len(peripheriques) == 1
