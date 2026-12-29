"""Décodage MP3 en mémoire et lecture sur le périphérique audio avec miniaudio."""

import array
import asyncio
import contextlib
import logging
import threading
import time
from collections.abc import Callable, Generator, Iterator, Sequence

import miniaudio

from say4win.synthese import FluxMp3

journal = logging.getLogger(__name__)

# Format de sortie d'edge-tts : 24 kHz mono.
FREQUENCE = 24000
CANAUX = 1
TRAME_MP3 = 144
"""Octets d'une trame (24 ms) du MP3 d'edge-tts, à 48 kbit/s constants."""
AMORCE = 3 * TRAME_MP3
"""Octets attendus et donnés d'un coup pour que le décodeur reconnaisse le MP3."""
RESERVE = FREQUENCE * CANAUX * 3 // 10
"""Échantillons décodés (0,3 s) attendus avant d'ouvrir le périphérique, dont le tampon
fait 0,2 s : le son ne commence pas par un trou."""
SILENCE_MAX = 1.0
"""Un périphérique qui ne demande plus rien depuis ce temps est remplacé : il réclame sinon
des échantillons plusieurs fois par seconde, même en pause."""
ATTENTE_SORTIE = 10.0
"""Temps laissé à une sortie audio pour réapparaître avant d'abandonner la lecture."""


class _Source(miniaudio.StreamableSource):
    """Présente un `FluxMp3` au décodeur de miniaudio, qui attend les octets à venir."""

    def __init__(self, flux: FluxMp3):
        self.flux = flux
        self.position = 0

    def read(self, num_bytes: int) -> bytes:
        # Une trame à la fois : le décodeur relit avant chaque trame, même s'il a des octets
        # en réserve, et attendrait la suite du flux au lieu de décoder ce qu'il a déjà.
        # Et une trame entière : coupée, elle désynchronise le décodeur.
        if self.position < AMORCE:
            limite = AMORCE - self.position
        else:
            limite = TRAME_MP3 - self.position % TRAME_MP3
        octets = self.flux.lire(self.position, min(num_bytes, limite))
        self.position += len(octets)
        return octets


def decoder_flux(flux: FluxMp3) -> Iterator[array.array]:
    """Échantillons 16 bits mono à 24 kHz, au fur et à mesure de l'arrivée du MP3.

    Bloque en attendant la suite : à parcourir dans un fil dédié.
    """
    if not flux.lire(0, AMORCE):
        return
    source = _Source(flux)  # gardée vivante : miniaudio n'en tient qu'un pointeur
    try:
        blocs = miniaudio.stream_any(
            source,
            miniaudio.FileFormat.MP3,
            output_format=miniaudio.SampleFormat.SIGNED16,
            nchannels=CANAUX,
            sample_rate=FREQUENCE,
        )
    except miniaudio.DecodeError as erreur:
        raise ValueError("MP3 illisible") from erreur
    yield from blocs


def decoder(mp3: bytes) -> array.array:
    """Échantillons d'un MP3 complet."""
    flux = FluxMp3()
    flux.ajouter(mp3)
    flux.terminer()
    echantillons = array.array("h")
    for bloc in decoder_flux(flux):
        echantillons.extend(bloc)
    return echantillons


def _silence(modele: Sequence[int], nombre: int) -> Sequence[int]:
    if isinstance(modele, array.array):
        return array.array(modele.typecode, [0]) * nombre
    return [0] * nombre


def morceaux(
    echantillons: Sequence[int],
    fini: Callable[[], None],
    en_pause: Callable[[], bool] = lambda: False,
    complet: Callable[[], bool] = lambda: True,
) -> Generator[Sequence[int], int, None]:
    """Générateur attendu par miniaudio : reçoit un nombre de trames, rend les échantillons.

    Pendant une pause, il rend du silence sans avancer ; de même quand la suite du son
    n'est pas encore arrivée (`complet` faux, `echantillons` s'allonge). `fini` est appelé
    quand le dernier morceau a été pris par le périphérique.
    """
    position = 0
    trames = yield b""
    while True:
        # `complet` est lu avant la longueur : les derniers échantillons ne sont pas perdus.
        termine = complet()
        manque = position >= len(echantillons)
        if manque and termine:
            break
        if manque or en_pause():
            trames = yield _silence(echantillons, trames * CANAUX)
            continue
        fin = min(position + trames * CANAUX, len(echantillons))
        trames = yield echantillons[position:fin]
        position = fin
    fini()


