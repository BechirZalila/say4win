"""Décodage MP3 en mémoire et lecture sur le périphérique audio avec miniaudio."""

import array
import asyncio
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


def morceaux(
    echantillons: Sequence[int], fini: Callable[[], None]
) -> Generator[Sequence[int], int, None]:
    """Générateur attendu par miniaudio : reçoit un nombre de trames, rend les échantillons.

    `fini` est appelé quand le dernier morceau a été pris par le périphérique.
    """
    position = 0
    trames = yield b""
    while position < len(echantillons):
        fin = position + trames * CANAUX
        trames = yield echantillons[position:fin]
        position = fin
    fini()


class SortieMiniaudio:
    """Joue un MP3 sur le périphérique par défaut ; annuler `jouer` coupe le son."""

    def __init__(self, backends: list[miniaudio.Backend] | None = None):
        self.backends = backends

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
        try:
            generateur = morceaux(echantillons, fini)
            next(generateur)
            peripherique.start(generateur)
            await termine.wait()
            # Le dernier morceau est encore dans le tampon du périphérique.
            await asyncio.sleep(peripherique.buffersize_msec / 1000)
        finally:
            peripherique.close()
