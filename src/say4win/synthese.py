"""Synthèse vocale avec edge-tts et lecture annulable d'une suite de segments."""

import asyncio
import logging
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


class Sortie(Protocol):
    async def jouer(self, mp3: bytes) -> None: ...


Communicateur = Callable[..., Any]
Synthetiseur = Callable[[str, str, str], Awaitable[bytes]]


async def _une_synthese(texte: str, voix: str, debit: str, communicate: Communicateur) -> bytes:
    # Les nouvelles tentatives sont gérées ici, pas par edge-tts (max_retries=0).
    flux = communicate(texte, voix, rate=debit, max_retries=0).stream()
    morceaux = [morceau["data"] async for morceau in flux if morceau["type"] == "audio"]
    audio = b"".join(morceaux)
    if not audio:
        raise ErreurSynthese("aucun son reçu")
    return audio


async def synthetiser(
    texte: str,
    voix: str,
    debit: str = "+0%",
    *,
    communicate: Communicateur = edge_tts.Communicate,
    attentes: Iterable[float] = ATTENTES,
    dormir: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> bytes:
    """Renvoie le MP3 du texte lu par la voix, avec une nouvelle tentative par attente."""
    attentes = list(attentes)
    for tentative in range(len(attentes) + 1):
        try:
            return await _une_synthese(texte, voix, debit, communicate)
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

    La synthèse prend au plus `avance` segments d'avance sur la lecture. Annuler la
    tâche qui exécute `lire` arrête la synthèse en cours et coupe le son.
    """
    if avance < 1:
        raise ValueError("avance doit valoir au moins 1")
    synthese = synthetiseur or (lambda texte, voix, debit: synthetiser(texte, voix, debit))
    file: asyncio.Queue[bytes | None] = asyncio.Queue()
    # Un jeton par segment synthétisé (ou en cours de synthèse) dont la lecture n'a pas
    # commencé : il est rendu quand la lecture du segment démarre.
    jetons = asyncio.Semaphore(avance)

    async def produire() -> None:
        for texte, voix in segments:
            await jetons.acquire()
            await file.put(await synthese(texte, voix, debit))
        await file.put(None)

    async def consommer() -> None:
        while (mp3 := await file.get()) is not None:
            jetons.release()
            await sortie.jouer(mp3)

    try:
        async with asyncio.TaskGroup() as groupe:
            groupe.create_task(produire())
            groupe.create_task(consommer())
    except ExceptionGroup as groupe_erreurs:
        # Une seule tâche peut échouer en premier ; l'autre est alors annulée.
        raise groupe_erreurs.exceptions[0] from None
