"""Décodage MP3 en mémoire et lecture sur le périphérique audio avec miniaudio."""

import array
import asyncio
import threading
from collections.abc import Callable, Generator, Sequence

import miniaudio

# Format de sortie d'edge-tts : 24 kHz mono.
FREQUENCE = 24000
CANAUX = 1


def decoder(mp3: bytes) -> array.array:
    """Renvoie les échantillons 16 bits mono à 24 kHz du MP3."""
    try:
        son = miniaudio.decode(
            mp3,
            output_format=miniaudio.SampleFormat.SIGNED16,
            nchannels=CANAUX,
            sample_rate=FREQUENCE,
        )
    except miniaudio.DecodeError as erreur:
        raise ValueError("MP3 illisible") from erreur
    return son.samples


def _silence(modele: Sequence[int], nombre: int) -> Sequence[int]:
    if isinstance(modele, array.array):
        return array.array(modele.typecode, [0]) * nombre
    return [0] * nombre


def morceaux(
    echantillons: Sequence[int],
    fini: Callable[[], None],
    en_pause: Callable[[], bool] = lambda: False,
) -> Generator[Sequence[int], int, None]:
    """Générateur attendu par miniaudio : reçoit un nombre de trames, rend les échantillons.

    Pendant une pause, il rend du silence sans avancer. `fini` est appelé quand le dernier
    morceau a été pris par le périphérique.
    """
    position = 0
    trames = yield b""
    while position < len(echantillons):
        if en_pause():
            trames = yield _silence(echantillons, trames * CANAUX)
            continue
        fin = position + trames * CANAUX
        trames = yield echantillons[position:fin]
        position = fin
    fini()


class SortieMiniaudio:
    """Joue un MP3 sur le périphérique par défaut ; annuler `jouer` coupe le son.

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

    async def jouer(self, mp3: bytes) -> None:
        echantillons = decoder(mp3) if mp3 else None
        if not echantillons:
            return
        boucle = asyncio.get_running_loop()
        termine = asyncio.Event()

        def fini() -> None:
            # Appelé depuis le fil audio de miniaudio.
            boucle.call_soon_threadsafe(termine.set)

        peripherique = miniaudio.PlaybackDevice(
            output_format=miniaudio.SampleFormat.SIGNED16,
            nchannels=CANAUX,
            sample_rate=FREQUENCE,
            backends=self.backends,
            app_name="say4win",
        )
        coupe = threading.Event()
        try:
            generateur = morceaux(
                echantillons, fini, lambda: coupe.is_set() or self._pause.is_set()
            )
            next(generateur)
            peripherique.start(generateur)
            self.sur_son()
            await termine.wait()
            # Le dernier morceau est encore dans le tampon du périphérique.
            await asyncio.sleep(peripherique.buffersize_msec / 1000)
        except asyncio.CancelledError:
            # Arrêt : silence dès le prochain tampon, et fermeture du périphérique dans un
            # fil à part (elle attend le fil audio, jusqu'à 200 ms), pour rendre la main
            # tout de suite.
            coupe.set()
            threading.Thread(target=peripherique.close, name="fermeture-audio").start()
            raise
        except BaseException:
            peripherique.close()
            raise
        else:
            peripherique.close()
