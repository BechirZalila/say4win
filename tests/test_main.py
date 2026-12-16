import subprocess
import sys

import pytest

from say4win import __version__
from say4win.__main__ import main


def test_version_en_processus(capsys):
    with pytest.raises(SystemExit) as fin:
        main(["--version"])
    assert fin.value.code == 0
    assert capsys.readouterr().out.strip() == f"say4win {__version__}"


def test_version_par_python_m():
    resultat = subprocess.run(
        [sys.executable, "-m", "say4win", "--version"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert resultat.stdout.strip() == f"say4win {__version__}"


def test_sans_argument_lance_l_application(monkeypatch):
    appels = []
    monkeypatch.setattr(
        "say4win.__main__.executer", lambda raccourci, voix: appels.append((raccourci, voix)) or 0
    )
    assert main([]) == 0
    assert appels == [("alt+esc", "fr-FR-DeniseNeural")]


def test_raccourci_et_voix_transmis_a_l_application(monkeypatch):
    appels = []
    monkeypatch.setattr(
        "say4win.__main__.executer", lambda raccourci, voix: appels.append((raccourci, voix)) or 2
    )
    assert main(["--raccourci", "ctrl+alt+s", "--voix", "en-US-AriaNeural"]) == 2
    assert appels == [("ctrl+alt+s", "en-US-AriaNeural")]


class FausseLecture:
    def __init__(self, erreur=None):
        self.appels = []
        self.erreur = erreur

    async def __call__(self, segments, sortie, *, debit):
        self.appels.append((list(segments), debit))
        if self.erreur:
            raise self.erreur


def test_dire_lit_le_texte_avec_la_voix_et_le_debit(monkeypatch):
    fausse = FausseLecture()
    monkeypatch.setattr("say4win.__main__.lire", fausse)
    code = main(["--dire", "Hello.", "--voix", "en-US-AriaNeural", "--debit=-10%"])
    assert code == 0
    assert fausse.appels == [([("Hello.", "en-US-AriaNeural")], "-10%")]


def test_dire_utilise_denise_par_defaut(monkeypatch):
    fausse = FausseLecture()
    monkeypatch.setattr("say4win.__main__.lire", fausse)
    main(["--dire", "Bonjour."])
    assert fausse.appels == [([("Bonjour.", "fr-FR-DeniseNeural")], "+0%")]


def test_dire_signale_un_echec_de_synthese(monkeypatch, capsys):
    from say4win.synthese import ErreurSynthese

    monkeypatch.setattr("say4win.__main__.lire", FausseLecture(ErreurSynthese("pas de réseau")))
    assert main(["--dire", "Bonjour."]) == 1
    assert "pas de réseau" in capsys.readouterr().err
