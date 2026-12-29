"""Synthèse vocale avec edge-tts et lecture annulable d'une suite de segments."""

import asyncio
import logging
import threading
import time
from collections.abc import Awaitable, Callable, Iterable
from typing import Any, Protocol

import edge_tts

journal = logging.getLogger(__name__)

# Attentes avant chaque nouvelle tentative (section 4.4 de la conception).
ATTENTES = (0.5, 1.0)
# Nombre maximal de segments synthétisés d'avance pendant la lecture.
AVANCE = 2


class ErreurSynthese(Exception):
    """La synthèse d'un segment a échoué après toutes les tentatives.

    Le message sert au journal ; l'interface affiche un texte traduit avec `voix`.
    """

    def __init__(self, message: str, voix: str | None = None):
        super().__init__(message)
        self.voix = voix


class FluxMp3:
    """MP3 d'un segment, rempli par la synthèse pendant que la sortie audio le lit.

    `ajouter` et `terminer` viennent de la boucle asyncio, `lire` du fil de décodage.
    """

    def __init__(self):
        self.octets = bytearray()
        self._termine = False
        self._condition = threading.Condition()

    def ajouter(self, octets: bytes) -> None:
        with self._condition:
            self.octets.extend(octets)
            self._condition.notify_all()

    def terminer(self) -> None:
        """Plus rien n'arrivera : fin de la synthèse, ou lecture abandonnée."""
        with self._condition:
            self._termine = True
            self._condition.notify_all()

    def lire(self, position: int, nombre: int) -> bytes:
        """`nombre` octets à partir de `position`, en attendant qu'ils soient tous arrivés ;
        moins, ou aucun, seulement à la fin du flux."""
        with self._condition:
            fin = position + nombre
            self._condition.wait_for(lambda: self._termine or len(self.octets) >= fin)
            return bytes(self.octets[position:fin])


class Sortie(Protocol):
    async def jouer(self, flux: FluxMp3) -> None: ...


Communicateur = Callable[..., Any]
Synthetiseur = Callable[[str, str, str, Callable[[bytes], None]], Awaitable[Any]]


async def _une_synthese(
    texte: str,
    voix: str,
    debit: str,
    communicate: Communicateur,
    recevoir: Callable[[bytes], None],
    deja_recus: int,
) -> None:
    # Les nouvelles tentatives sont gérées ici, pas par edge-tts (max_retries=0).
    position = 0
    async for morceau in communicate(texte, voix, rate=debit, max_retries=0).stream():
        if morceau["type"] != "audio":
            continue
        octets = morceau["data"]
        # Nouvelle tentative après une coupure en cours de flux : le début est déjà lu.
        nouveaux = octets[max(0, deja_recus - position) :]
        position += len(octets)
        if nouveaux:
            recevoir(nouveaux)
    if not position:
        raise ErreurSynthese("aucun son reçu")


async def synthetiser(
    texte: str,
    voix: str,
    debit: str = "+0%",
    recevoir: Callable[[bytes], None] = lambda _octets: None,
    *,
    communicate: Communicateur = edge_tts.Communicate,
    attentes: Iterable[float] = ATTENTES,
    dormir: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> bytes:
    """Renvoie le MP3 du texte lu par la voix, avec une nouvelle tentative par attente.

    `recevoir` est appelé avec chaque morceau du MP3 dès son arrivée ; une nouvelle
    tentative ne lui redonne pas les octets déjà transmis.
    """
    attentes = list(attentes)
    recus = bytearray()
    debut = time.monotonic()
    premier: float | None = None

    def noter(octets: bytes) -> None:
        nonlocal premier
        if premier is None:
            premier = time.monotonic()
        recus.extend(octets)
        recevoir(octets)

    for tentative in range(len(attentes) + 1):
        try:
            await _une_synthese(texte, voix, debit, communicate, noter, len(recus))
            journal.info(
                "Synthèse de %d caractères : premiers octets %d ms, complète %d ms",
                len(texte),
                ((premier or debut) - debut) * 1000,
                (time.monotonic() - debut) * 1000,
            )
            return bytes(recus)
        except asyncio.CancelledError:
            raise
        except Exception as erreur:
            derniere = erreur
            journal.warning(
                "Échec de synthèse (tentative %d, voix %s, %d caractères) : %r",
                tentative + 1,
                voix,
                len(texte),
                erreur,
            )
            if tentative < len(attentes):
                await dormir(attentes[tentative])
    raise ErreurSynthese(
        f"synthèse impossible avec la voix {voix} : {derniere}", voix
    ) from derniere


async def lire(
    segments: Iterable[tuple[str, str]],
    sortie: Sortie,
    *,
    debit: str = "+0%",
    synthetiseur: Synthetiseur | None = None,
    avance: int = AVANCE,
) -> None:
    """Lit les segments (texte, voix) dans l'ordre.

    Chaque segment est joué dès l'arrivée de ses premiers octets. La synthèse prend au
    plus `avance` segments d'avance sur la lecture. Annuler la
    tâche qui exécute `lire` arrête la synthèse en cours et coupe le son.
    """
    if avance < 1:
        raise ValueError("avance doit valoir au moins 1")
    synthese = synthetiseur or synthetiser
    file: asyncio.Queue[FluxMp3 | None] = asyncio.Queue()
    # Un jeton par segment synthétisé (ou en cours de synthèse) dont la lecture n'a pas
    # commencé : il est rendu quand la lecture du segment démarre.
    jetons = asyncio.Semaphore(avance)

    async def produire() -> None:
        for texte, voix in segments:
            await jetons.acquire()
            flux = FluxMp3()
            await file.put(flux)
            await synthese(texte, voix, debit, flux.ajouter)
            flux.terminer()
        await file.put(None)

    async def consommer() -> None:
        while (flux := await file.get()) is not None:
            jetons.release()
            await sortie.jouer(flux)

    try:
        async with asyncio.TaskGroup() as groupe:
            groupe.create_task(produire())
            groupe.create_task(consommer())
    except ExceptionGroup as groupe_erreurs:
        # Une seule tâche peut échouer en premier ; l'autre est alors annulée.
        raise groupe_erreurs.exceptions[0] from None
