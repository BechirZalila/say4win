"""Lancement au démarrage de Windows : valeur `say4win` de la clé Run de HKCU.

Le menu lit l'état réel du registre (CONCEPTION.md, 4.7), pas seulement le paramètre
`demarrage_auto`. Aucun droit administrateur n'est nécessaire.
"""

import sys
import winreg
from pathlib import Path

CLE_RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
NOM = "say4win"


def commande() -> str:
    """Commande enregistrée : l'exécutable empaqueté, ou `pythonw -m say4win` (sans console)."""
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    interprete = pythonw if pythonw.exists() else Path(sys.executable)
    return f'"{interprete}" -m say4win'


def lire(cle: str = CLE_RUN, nom: str = NOM) -> str | None:
    """Commande enregistrée, ou None si say4win ne démarre pas avec Windows."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, cle) as poignee:
            valeur, _type = winreg.QueryValueEx(poignee, nom)
    except FileNotFoundError:
        return None
    return valeur if isinstance(valeur, str) and valeur.strip() else None


def est_active(cle: str = CLE_RUN, nom: str = NOM) -> bool:
    return lire(cle, nom) is not None


def activer(texte: str | None = None, cle: str = CLE_RUN, nom: str = NOM) -> None:
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, cle, 0, winreg.KEY_SET_VALUE) as poignee:
        winreg.SetValueEx(poignee, nom, 0, winreg.REG_SZ, texte or commande())


def desactiver(cle: str = CLE_RUN, nom: str = NOM) -> None:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, cle, 0, winreg.KEY_SET_VALUE) as poignee:
            winreg.DeleteValue(poignee, nom)
    except FileNotFoundError:
        pass


def definir(actif: bool, cle: str = CLE_RUN, nom: str = NOM) -> bool:
    """Active ou désactive, puis renvoie l'état réel relu dans le registre."""
    if actif:
        activer(cle=cle, nom=nom)
    else:
        desactiver(cle, nom)
    return est_active(cle, nom)
