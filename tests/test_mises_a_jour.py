"""Mises à jour (CONCEPTION.md, 6.4) : sans réseau, les accès HTTP sont simulés."""

import asyncio
import hashlib
import io
import json
import subprocess
import sys
import urllib.error
from pathlib import Path

import pytest

from say4win import mises_a_jour as maj

INSTALLATEUR = b"MZ installateur de test" * 1000


def reponse_github(version="0.2.0", avec_empreinte=True, architectures=("x64",), **autres) -> dict:
    actifs = []
    for architecture in architectures:
        nom = maj.nom_installateur(version, architecture)
        actifs.append({"name": nom, "browser_download_url": f"https://exemple/{nom}"})
        if avec_empreinte:
            actifs.append(
                {"name": nom + ".sha256", "browser_download_url": f"https://exemple/{nom}.sha256"}
            )
    return {
        "tag_name": f"v{version}",
        "html_url": f"https://github.com/BechirZalila/say4win/releases/tag/v{version}",
        "draft": False,
        "prerelease": False,
        "assets": actifs,
    } | autres


class FauxReseau:
    """`ouvrir(url)` de mises_a_jour : renvoie le contenu associé à l'URL."""

    def __init__(self, contenus: dict[str, bytes | Exception]):
        self.contenus = contenus
        self.urls: list[str] = []

    def __call__(self, url: str):
        self.urls.append(url)
        contenu = self.contenus[url]
        if isinstance(contenu, Exception):
            raise contenu
        return io.BytesIO(contenu)


# Versions


@pytest.mark.parametrize(
    ("publiee", "actuelle", "attendu"),
    [
        ("v0.2.0", "0.1.0", True),
        ("v0.1.1", "0.1.0", True),
        ("v1.0.0", "0.9.9", True),
        ("v0.10.0", "0.9.0", True),  # comparaison numérique, pas alphabétique
        ("v0.1.0", "0.1.0", False),
        ("v0.1.0", "0.2.0", False),
        ("v0.1.0", "0.1.0.dev0", True),  # une version de développement précède la finale
        ("0.1.0", "0.1.0.dev0", True),
        ("v0.1.0rc1", "0.1.0", False),
        ("nimporte", "0.1.0", False),
        ("v0.2", "0.1.0", False),
    ],
)
def test_plus_recente(publiee, actuelle, attendu):
    assert maj.plus_recente(publiee, actuelle) is attendu


# Lecture de la réponse de GitHub


def test_publication_lue():
    publication = maj.lire_publication(reponse_github("0.2.0"))
    assert publication == maj.Publication(
        version="0.2.0",
        page="https://github.com/BechirZalila/say4win/releases/tag/v0.2.0",
        installateur="https://exemple/say4win-0.2.0-setup.exe",
        empreinte="https://exemple/say4win-0.2.0-setup.exe.sha256",
    )


def test_noms_des_installateurs():
    # Le nom x64 ne change pas : les versions 0.1.0 à 0.1.2 cherchent « -setup.exe ».
    assert maj.nom_installateur("0.1.3", "x64") == "say4win-0.1.3-setup.exe"
    assert maj.nom_installateur("0.1.3", "arm64") == "say4win-0.1.3-setup-arm64.exe"
    assert not maj.nom_installateur("0.1.3", "arm64").endswith("-setup.exe")


@pytest.mark.parametrize(
    ("machine", "attendu"),
    [("AMD64", "x64"), ("ARM64", "arm64"), ("aarch64", "arm64"), ("x86", "x64")],
)
def test_architecture_courante(monkeypatch, machine, attendu):
    monkeypatch.setattr(maj.platform, "machine", lambda: machine)
    assert maj.architecture_courante() == attendu


def test_installateur_choisi_selon_l_architecture():
    donnees = reponse_github("0.2.0", architectures=("arm64", "x64"))  # ARM listé en premier
    x64 = maj.lire_publication(donnees, "x64")
    arm = maj.lire_publication(donnees, "arm64")
    assert x64.installateur == "https://exemple/say4win-0.2.0-setup.exe"
    assert x64.empreinte == "https://exemple/say4win-0.2.0-setup.exe.sha256"
    assert arm.installateur == "https://exemple/say4win-0.2.0-setup-arm64.exe"
    assert arm.empreinte == "https://exemple/say4win-0.2.0-setup-arm64.exe.sha256"


def test_arm_sans_installateur_arm_prend_celui_de_x64():
    # Les anciennes Releases n'ont que l'installateur x64, qui tourne par émulation.
    publication = maj.lire_publication(reponse_github("0.2.0"), "arm64")
    assert publication.installateur == "https://exemple/say4win-0.2.0-setup.exe"


