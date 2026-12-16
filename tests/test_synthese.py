import asyncio

import pytest

from say4win.synthese import ErreurSynthese, lire, synthetiser


class FauxCommunicate:
    """Doublure d'edge_tts.Communicate : joue un scénario d'échecs puis de réussites."""

    def __init__(self, scenario):
        self.scenario = list(scenario)
        self.appels = []

    def __call__(self, texte, voix, **options):
        self.appels.append((texte, voix, options))
        issue = self.scenario.pop(0)
        return _Flux(issue)


class _Flux:
    def __init__(self, issue):
        self.issue = issue

    async def stream(self):
        if isinstance(self.issue, BaseException):
            raise self.issue
        yield {"type": "WordBoundary", "offset": 0}
        for morceau in self.issue:
            yield {"type": "audio", "data": morceau}


async def ne_pas_dormir(_duree):
    pass


def test_synthese_assemble_les_morceaux_audio():
    faux = FauxCommunicate([[b"ID3", b"abc"]])
    mp3 = asyncio.run(synthetiser("Bonjour.", "fr-FR-DeniseNeural", "+10%", communicate=faux))
    assert mp3 == b"ID3abc"
    texte, voix, options = faux.appels[0]
    assert (texte, voix) == ("Bonjour.", "fr-FR-DeniseNeural")
    assert options["rate"] == "+10%"
    # Les nouvelles tentatives sont les nôtres, pas celles d'edge-tts.
    assert options["max_retries"] == 0


def test_synthese_reessaie_apres_un_echec_reseau():
    attentes = []

    async def noter(duree):
        attentes.append(duree)

    faux = FauxCommunicate([ConnectionError("coupure"), [b"ok"]])
    assert asyncio.run(synthetiser("x", "v", communicate=faux, dormir=noter)) == b"ok"
    assert attentes == [0.5]


def test_synthese_echoue_apres_deux_nouvelles_tentatives():
    attentes = []

    async def noter(duree):
        attentes.append(duree)

    faux = FauxCommunicate([ConnectionError("1"), TimeoutError("2"), ConnectionError("3")])
    with pytest.raises(ErreurSynthese, match="voix v") as echec:
        asyncio.run(synthetiser("x", "v", communicate=faux, dormir=noter))
    assert echec.value.voix == "v"
    assert len(faux.appels) == 3
    assert attentes == [0.5, 1.0]


def test_synthese_sans_son_est_un_echec():
    faux = FauxCommunicate([[], [], []])
    with pytest.raises(ErreurSynthese):
        asyncio.run(synthetiser("x", "v", communicate=faux, dormir=ne_pas_dormir))


def test_le_texte_lu_n_apparait_pas_dans_le_journal(caplog):
    secret = "Texte confidentiel de l'utilisateur"
    faux = FauxCommunicate([ConnectionError("coupure"), [b"ok"]])
    asyncio.run(synthetiser(secret, "v", communicate=faux, dormir=ne_pas_dormir))
    assert caplog.records, "l'échec doit être journalisé"
    assert secret not in caplog.text


class FausseSortie:
    def __init__(self, bloquer=False):
        self.jouees = []
        self.bloquer = bloquer
        self.commence = asyncio.Event()
        self.interrompue = False

    async def jouer(self, mp3):
        self.jouees.append(mp3)
        self.commence.set()
        if self.bloquer:
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                self.interrompue = True
                raise


async def synthese_immediate(texte, voix, debit):
    return f"{voix}:{texte}".encode()


def test_lire_joue_les_segments_dans_l_ordre():
    sortie = FausseSortie()
    segments = [("Bonjour.", "fr"), ("Hello.", "en"), ("مرحبا.", "ar")]
    asyncio.run(lire(segments, sortie, synthetiseur=synthese_immediate))
    assert sortie.jouees == [s.encode() for s in ["fr:Bonjour.", "en:Hello.", "ar:مرحبا."]]


def test_lire_ne_synthetise_que_deux_segments_d_avance():
    async def scenario():
        sortie = FausseSortie(bloquer=True)
        demandes = []

        async def noter(texte, voix, debit):
            demandes.append(texte)
            return texte.encode()

        segments = [(str(i), "v") for i in range(6)]
        tache = asyncio.create_task(lire(segments, sortie, synthetiseur=noter))
        await sortie.commence.wait()
        for _ in range(10):
            await asyncio.sleep(0)
        tache.cancel()
        with pytest.raises(asyncio.CancelledError):
            await tache
        return demandes

    # Pendant la lecture du segment 0 : segments 1 et 2 d'avance, pas davantage.
    assert asyncio.run(scenario()) == ["0", "1", "2"]


def test_annuler_pendant_la_synthese_ne_joue_rien():
    async def scenario():
        sortie = FausseSortie()
        commencee = asyncio.Event()

        async def lente(texte, voix, debit):
            commencee.set()
            await asyncio.Event().wait()

        tache = asyncio.create_task(lire([("x", "v")], sortie, synthetiseur=lente))
        await commencee.wait()
        tache.cancel()
        with pytest.raises(asyncio.CancelledError):
            await tache
        return sortie

    assert asyncio.run(scenario()).jouees == []


def test_annuler_pendant_la_lecture_coupe_le_son():
    async def scenario():
        sortie = FausseSortie(bloquer=True)
        segments = [("a", "v"), ("b", "v")]
        tache = asyncio.create_task(lire(segments, sortie, synthetiseur=synthese_immediate))
        await sortie.commence.wait()
        tache.cancel()
        with pytest.raises(asyncio.CancelledError):
            await tache
        return sortie

    sortie = asyncio.run(scenario())
    assert sortie.interrompue
    assert sortie.jouees == [b"v:a"]


def test_un_echec_de_synthese_remonte_tel_quel():
    async def en_echec(texte, voix, debit):
        raise ErreurSynthese("pas de réseau")

    with pytest.raises(ErreurSynthese, match="pas de réseau"):
        asyncio.run(lire([("x", "v")], FausseSortie(), synthetiseur=en_echec))


def test_avance_nulle_refusee():
    with pytest.raises(ValueError):
        asyncio.run(lire([], FausseSortie(), synthetiseur=synthese_immediate, avance=0))
