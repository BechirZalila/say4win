import pytest

from say4win import selection
from say4win.selection import est_terminal


@pytest.mark.parametrize(
    ("classe", "terminal"),
    [
        ("ConsoleWindowClass", True),
        ("CASCADIA_HOSTING_WINDOW_CLASS", True),
        ("mintty", True),
        ("Chrome_WidgetWin_1", False),
        ("Notepad", False),
        ("OpusApp", False),
        ("", False),
    ],
)
def test_reconnaitre_les_terminaux(classe, terminal):
    assert est_terminal(classe) is terminal


# --- Tests sur le vrai presse-papiers de Windows -----------------------------------------
# La fixture remet le presse-papiers de l'utilisateur dans son état d'avant le test.


@pytest.fixture
def presse_papiers():
    import win32clipboard

    avant = selection.sauvegarder()
    yield win32clipboard
    selection.restaurer(avant)


def ecrire(win32clipboard, texte=None, formats=()):
    with selection.ouvert():
        win32clipboard.EmptyClipboard()
        if texte is not None:
            win32clipboard.SetClipboardText(texte, win32clipboard.CF_UNICODETEXT)
        for format_, octets in formats:
            win32clipboard.SetClipboardData(format_, octets)


def copie_simulee(win32clipboard, texte):
    def copier(terminal):
        copier.terminal = terminal
        ecrire(win32clipboard, texte)

    return copier


def sans_relachement():
    pass


@pytest.mark.windows
def test_sauvegarder_puis_restaurer_garde_texte_et_format_prive(presse_papiers):
    prive = presse_papiers.RegisterClipboardFormat("say4win-test-prive")
    ecrire(presse_papiers, "Texte d'origine é ü ع", [(prive, b"\x01\x02\x03")])
    sauvegarde = selection.sauvegarder()
    ecrire(presse_papiers, "autre chose")
    selection.restaurer(sauvegarde)
    assert selection.lire_texte() == "Texte d'origine é ü ع"
    with selection.ouvert():
        assert presse_papiers.GetClipboardData(prive)[:3] == b"\x01\x02\x03"


@pytest.mark.windows
def test_capturer_lit_la_copie_et_restaure_le_presse_papiers(presse_papiers):
    ecrire(presse_papiers, "contenu de l'utilisateur")
    copier = copie_simulee(presse_papiers, "Le texte sélectionné.")
    texte = selection.capturer(copier=copier, relacher=sans_relachement, classe=lambda: "Notepad")
    assert texte == "Le texte sélectionné."
    assert copier.terminal is False
    assert selection.lire_texte() == "contenu de l'utilisateur"


@pytest.mark.windows
def test_capturer_utilise_ctrl_maj_c_dans_un_terminal(presse_papiers):
    copier = copie_simulee(presse_papiers, "ls -l")
    selection.capturer(
        copier=copier, relacher=sans_relachement, classe=lambda: "CASCADIA_HOSTING_WINDOW_CLASS"
    )
    assert copier.terminal is True


@pytest.mark.windows
def test_sans_selection_rien_n_est_lu_et_rien_ne_change(presse_papiers):
    ecrire(presse_papiers, "contenu de l'utilisateur")
    texte = selection.capturer(
        copier=lambda terminal: None, relacher=sans_relachement, classe=lambda: "", delai=0.1
    )
    assert texte is None
    assert selection.lire_texte() == "contenu de l'utilisateur"


@pytest.mark.windows
def test_presse_papiers_vide_reste_vide(presse_papiers):
    ecrire(presse_papiers)
    copier = copie_simulee(presse_papiers, "sélection")
    assert selection.capturer(copier=copier, relacher=sans_relachement, classe=lambda: "") == (
        "sélection"
    )
    assert selection.lire_texte() is None


@pytest.mark.windows
def test_copie_sans_texte_renvoie_none(presse_papiers):
    ecrire(presse_papiers, "avant")
    prive = presse_papiers.RegisterClipboardFormat("say4win-test-image")

    def copier(terminal):
        ecrire(presse_papiers, None, [(prive, b"image")])

    assert selection.capturer(copier=copier, relacher=sans_relachement, classe=lambda: "") is None
    assert selection.lire_texte() == "avant"


@pytest.mark.windows
def test_la_selection_n_apparait_pas_dans_le_journal(presse_papiers, caplog):
    caplog.set_level("DEBUG")
    secret = "mot de passe très secret"
    copier = copie_simulee(presse_papiers, secret)
    selection.capturer(copier=copier, relacher=sans_relachement, classe=lambda: "")
    assert "caractères" in caplog.text
    assert secret not in caplog.text


@pytest.mark.windows
def test_texte_ecrit_longtemps_apres_le_debut_de_la_copie(presse_papiers):
    # Acrobat Reader signale la copie, puis n'écrit le texte que jusqu'à 1,3 s plus tard
    # (mesure du 2026-12-17, journal de bord #30).
    import threading
    import time

    ecrire(presse_papiers, "contenu de l'utilisateur")
    prive = presse_papiers.RegisterClipboardFormat("say4win-test-acrobat")

    def copier(terminal):
        ecrire(presse_papiers, None, [(prive, b"debut")])

        def plus_tard():
            time.sleep(0.6)
            ecrire(presse_papiers, "Texte du PDF.", [(prive, b"fin")])

        threading.Thread(target=plus_tard, daemon=True).start()

    texte = selection.capturer(
        copier=copier, relacher=sans_relachement, classe=lambda: "AcrobatSDIWindow"
    )
    assert texte == "Texte du PDF."
    time.sleep(0.1)
    assert selection.lire_texte() == "contenu de l'utilisateur"


@pytest.mark.windows
def test_classe_de_la_fenetre_journalisee(presse_papiers, caplog):
    caplog.set_level("INFO")
    copier = copie_simulee(presse_papiers, "abc")
    selection.capturer(copier=copier, relacher=sans_relachement, classe=lambda: "AcrobatSDIWindow")
    assert "AcrobatSDIWindow" in caplog.text
    caplog.clear()
    selection.capturer(
        copier=lambda terminal: None,
        relacher=sans_relachement,
        classe=lambda: "AcrobatSDIWindow",
        delai=0.1,
    )
    assert "AcrobatSDIWindow" in caplog.text
