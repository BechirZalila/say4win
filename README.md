# say4win

*[Version française](README.fr.md)*

Speak the selected text on Windows 11 with a global shortcut, in the spirit of the
macOS "Speak selection" feature (Option+Esc).

Select some text in any application, press **Alt+Esc**, and say4win reads it aloud. The
language is detected sentence by sentence and the voice switches automatically when the
text moves from one language to another (French, English and Tunisian Arabic by default).
Press the shortcut again to stop.

## Installation

1. Download the installer from the
   [latest release](https://github.com/BechirZalila/say4win/releases/latest):
   `say4win-X.Y.Z-setup.exe` for an Intel or AMD PC, `say4win-X.Y.Z-setup-arm64.exe` for a
   Windows ARM PC (Snapdragon, for example). On an ARM PC the Intel installer also works,
   through emulation.
2. Run it. It installs for your account only, in `%LOCALAPPDATA%\Programs\say4win`,
   without administrator rights. The wizard follows the Windows language (French or
   English), shows the [privacy policy](PRIVACY.md) and offers three options: start
   say4win with Windows, a Start menu shortcut, and automatic update checks.

The installer and the program are **not signed yet**, so Windows SmartScreen may show
"Windows protected your PC". Click **More info**, then **Run anyway**. Some antivirus
programs may also ask for confirmation. Signing is planned for a later version (see
[Code signing policy](#code-signing-policy)).

Requirements: Windows 11 (64-bit, Intel/AMD or ARM64) and an Internet connection. The ARM64
build is built and tested in GitHub's CI (real install and uninstall on a Windows ARM
runner) but not yet on a physical ARM PC: the shortcut, tray icon and sound are unverified
there.

## Usage

- Select text, press **Alt+Esc**: say4win reads it. Press again to stop.
- A small panel appears at the bottom of the screen while reading, with **Pause** and
  **Stop** buttons. It never takes the focus away from your application; drag it to move
  it, its position is remembered.
- The tray icon menu gives access to:
  - the status line (ready, reading, error) and the current shortcut;
  - **Read the clipboard** and **Stop reading**;
  - **Voices**: one voice per active language;
  - **Active languages**: the languages the detector chooses from (among 12);
  - **Speech rate**;
  - **Show the reading panel** and **Start with Windows**;
  - **Updates** (see below);
  - the settings file, the log folder, About and Quit.

### Settings

Settings live in `%APPDATA%\say4win\parametres.json` and are reloaded as soon as the
file is saved (menu, **Open the settings file**). An invalid value falls back to its
default, with a notification.

| Field | Default | Meaning |
|---|---|---|
| `raccourci` | `"alt+esc"` | Shortcut: modifiers `ctrl`, `alt`, `shift`, `win` and one key (`a`-`z`, `0`-`9`, `f1`-`f24`, `space`, `esc`, `enter`, `tab`, `insert`, `delete`, `home`, `end`, `pageup`, `pagedown`, `pause`), e.g. `"ctrl+alt+r"` |
| `langues` | `["fr", "en", "ar"]` | Active languages (ISO 639-1 codes) |
| `voix` | Denise, Aria, Reem | Voice per language, e.g. `"en": "en-GB-SoniaNeural"` |
| `debit` | `"+0%"` | Speech rate, from `"-50%"` to `"+100%"` |
| `demarrage_auto` | `true` | Start with Windows |
| `interface` | `"auto"` | Interface language: `auto` (Windows language), `fr` or `en` |
| `panneau` | `true` | Show the reading panel |
| `panneau_position` | `null` | Panel position, set when you move it |
| `mises_a_jour` | `true` | Check for updates automatically |

### Updates

say4win checks the GitHub releases of this repository 30 seconds after it starts, then
once a day. When a new version is out, a notification appears and the menu shows
**Install version X**. Clicking either one downloads the installer (a window shows the progress and
lets you cancel), checks its SHA-256 checksum, closes say4win, installs the new version and starts it again. Nothing is installed
without that click. Automatic checks can be turned off in **Updates**, **Check
automatically**; **Check now** still works.

### Uninstall

Windows Settings, **Apps**, **Installed apps**, say4win, **Uninstall**. The program, its
shortcut, its startup entry and its logs are removed; you are asked whether to delete your
settings as well.

## Privacy

Full details in the [privacy policy](PRIVACY.md).

- say4win uses the online text-to-speech service behind Microsoft Edge's "Read aloud"
  feature, through the [`edge-tts`](https://github.com/rany2/edge-tts) library. **The text
  you ask it to read is sent to Microsoft.** Do not use say4win on text you are not
  allowed to share.
- Update checks contact `api.github.com`, which sees your IP address. They can be turned
  off (see above).
- The text being read is never written to the logs (`%LOCALAPPDATA%\say4win\logs`): only
  its length, the detected languages, timings and the window class name.
- The selection is captured through the clipboard, whose previous content is restored
  right after. If the Windows clipboard history (Win+V) is on, the text you had read may
  appear in it.

## Limitations

- **Online only.** Without a network connection, say4win shows a notification and does
  not read. The Microsoft service is not a documented public API: it may change or stop
  working without notice.
- The selection is copied with Ctrl+C (Ctrl+Shift+C in terminals). Applications that block
  copying, or where nothing is selected, give "No text selected"; **Read the clipboard**
  is then an alternative.
- Language detection works best on full sentences; a short fragment whose language is
  uncertain keeps the language of the previous sentence.
- Windows 11 only (Intel/AMD and ARM64). Not signed (see Installation).

## Code signing policy

Free code signing provided by [SignPath.io](https://about.signpath.io), certificate by [SignPath Foundation](https://signpath.org).

Status: the application to SignPath Foundation is in preparation. Until it is accepted,
releases (0.1.0 to 0.1.3) are not signed. Once it is, `say4win.exe` and the installer
of every release are signed.

- Committers and reviewers: [members of the repository](https://github.com/BechirZalila/say4win/graphs/contributors),
  currently [Bechir Zalila](https://github.com/BechirZalila). Changes from other
  contributors are reviewed before they are merged.
- Approvers: [Bechir Zalila](https://github.com/BechirZalila), owner of the repository,
  who approves every signing request by hand.
- Only binaries built from this repository by GitHub Actions on GitHub-hosted runners are
  signed. Third-party libraries shipped with say4win (Python runtime and packages) are
  not signed by this project.
- Privacy: see the [privacy policy](PRIVACY.md). say4win sends the text you ask it to
  read to Microsoft's text-to-speech service, and checks GitHub for updates unless you
  turn this off.

## Development

Python 3.12 is required.

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
.venv\Scripts\python -m pytest          # no network, no sound card needed
.venv\Scripts\python -m say4win         # run from source
.venv\Scripts\python -m say4win --diagnostic
```

The packaged program (PyInstaller, folder mode) and the installer (Inno Setup) are built
by GitHub Actions only, see `.github/workflows/tests.yml` and `installer/`. The design
(in French) is in [CONCEPTION.md](CONCEPTION.md) and the progress in [PLAN.md](PLAN.md).

## License

[MIT](LICENSE). Third-party components keep their own licenses, listed in the `licenses`
folder of the installation. `edge-tts` and `pystray` (LGPL-3.0) are shipped as plain
Python files in `_internal`, so they can be replaced.
