# Spécification PyInstaller de say4win, en mode dossier (CONCEPTION.md, section 5).
# Lancée par installer/construire.py, qui prépare l'icône et copie les licences.
# -*- mode: python -*-

import sys
from pathlib import Path

from PyInstaller.utils.win32.versioninfo import (
    FixedFileInfo,
    StringFileInfo,
    StringStruct,
    StringTable,
    VarFileInfo,
    VarStruct,
    VSVersionInfo,
)

DOSSIER = Path(SPECPATH)
sys.path.insert(0, str(DOSSIER))
import outils  # noqa: E402

from say4win import __version__  # noqa: E402

ICONE = outils.ecrire_icone(Path(workpath) / "say4win.ico")
NUMERO = outils.version_windows(__version__)
SRC = outils.RACINE / "src" / "say4win"

# Le nom affiché par Windows (Gestionnaire des tâches, applications de démarrage, mélangeur
# de volume) vient de FileDescription : « say4win » et non « Python ».
version = VSVersionInfo(
    ffi=FixedFileInfo(filevers=NUMERO, prodvers=NUMERO),
    kids=[
        StringFileInfo(
            [
                StringTable(
                    "040904B0",
                    [
                        StringStruct("CompanyName", "say4win"),
                        StringStruct("FileDescription", "say4win"),
                        StringStruct("FileVersion", __version__),
                        StringStruct("InternalName", "say4win"),
                        StringStruct("LegalCopyright", "MIT License"),
                        StringStruct("OriginalFilename", "say4win.exe"),
                        StringStruct("ProductName", "say4win"),
                        StringStruct("ProductVersion", __version__),
                    ],
                )
            ]
        ),
        VarFileInfo([VarStruct("Translation", [0x0409, 0x04B0])]),
    ],
)

analyse = Analysis(
    [str(DOSSIER / "lanceur.py")],
    pathex=[str(outils.RACINE / "src")],
    datas=[(str(SRC / "i18n" / "*.json"), "say4win/i18n")],
    # Imports invisibles à l'analyse : moteur de pystray choisi à l'exécution, module
    # binaire de cffi chargé par miniaudio.
    hiddenimports=["pystray._win32", "_cffi_backend"],
    # Outils de développement, et extensions de Pillow inutiles (l'application ne fait que
    # dessiner son icône) : AVIF, WebP, polices, profils de couleur.
    excludes=[
        "pytest",
        "ruff",
        "PyInstaller",
        "PIL._avif",
        "PIL._webp",
        "PIL._imagingft",
        "PIL._imagingcms",
    ],
    # Bibliothèques LGPL en fichiers source à côté de l'exécutable : remplaçables.
    module_collection_mode={nom: "py" for nom in outils.MODULES_REMPLACABLES},
)
# Fuseaux horaires de Tcl : la commande `clock` n'est pas utilisée.
analyse.datas = [d for d in analyse.datas if not d[0].replace("\\", "/").startswith("_tcl_data/tzdata")]
pyz = PYZ(analyse.pure)
exe = EXE(
    pyz,
    analyse.scripts,
    [],
    exclude_binaries=True,
    name="say4win",
    icon=str(ICONE),
    version=version,
    console=False,
    upx=False,
)
coll = COLLECT(exe, analyse.binaries, analyse.datas, name="say4win", upx=False)