def test_x64_ne_prend_jamais_l_installateur_arm():
    donnees = reponse_github("0.2.0", architectures=("arm64",))
    assert maj.lire_publication(donnees, "x64").installateur is None


def test_publication_sans_installateur():
    donnees = reponse_github("0.2.0") | {"assets": []}
    publication = maj.lire_publication(donnees)
    assert publication.installateur is None and publication.empreinte is None


@pytest.mark.parametrize("champ", ["draft", "prerelease"])
def test_brouillon_et_preversion_ignores(champ):
    assert maj.lire_publication(reponse_github("0.2.0", **{champ: True})) is None


def test_reponse_inattendue_ignoree():
    assert maj.lire_publication({"message": "Not Found"}) is None
    assert maj.lire_publication([]) is None


def test_rechercher_trouve_une_version_plus_recente():
    reseau = FauxReseau({maj.URL_DERNIERE: json.dumps(reponse_github("0.2.0")).encode()})
    publication = maj.rechercher("0.1.0", ouvrir=reseau)
    assert publication.version == "0.2.0"
    assert reseau.urls == [maj.URL_DERNIERE]


def test_rechercher_deja_a_jour():
    reseau = FauxReseau({maj.URL_DERNIERE: json.dumps(reponse_github("0.1.0")).encode()})
    assert maj.rechercher("0.1.0", ouvrir=reseau) is None


def test_rechercher_sans_publication():
    # Avant la première Release, l'API répond 404.
    erreur = urllib.error.HTTPError(maj.URL_DERNIERE, 404, "Not Found", None, None)
    assert maj.rechercher("0.1.0", ouvrir=FauxReseau({maj.URL_DERNIERE: erreur})) is None


def test_rechercher_sans_reseau_leve_une_erreur():
    erreur = urllib.error.URLError("pas de réseau")
    with pytest.raises(urllib.error.URLError):
        maj.rechercher("0.1.0", ouvrir=FauxReseau({maj.URL_DERNIERE: erreur}))


def test_adresse_de_recherche_remplacable(monkeypatch):
    # Contrôle manuel avec une Release simulée par un serveur local.
    monkeypatch.setenv("SAY4WIN_URL_MISES_A_JOUR", "http://127.0.0.1:8000/derniere")
    reseau = FauxReseau({"http://127.0.0.1:8000/derniere": b"{}"})
    assert maj.rechercher("0.1.0", ouvrir=reseau) is None
    assert reseau.urls == ["http://127.0.0.1:8000/derniere"]


def test_requete_identifie_l_application():
    requete = maj.requete("https://exemple/x")
    assert requete.get_header("User-agent").startswith("say4win/")
    assert requete.get_header("Accept") == "application/vnd.github+json"


# Téléchargement


def publication_et_reseau(contenu=INSTALLATEUR, empreinte=None):
    publication = maj.lire_publication(reponse_github("0.2.0"))
    empreinte = empreinte or hashlib.sha256(INSTALLATEUR).hexdigest()
    reseau = FauxReseau(
        {
            publication.installateur: contenu,
            # Format de sha256sum : empreinte, deux espaces, nom du fichier.
            publication.empreinte: f"{empreinte}  say4win-0.2.0-setup.exe\n".encode(),
        }
    )
    return publication, reseau


def test_telecharger_verifie_l_empreinte(tmp_path):
    publication, reseau = publication_et_reseau()
    chemin = maj.telecharger(publication, tmp_path, ouvrir=reseau)
    assert chemin == tmp_path / "say4win-0.2.0-setup.exe"
    assert chemin.read_bytes() == INSTALLATEUR


def test_empreinte_en_majuscules_acceptee(tmp_path):
    publication, reseau = publication_et_reseau(
        empreinte=hashlib.sha256(INSTALLATEUR).hexdigest().upper()
    )
    assert maj.telecharger(publication, tmp_path, ouvrir=reseau).exists()


def test_fichier_corrompu_refuse_et_supprime(tmp_path):
    publication, reseau = publication_et_reseau(contenu=INSTALLATEUR[:-1])
    with pytest.raises(maj.EmpreinteInvalide):
        maj.telecharger(publication, tmp_path, ouvrir=reseau)
    assert list(tmp_path.iterdir()) == []


def test_sans_empreinte_publiee_rien_n_est_installe(tmp_path):
    publication = maj.lire_publication(reponse_github("0.2.0", avec_empreinte=False))
    with pytest.raises(maj.EmpreinteInvalide):
        maj.telecharger(publication, tmp_path, ouvrir=FauxReseau({}))