class Peripherique(miniaudio.PlaybackDevice):
    """Périphérique par défaut, qui survit à un changement de sortie de Windows.

    Quand la sortie par défaut change, miniaudio arrête le périphérique, l'oriente vers la
    nouvelle et le redémarre. L'enveloppe Python oublie la source du son à l'arrêt : le
    périphérique repartait muet et la lecture ne finissait jamais.
    """

    def __init__(self, backends: list[miniaudio.Backend] | None):
        super().__init__(
            output_format=miniaudio.SampleFormat.SIGNED16,
            nchannels=CANAUX,
            sample_rate=FREQUENCE,
            backends=backends,
            app_name="say4win",
        )
        self.dernier_appel = time.monotonic()

    def _stop_callback(self, device) -> None:
        """Garde `callback_generator` ; `stop` et `close` l'effacent eux-mêmes."""

    def _data_callback(self, device, output, input, framecount: int) -> None:
        self.dernier_appel = time.monotonic()
        super()._data_callback(device, output, input, framecount)

    def fermer_a_part(self) -> None:
        """Ferme sans attendre le fil audio (jusqu'à 200 ms, ou plus s'il est bloqué)."""
        self.callback_generator = None
        threading.Thread(target=self.close, name="fermeture-audio").start()


class SortieMiniaudio:
    """Joue un flux MP3 sur le périphérique par défaut, dès que son début est arrivé ;
    annuler `jouer` coupe le son.

    `pause` et `reprendre` peuvent être appelées depuis n'importe quel fil ; la pause vaut
    aussi pour les segments suivants jusqu'à la reprise. `sur_son` est appelé au début de
    chaque segment joué.
    """

    def __init__(
        self,
        backends: list[miniaudio.Backend] | None = None,
        sur_son: Callable[[], None] = lambda: None,
    ):
        self.backends = backends
        self.sur_son = sur_son
        self._pause = threading.Event()

    @property
    def en_pause(self) -> bool:
        return self._pause.is_set()

    def pause(self) -> None:
        self._pause.set()

    def reprendre(self) -> None:
        self._pause.clear()

    async def jouer(self, flux: FluxMp3) -> None:
        boucle = asyncio.get_running_loop()
        echantillons = array.array("h")
        complet = threading.Event()
        pret = asyncio.Event()
        erreurs: list[ValueError] = []

        def signaler_pret() -> None:
            with contextlib.suppress(RuntimeError):  # boucle fermée : l'application quitte
                boucle.call_soon_threadsafe(pret.set)

        def decoder_tout() -> None:
            try:
                for bloc in decoder_flux(flux):
                    echantillons.extend(bloc)
                    if len(echantillons) >= RESERVE and not pret.is_set():
                        signaler_pret()
            except ValueError as erreur:
                erreurs.append(erreur)
            finally:
                complet.set()
                signaler_pret()

        threading.Thread(target=decoder_tout, name="decodage", daemon=True).start()
        try:
            await pret.wait()
            if erreurs:
                raise erreurs[0]
            if echantillons:
                await self._jouer_echantillons(echantillons, complet.is_set)
        finally:
            flux.terminer()  # lecture coupée : libère le fil de décodage

    async def _jouer_echantillons(
        self, echantillons: array.array, complet: Callable[[], bool]
    ) -> None:
        boucle = asyncio.get_running_loop()
        termine = asyncio.Event()

        def fini() -> None:
            # Appelé depuis le fil audio de miniaudio.
            boucle.call_soon_threadsafe(termine.set)

        coupe = threading.Event()
        generateur = morceaux(
            echantillons, fini, lambda: coupe.is_set() or self._pause.is_set(), complet
        )
        next(generateur)
        peripherique = None
        try:
            peripherique = self._ouvrir(generateur)
            self.sur_son()
            while not termine.is_set():
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(termine.wait(), SILENCE_MAX / 4)
                    break
                if time.monotonic() - peripherique.dernier_appel > SILENCE_MAX:
                    journal.warning("Sortie audio muette : réouverture")
                    muet, peripherique = peripherique, None
                    muet.fermer_a_part()
                    peripherique = await self._rouvrir(generateur)
            # Le dernier morceau est encore dans le tampon du périphérique.
            await asyncio.sleep(peripherique.buffersize_msec / 1000)
        except asyncio.CancelledError:
            # Arrêt : silence dès le prochain tampon, et fermeture du périphérique dans un
            # fil à part, pour rendre la main tout de suite.
            coupe.set()
            if peripherique is not None:
                peripherique.fermer_a_part()
            raise
        except BaseException:
            if peripherique is not None:
                peripherique.close()
            raise
        else:
            peripherique.close()

    def _ouvrir(self, generateur: Generator[Sequence[int], int, None]) -> Peripherique:
        peripherique = Peripherique(self.backends)
        try:
            peripherique.start(generateur)
        except BaseException:
            peripherique.close()
            raise
        return peripherique

    async def _rouvrir(self, generateur: Generator[Sequence[int], int, None]) -> Peripherique:
        """Nouveau périphérique par défaut, qui reprend là où l'ancien s'est arrêté."""
        fin = time.monotonic() + ATTENTE_SORTIE
        while True:
            try:
                return self._ouvrir(generateur)
            except miniaudio.MiniaudioError:
                if time.monotonic() > fin:
                    raise
            await asyncio.sleep(0.5)
