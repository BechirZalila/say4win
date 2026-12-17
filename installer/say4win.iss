; Installateur de say4win (CONCEPTION.md, section 6.2), compilé par la CI avec Inno Setup 6.
; Lancé par installer/installateur.py, qui passe les valeurs ci-dessous avec /D.
;   Version      version du paquet (say4win.__version__), ex. 0.1.0.dev0
;   VersionNum   quatre nombres pour la ressource de version, ex. 0.1.0.0
;   Source       dossier construit par PyInstaller (dist\say4win)
;   Icone        icône de l'installateur (.ico)
;   Licence      fichier LICENSE
;   Architectures  x64compatible (Intel, et ARM par émulation) ou arm64 (application ARM)
;   NomSortie    nom du fichier produit, sans .exe (say4win-X.Y.Z-setup[-arm64])

#ifndef Version
  #error Passer /DVersion=... (voir installer/installateur.py)
#endif
#ifndef Architectures
  #define Architectures "x64compatible"
#endif
#ifndef NomSortie
  #define NomSortie "say4win-" + Version + "-setup"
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
; Nom et version du produit identiques à ceux de say4win.exe (exigence de SignPath).
VersionInfoProductVersion={#VersionNum}
VersionInfoProductTextVersion={#Version}
VersionInfoDescription=say4win setup
; Installation par utilisateur, sans droits administrateur : {userpf} vaut
; %LOCALAPPDATA%\Programs.
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=
DefaultDirName={userpf}\say4win
DisableProgramGroupPage=yes
LicenseFile={#Licence}
OutputBaseFilename={#NomSortie}
SetupIconFile={#Icone}
UninstallDisplayIcon={app}\say4win.exe
UninstallDisplayName=say4win
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed={#Architectures}
ArchitecturesInstallIn64BitMode={#Architectures}
; Windows 11 seulement.
MinVersion=10.0.22000
; Application lancée (mutex d'instance unique, say4win.application.NOM_MUTEX) : l'assistant
; demande de la quitter avant d'installer ou de désinstaller.
AppMutex=Local\say4win-instance-unique
ShowLanguageDialog=auto

[Languages]
; Page de confidentialité avant les options (CONCEPTION.md 6.2, PRIVACY.md).
Name: "french"; MessagesFile: "compiler:Languages\French.isl"; \
  InfoBeforeFile: "confidentialite.fr.txt"
Name: "english"; MessagesFile: "compiler:Default.isl"; \
  InfoBeforeFile: "confidentialite.en.txt"

[CustomMessages]
french.TacheDemarrage=Lancer say4win au démarrage de Windows
english.TacheDemarrage=Start say4win with Windows
french.TacheMenu=Créer un raccourci dans le menu Démarrer
english.TacheMenu=Create a Start menu shortcut
french.TacheMisesAJour=Rechercher les mises à jour automatiquement (GitHub)
english.TacheMisesAJour=Check for updates automatically (GitHub)
french.SupprimerParametres=Supprimer aussi vos paramètres de say4win (voix, langues, raccourci) ?
english.SupprimerParametres=Also delete your say4win settings (voices, languages, shortcut)?

[Tasks]
Name: "demarrage"; Description: "{cm:TacheDemarrage}"
Name: "menudemarrer"; Description: "{cm:TacheMenu}"
Name: "majauto"; Description: "{cm:TacheMisesAJour}"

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

{ Option « Rechercher les mises à jour » décochée : "mises_a_jour": false dans les
  paramètres (say4win.parametres), sans toucher aux autres champs. Le fichier est écrit
  par say4win en JSON indenté ; il est créé s'il n'existe pas encore. }
procedure DesactiverMisesAJour();
var
  Chemin: String;
  Texte: AnsiString;
  Position: Integer;
  Suite: AnsiString;
begin
  Chemin := ExpandConstant('{userappdata}\say4win\parametres.json');
  if not LoadStringFromFile(Chemin, Texte) then
  begin
    ForceDirectories(ExtractFileDir(Chemin));
    SaveStringToFile(Chemin, '{' + #10 + '  "mises_a_jour": false' + #10 + '}' + #10, False);
    Exit;
  end;
  Position := Pos('"mises_a_jour": true', Texte);
  if Position > 0 then
    Texte := Copy(Texte, 1, Position - 1) + '"mises_a_jour": false' +
      Copy(Texte, Position + Length('"mises_a_jour": true'), MaxInt)
  else if Pos('"mises_a_jour"', Texte) = 0 then
  begin
    Position := Pos('{', Texte);
    if Position = 0 then
      Exit;  { fichier illisible : say4win le signalera, on n'y touche pas }
    Suite := Trim(Copy(Texte, Position + 1, MaxInt));
    if Copy(Suite, 1, 1) = '}' then
      Texte := Copy(Texte, 1, Position) + #10 + '  "mises_a_jour": false' + #10 + Suite
    else
      Texte := Copy(Texte, 1, Position) + #10 + '  "mises_a_jour": false,' +
        Copy(Texte, Position + 1, MaxInt);
  end
  else
    Exit;  { déjà à false }
  SaveStringToFile(Chemin, Texte, False);
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if (CurStep = ssPostInstall) and not WizardIsTaskSelected('majauto') then
    DesactiverMisesAJour();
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
