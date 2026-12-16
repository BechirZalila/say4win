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
    monkeypatch.setattr("say4win.__main__.executer", lambda *args: appels.append(args) or 0)
    assert main([]) == 0
    assert appels == [(None, None, None)]


def test_options_transmises_a_l_application(monkeypatch, tmp_path):
    appels = []
    monkeypatch.setattr("say4win.__main__.executer", lambda *args: appels.append(args) or 2)
    fichier = tmp_path / "p.json"
    options = ["--raccourci", "ctrl+alt+s", "--voix", "en-US-AriaNeural"]
    assert main([*options, "--parametres", str(fichier)]) == 2
    assert appels == [(fichier, "ctrl+alt+s", "en-US-AriaNeural")]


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


def test_dire_change_de_voix_selon_la_langue(monkeypatch):
    fausse = FausseLecture()
    monkeypatch.setattr("say4win.__main__.lire", fausse)
    main(["--dire", "Bonjour à tous, ravi de vous voir. Hello everyone, nice to see you tonight."])
    assert fausse.appels == [
        (
            [
                ("Bonjour à tous, ravi de vous voir.", "fr-FR-DeniseNeural"),
                ("Hello everyone, nice to see you tonight.", "en-US-AriaNeural"),
            ],
            "+0%",
        )
    ]


def test_voix_imposee_pour_tout_le_texte(monkeypatch):
    fausse = FausseLecture()
    monkeypatch.setattr("say4win.__main__.lire", fausse)
    main(["--dire", "Bonjour à tous. Hello everyone, nice to see you.", "--voix", "x-Voix"])
    assert [voix for _, voix in fausse.appels[0][0]] == ["x-Voix", "x-Voix"]


def test_dire_signale_un_echec_de_synthese(monkeypatch, capsys):
    from say4win.synthese import ErreurSynthese

    erreur = ErreurSynthese("pas de réseau", "fr-FR-DeniseNeural")
    monkeypatch.setattr("say4win.__main__.lire", FausseLecture(erreur))
    assert main(["--dire", "Bonjour."]) == 1
    assert "fr-FR-DeniseNeural" in capsys.readouterr().err


def test_l_application_n_ajoute_pas_de_journal_console_en_double(monkeypatch):
    # Bogue de l'étape 5 : basicConfig ajoutait un second affichage console, sans niveau,
    # en plus de celui de journaux.configurer (lignes INFO dans la console, doublons).
    appels = []
    monkeypatch.setattr("logging.basicConfig", lambda **kw: appels.append(kw))
    monkeypatch.setattr("say4win.__main__.executer", lambda *args: 0)
    main([])
    assert appels == []


# Exécutable fenêtré (bug de l'étape 6) : PyInstaller y met sys.stdout et sys.stderr à None
# même quand la sortie est redirigée ; `--version` levait une exception, affichée dans une
# boîte de dialogue qui bloquait le processus.
SANS_SORTIES = (
    "import sys; sys.stdout = sys.stderr = None; "
    "from say4win.__main__ import main; sys.exit(main(sys.argv[1:]))"
)


def test_version_sans_sorties_standard_vers_un_tube():
    resultat = subprocess.run(
        [sys.executable, "-c", SANS_SORTIES, "--version"],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert resultat.returncode == 0, resultat.stderr
    assert resultat.stdout.strip() == f"say4win {__version__}"


def test_option_invalide_sans_sorties_standard():
    resultat = subprocess.run(
        [sys.executable, "-c", SANS_SORTIES, "--inconnue"],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert resultat.returncode == 2
    assert "--inconnue" in resultat.stderr


def test_diagnostic_en_processus(capsys):
    assert main(["--diagnostic"]) == 0
    lignes = capsys.readouterr().out.splitlines()
    assert len(lignes) == 6
    assert all(ligne.startswith("ok") for ligne in lignes), lignes


def test_diagnostic_signale_un_echec(monkeypatch):
    from say4win import diagnostic

    def panne():
        raise ImportError("module absent")

    monkeypatch.setitem(diagnostic.VERIFICATIONS, "audio", panne)
    lignes = []
    assert diagnostic.diagnostiquer(lignes.append) == 1
    assert any(ligne.startswith("ECHEC  audio") for ligne in lignes)