def test_empreinte_illisible_refusee(tmp_path):
    publication, reseau = publication_et_reseau(empreinte="pas-une-empreinte")
    with pytest.raises(maj.EmpreinteInvalide):
        maj.telecharger(publication, tmp_path, ouvrir=reseau)


# Installation


def test_commande_d_installation():
    commande = maj.commande_installation(Path(r"C:\t\say4win-0.2.0-setup.exe"), 1234)
    assert commande[0] == r"C:\t\say4win-0.2.0-setup.exe"
    # Barre de progression visible, sans question ; « Lancer au démarrage » laissé tel que
    # l'utilisateur l'a choisi dans le menu ; relance après l'attente de say4win.
    for option in (
        "/SILENT",
        "/SUPPRESSMSGBOXES",
        "/NORESTART",
        # « Rechercher les mises à jour » gardée cochée : la mise à jour ne réécrit pas un
        # choix fait depuis le menu.
        "/MERGETASKS=!demarrage,majauto",
        "/RELANCER",
        "/ATTENDRE=1234",
    ):
        assert option in commande


def test_installateur_lance_detache(tmp_path):
    lances = []

    def popen(commande, **options):
        lances.append((commande, options))

    maj.lancer_installation(tmp_path / "s.exe", 42, popen=popen)
    commande, options = lances[0]
    assert "/ATTENDRE=42" in commande
    assert options["creationflags"] & subprocess.DETACHED_PROCESS


def test_application_installee(tmp_path, monkeypatch):
    (tmp_path / "say4win.exe").write_bytes(b"")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "say4win.exe"))
    assert not maj.installee()  # dossier dist : pas de désinstallateur
    (tmp_path / "unins000.exe").write_bytes(b"")
    assert maj.installee()


def test_application_non_figee_jamais_installee(monkeypatch):
    monkeypatch.delattr(sys, "frozen", raising=False)
    assert not maj.installee()


# Recherche périodique


def test_recherche_periodique():
    appels, resultats, attentes = [], [], []
    actif = {"oui": True}

    def rechercher():
        appels.append(1)
        if len(appels) == 2:
            raise OSError("réseau")
        return "publication"

    async def dormir(secondes):
        attentes.append(secondes)
        if len(attentes) == 4:
            actif["oui"] = False
        if len(attentes) > 5:
            raise asyncio.CancelledError

    async def principal():
        with pytest.raises(asyncio.CancelledError):
            await maj.rechercher_periodiquement(
                rechercher,
                lambda resultat: resultats.append(resultat),
                actif=lambda: actif["oui"],
                dormir=dormir,
            )

    asyncio.run(principal())
    assert attentes == [maj.PREMIERE_RECHERCHE] + [maj.INTERVALLE] * 5
    # Troisième recherche, puis désactivée : plus d'appel.
    assert len(appels) == 3
    # Un échec automatique ne notifie rien.
    assert resultats == ["publication", "publication"]


# Progression et annulation du téléchargement (étape 12)


class ReponseAvecTaille(io.BytesIO):
    def __init__(self, contenu, taille):
        super().__init__(contenu)
        self.headers = {} if taille is None else {"Content-Length": str(taille)}


@pytest.mark.parametrize("taille_connue", [True, False])
def test_telecharger_signale_la_progression(tmp_path, taille_connue):
    contenu = b"x" * (2 * maj.TAILLE_BLOC + 10)
    publication, reseau = publication_et_reseau(contenu, hashlib.sha256(contenu).hexdigest())
    total = len(contenu) if taille_connue else None

    def ouvrir(url):
        reponse = reseau(url)
        if url == publication.installateur:
            return ReponseAvecTaille(reponse.read(), total)
        return reponse

    etapes = []
    maj.telecharger(
        publication, tmp_path, ouvrir=ouvrir, progression=lambda *valeurs: etapes.append(valeurs)
    )
    assert etapes == [
        (0, total),
        (maj.TAILLE_BLOC, total),
        (2 * maj.TAILLE_BLOC, total),
        (len(contenu), total),
    ]


def test_telechargement_annule_ne_laisse_pas_de_fichier(tmp_path):
    contenu = b"x" * (5 * maj.TAILLE_BLOC)
    publication, reseau = publication_et_reseau(contenu)
    etapes = []
    with pytest.raises(maj.TelechargementAnnule):
        maj.telecharger(
            publication,
            tmp_path,
            ouvrir=reseau,
            progression=lambda recus, _total: etapes.append(recus),
            annule=lambda: len(etapes) >= 3,
        )
    assert etapes[-1] == 2 * maj.TAILLE_BLOC
    assert list(tmp_path.iterdir()) == []
