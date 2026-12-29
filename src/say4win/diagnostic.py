"""Vérification des composants embarqués (`say4win --diagnostic`), sans réseau ni son.

Sert surtout à tester l'exécutable construit par PyInstaller : un module ou un fichier de
données oublié y fait échouer une vérification au lieu de planter l'application plus tard.
"""

from collections.abc import Callable


def _detection() -> str:
    from say4win.langues import Detecteur

    detecteur = Detecteur(["fr", "en", "ar"])
    phrases = {
        "fr": "Bonjour, ceci est une phrase écrite en français pour la vérification.",
        "en": "Hello, this is a sentence written in English for the check.",
        "ar": "مرحبا، هذه جملة مكتوبة باللغة العربية للتحقق.",
    }
    trouvees = {code: detecteur.langue(texte)[0] for code, texte in phrases.items()}
    if trouvees != {code: code for code in phrases}:
        raise RuntimeError(f"détection inattendue : {trouvees}")
    return "fr, en, ar"


def _traductions() -> str:
    from say4win.i18n import catalogue

    tailles = {langue: len(catalogue(langue)) for langue in ("fr", "en")}
    if not all(tailles.values()):
        raise RuntimeError(f"catalogue vide : {tailles}")
    return ", ".join(f"{langue} {taille}" for langue, taille in tailles.items())


def _audio() -> str:
    import miniaudio

    return f"miniaudio {miniaudio.__version__}"


def _synthese() -> str:
    import edge_tts

    return f"edge-tts {edge_tts.__version__}"


def _fenetres() -> str:
    import tkinter
    from tkinter import ttk

    racine = tkinter.Tk()
    try:
        ttk.Progressbar(racine)  # fenêtre de mise à jour
        return f"Tk {racine.tk.call('info', 'patchlevel')}"
    finally:
        racine.destroy()


def _icone() -> str:
    import io

    import pystray

    from say4win.tray import image

    # pystray enregistre l'image au format ICO pour la donner à Windows.
    tampon = io.BytesIO()
    image("pret", 32).save(tampon, format="ICO")
    return f"pystray {pystray.Icon.__module__}, ICO {len(tampon.getvalue())} octets"


VERIFICATIONS: dict[str, Callable[[], str]] = {
    "detection": _detection,
    "traductions": _traductions,
    "audio": _audio,
    "synthese": _synthese,
    "fenetres": _fenetres,
    "icone": _icone,
}


def diagnostiquer(ecrire: Callable[[str], None] = print) -> int:
    """Lance chaque vérification ; renvoie 0 si toutes passent, 1 sinon."""
    echecs = 0
    for nom, verification in VERIFICATIONS.items():
        try:
            ecrire(f"ok     {nom} : {verification()}")
        except Exception as erreur:
            echecs += 1
            ecrire(f"ECHEC  {nom} : {erreur!r}")
    return 1 if echecs else 0
