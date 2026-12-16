import sys
import uuid

import pytest

pytestmark = pytest.mark.windows

if sys.platform == "win32":
    import winreg

    from say4win import demarrage


@pytest.fixture
def cle():
    """Clé de test propre à chaque test, supprimée ensuite (jamais la vraie clé Run)."""
    parent = r"Software\say4win-tests"
    nom = rf"{parent}\Run-{uuid.uuid4().hex}"
    yield nom
    for chemin in (nom, parent):
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, chemin)
        except OSError:
            pass


def test_inactif_si_la_cle_n_existe_pas(cle):
    assert not demarrage.est_active(cle)
    assert demarrage.lire(cle) is None


def test_activer_ecrit_la_commande_puis_desactiver_la_retire(cle):
    demarrage.activer(cle=cle)
    assert demarrage.est_active(cle)
    assert demarrage.lire(cle) == demarrage.commande()
    demarrage.desactiver(cle)
    assert not demarrage.est_active(cle)


def test_desactiver_deux_fois_sans_erreur(cle):
    demarrage.desactiver(cle)
    demarrage.activer(cle=cle)
    demarrage.desactiver(cle)
    demarrage.desactiver(cle)
    assert not demarrage.est_active(cle)


def test_definir_renvoie_l_etat_relu(cle):
    assert demarrage.definir(True, cle) is True
    assert demarrage.definir(False, cle) is False


def test_valeur_vide_consideree_inactive(cle):
    demarrage.activer("  ", cle=cle)
    assert not demarrage.est_active(cle)


def test_commande_sans_console_en_developpement():
    texte = demarrage.commande()
    assert texte.endswith(" -m say4win")
    assert "pythonw.exe" in texte.lower()


def test_commande_de_l_executable_empaquete(monkeypatch):
    # Empaqueté, la clé Run pointe sur say4win.exe, dont la ressource de version donne le
    # nom affiché par Windows (« say4win » et non « Python »).
    import sys

    from say4win.demarrage import commande

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", r"C:\Users\x\AppData\Local\Programs\say4win\say4win.exe")
    assert commande() == r'"C:\Users\x\AppData\Local\Programs\say4win\say4win.exe"'
