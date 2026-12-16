; Installateur de say4win (CONCEPTION.md, section 6.2), compilé par la CI avec Inno Setup 6.
; Lancé par installer/installateur.py, qui passe les valeurs ci-dessous avec /D.
;   Version      version du paquet (say4win.__version__), ex. 0.1.0.dev0
;   VersionNum   quatre nombres pour la ressource de version, ex. 0.1.0.0
;   Source       dossier construit par PyInstaller (dist\say4win)
;   Icone        icône de l'installateur (.ico)
;   Licence      fichier LICENSE

#ifndef Version
  #error Passer /DVersion=... (voir installer/installateur.py)
#endif

[Setup]
; Identifiant fixe : il relie les mises à jour et la désinstallation. Ne jamais le changer.
AppId={{6C1F0B52-8E5B-4C36-9C1F-5A4E2D7B9A31}
AppName=say4win
AppVersion={#Version}
AppVerName=say4win {#Version}
AppPublisher=Bechir Zalila
AppPublisherURL=https://github.com/BechirZalila/say4win
AppSupportURL=https://github.com/BechirZalila/say4win/issues
VersionInfoVersion={#VersionNum}
VersionInfoProductName=say4win
VersionInfoDescription=say4win setup
; Installation par utilisateur, sans droits administrateur : {userpf} vaut
; %LOCALAPPDATA%\Programs.
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=
DefaultDirName={userpf}\say4win
DisableProgramGroupPage=yes
LicenseFile={#Licence}
OutputBaseFilename=say4win-{#Version}-setup
SetupIconFile={#Icone}
UninstallDisplayIcon={app}\say4win.exe
UninstallDisplayName=say4win
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; Windows 11 seulement.
MinVersion=10.0.22000
; Application lancée (mutex d'instance unique, say4win.application.NOM_MUTEX) : l'assistant
; demande de la quitter avant d'installer ou de désinstaller.
AppMutex=Local\say4win-instance-unique
ShowLanguageDialog=auto

[Languages]
Name: "french"; MessagesFile: "compiler:Languages\French.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
french.TacheDemarrage=Lancer say4win au démarrage de Windows
english.TacheDemarrage=Start say4win with Windows
french.TacheMenu=Créer un raccourci dans le menu Démarrer
english.TacheMenu=Create a Start menu shortcut
french.SupprimerParametres=Supprimer aussi vos paramètres de say4win (voix, langues, raccourci) ?
english.SupprimerParametres=Also delete your say4win settings (voices, languages, shortcut)?

[Tasks]
Name: "demarrage"; Description: "{cm:TacheDemarrage}"
Name: "menudemarrer"; Description: "{cm:TacheMenu}"

[InstallDelete]
; Mise à jour : les fichiers d'une ancienne version qui n'existent plus ne doivent pas rester.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "{#Source}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\say4win"; Filename: "{app}\say4win.exe"; Tasks: menudemarrer

[Registry]
; Même valeur que say4win.demarrage.commande() dans l'application empaquetée : le menu de
; l'icône affiche donc la case cochée.
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; \
  ValueName: "say4win"; ValueData: """{app}\say4win.exe"""; Tasks: demarrage; \
  Flags: uninsdeletevalue

[Run]
Filename: "{app}\say4win.exe"; Description: "{cm:LaunchProgram,say4win}"; \
  Flags: nowait postinstall skipifsilent
; Mise à jour lancée par say4win (mises_a_jour.commande_installation) : relance après
; l'installation silencieuse.
Filename: "{app}\say4win.exe"; Flags: nowait; Check: OptionPresente('/RELANCER')

[Code]
const
  CLE_RUN = 'Software\Microsoft\Windows\CurrentVersion\Run';
  SYNCHRONIZE = $00100000;
  ATTENTE_MAX_MS = 30000;

function OpenProcess(Acces: Cardinal; Heriter: Boolean; Pid: Cardinal): THandle;
  external 'OpenProcess@kernel32.dll stdcall';
function WaitForSingleObject(Poignee: THandle; DelaiMs: Cardinal): Cardinal;
  external 'WaitForSingleObject@kernel32.dll stdcall';
function CloseHandle(Poignee: THandle): Boolean;
  external 'CloseHandle@kernel32.dll stdcall';

{ Vrai si l'option (ex. /SUPPRIMERPARAMETRES) figure sur la ligne de commande. }
function OptionPresente(const Nom: String): Boolean;
var
  I: Integer;
begin
  Result := False;
  for I := 1 to ParamCount do
    if CompareText(ParamStr(I), Nom) = 0 then
      Result := True;
end;

{ Mise à jour lancée par say4win : /ATTENDRE=<pid> attend la fin de ce processus (au plus
  30 s), sans quoi say4win.exe, encore ouvert, ne pourrait pas être remplacé. }
function InitializeSetup(): Boolean;
var
  Pid: Integer;
  Poignee: THandle;
begin
  Result := True;
  Pid := StrToIntDef(ExpandConstant('{param:ATTENDRE|0}'), 0);
  if Pid > 0 then
  begin
    Poignee := OpenProcess(SYNCHRONIZE, False, Pid);
    if Poignee <> 0 then
    begin
      WaitForSingleObject(Poignee, ATTENTE_MAX_MS);
      CloseHandle(Poignee);
    end;
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Commande: String;
begin
  if CurUninstallStep = usUninstall then
  begin
    { La case du menu de l'icône peut avoir créé la valeur Run après l'installation :
      on la retire si elle lance cette copie de say4win (pas une autre installation). }
    if RegQueryStringValue(HKCU, CLE_RUN, 'say4win', Commande) then
      if Pos(Lowercase(ExpandConstant('{app}')), Lowercase(Commande)) > 0 then
        RegDeleteValue(HKCU, CLE_RUN, 'say4win');
  end;
  if CurUninstallStep = usPostUninstall then
  begin
    { Journaux : toujours supprimés. }
    DelTree(ExpandConstant('{localappdata}\say4win'), True, True, True);
    { Paramètres et cache des voix : sur demande (question, ou /SUPPRIMERPARAMETRES en
      désinstallation silencieuse). }
    if OptionPresente('/SUPPRIMERPARAMETRES') or
       ((not UninstallSilent) and
        (MsgBox(CustomMessage('SupprimerParametres'), mbConfirmation,
                MB_YESNO or MB_DEFBUTTON2) = IDYES)) then
      DelTree(ExpandConstant('{userappdata}\say4win'), True, True, True);
  end;
end;
