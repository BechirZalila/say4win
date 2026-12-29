"""Fenêtre de progression de la mise à jour (CONCEPTION.md, 6.4) : téléchargement avec
pourcentage et bouton Annuler, puis lancement de l'installation.

Fenêtre ordinaire ouverte après un clic de l'utilisateur, au contraire du panneau de
lecture : elle peut prendre le focus. Elle vit dans son propre fil ; les autres fils
changent l'état à afficher, relu par la fenêtre à chaque `PERIODE_MS`.
"""

import base64
import io
import logging
import threading
from collections.abc import Callable

from say4win.i18n import t

journal = logging.getLogger(__name__)

PERIODE_MS = 50
LARGEUR = 360
MO = 1 << 20


def pourcentage(recus: int, total: int | None) -> int | None:
    return min(100, recus * 100 // total) if total else None


def texte_progression(recus: int, total: int | None) -> str:
    if not total:
        return t("fenetre_maj.telechargement_sans_total", recus=recus // MO)
    return t(
        "fenetre_maj.telechargement",
        pourcent=pourcentage(recus, total),
        recus=recus // MO,
        total=round(total / MO),
    )


class FenetreMiseAJour:
    """`avancer`, `installer`, `echouer` et `fermer` s'appellent depuis n'importe quel fil.
    `sur_annulation` est appelé dans le fil de la fenêtre."""

    def __init__(self, version: str, sur_annulation: Callable[[], None]):
        self.version = version
        self.sur_annulation = sur_annulation
        self.affiche: dict = {}
        """Ce que montre la fenêtre : `texte`, `valeur` (None : barre animée), `bouton`."""
        self._phase = "telechargement"
        self._texte = t("fenetre_maj.connexion")
        self._valeur: int | None = None
        self._fermeture = threading.Event()
        self._clic = threading.Event()
        self._pret = threading.Event()
        self._reussi = False
        self._fil = threading.Thread(target=self._executer, name="mise-a-jour", daemon=True)

    # Interface pour les autres fils

    def demarrer(self, delai: float = 5.0) -> bool:
        """Ouvre la fenêtre ; False si elle n'a pas pu l'être."""
        self._fil.start()
        self._pret.wait(delai)
        return self._reussi

    @property
    def ouverte(self) -> bool:
        return self._reussi and self._fil.is_alive()

    def avancer(self, recus: int, total: int | None) -> None:
        self._texte, self._valeur = texte_progression(recus, total), pourcentage(recus, total)

    def installer(self) -> None:
        """Téléchargement vérifié, l'installateur démarre : plus d'annulation possible."""
        self._texte, self._valeur = t("fenetre_maj.installation"), None
        self._phase = "installation"

    def echouer(self, texte: str) -> None:
        """Montre l'échec jusqu'à ce que l'utilisateur ferme la fenêtre."""
        self._texte, self._valeur = texte, 0
        self._phase = "echec"

    def cliquer(self) -> None:
        """Équivaut à un clic sur le bouton (ou sur la croix)."""
        self._clic.set()

    def fermer(self) -> None:
        self._fermeture.set()
        if threading.current_thread() is not self._fil and self._fil.is_alive():
            self._fil.join(5)

    # Fil de la fenêtre

    def _executer(self) -> None:
        racine = None
        try:
            racine = self._construire()
            self._reussi = True
        except Exception:
            journal.exception("Fenêtre de mise à jour impossible")
        self._pret.set()
        try:
            if self._reussi:
                racine.mainloop()
        finally:
            # Tk doit être libéré dans le fil qui l'a créé (journal de bord #18).
            self._tk = self._icone = self._etiquette = self._barre = self._bouton = racine = None
            import gc

            gc.collect()

    def _construire(self):
        import tkinter as tk
        from tkinter import ttk

        from say4win.tray import image

        self._tk = racine = tk.Tk()
        racine.withdraw()
        racine.title(t("fenetre_maj.titre"))
        racine.resizable(False, False)
        racine.attributes("-topmost", True)
        tampon = io.BytesIO()
        image("pret", 64).save(tampon, format="PNG")
        self._icone = tk.PhotoImage(master=racine, data=base64.b64encode(tampon.getvalue()))
        racine.iconphoto(True, self._icone)
        echelle = racine.winfo_fpixels("1i") / 96
        marge, largeur = round(16 * echelle), round(LARGEUR * echelle)
        cadre = ttk.Frame(racine, padding=marge)
        cadre.pack()
        ttk.Label(
            cadre,
            text=t("fenetre_maj.version", version=self.version),
            font=("Segoe UI", 10, "bold"),
        ).pack(anchor="w")
        self._etiquette = ttk.Label(cadre, font=("Segoe UI", 9), wraplength=largeur)
        self._etiquette.pack(anchor="w", pady=(marge // 2, marge // 4))
        self._barre = ttk.Progressbar(cadre, length=largeur, maximum=100)
        self._barre.pack()
        self._bouton = ttk.Button(cadre, command=self.cliquer)
        self._bouton.pack(anchor="e", pady=(marge, 0))
        racine.protocol("WM_DELETE_WINDOW", self.cliquer)
        racine.bind("<Escape>", lambda _evenement: self.cliquer())
        self._actualiser()
        racine.update_idletasks()
        x = (racine.winfo_screenwidth() - racine.winfo_reqwidth()) // 2
        y = (racine.winfo_screenheight() - racine.winfo_reqheight()) // 2
        racine.geometry(f"+{x}+{y}")
        racine.deiconify()
        racine.after(PERIODE_MS, self._tic)
        return racine

    def _tic(self) -> None:
        if self._clic.is_set():
            self._clic.clear()
            if self._phase == "telechargement":
                self._fermeture.set()
                try:
                    self.sur_annulation()
                except Exception:
                    journal.exception("Annulation de la mise à jour impossible")
            elif self._phase == "echec":
                self._fermeture.set()
        if self._fermeture.is_set():
            self._tk.destroy()
            return
        self._actualiser()
        self._tk.after(PERIODE_MS, self._tic)

    def _actualiser(self) -> None:
        phase = self._phase
        voulu = {"texte": self._texte, "valeur": self._valeur, "bouton": phase != "installation"}
        if voulu == self.affiche:
            return
        self._etiquette.configure(text=voulu["texte"])
        if voulu["valeur"] is None:
            if self.affiche.get("valeur", 0) is not None:
                self._barre.configure(mode="indeterminate")
                self._barre.start(15)
        else:
            self._barre.stop()
            self._barre.configure(mode="determinate", value=voulu["valeur"])
        self._bouton.configure(
            text=t("fenetre_maj.fermer") if phase == "echec" else t("fenetre_maj.annuler"),
            state="normal" if voulu["bouton"] else "disabled",
        )
        self.affiche = voulu
