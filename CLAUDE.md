# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project state

say4win is a Windows 11 tray app that reads the selected text aloud on a global shortcut
(default Alt+Esc, press again to stop), like macOS "Speak selection". It detects the
language sentence by sentence and switches voice between languages, using the online
Microsoft Edge TTS service through the `edge-tts` library.

`CONCEPTION.md` (in French) is the validated design for version 1 and the source of truth.
`PLAN.md` splits it into numbered steps and records progress.

## Commands

Python 3.12 is installed system-wide in `C:\Program Files\Python312`. All commands run from
the repository root with the virtual environment in `.venv\` (PowerShell paths):

```powershell
# One-time setup
& "C:\Program Files\Python312\python.exe" -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"

# Default test suite (no network, no sound card); CI runs exactly this
.venv\Scripts\python -m pytest
# One file / one test
.venv\Scripts\python -m pytest tests/test_main.py
.venv\Scripts\python -m pytest tests/test_main.py::test_version_par_python_m
# Tests calling the Microsoft TTS service (excluded by default)
.venv\Scripts\python -m pytest -m reseau

# Lint and format (CI fails on either)
.venv\Scripts\ruff check .
.venv\Scripts\ruff format --check .

# Run the app
.venv\Scripts\python -m say4win --version
.venv\Scripts\python -m say4win --diagnostic   # checks every bundled component

# Packaged app: built by CI, never on this PC (see "Builds run in CI" below)
.venv\Scripts\python installer\recuperer.py      # CI build of HEAD -> dist\say4win
.venv\Scripts\python installer\recuperer.py --installateur   # CI installer -> dist\installateur
# Same for the ARM64 build (--arm64): dist\say4win-arm64, dist\installateur-arm64
.venv\Scripts\python -m pytest -m empaquetage   # tests on dist\say4win
```

The package version lives in `src/say4win/__init__.py` (`__version__`). CI
(`.github/workflows/tests.yml`, `windows-latest`) runs ruff and the default pytest suite on
every push to `main`, then a `construction` job builds the app and uploads it as artifacts.

## Builds run in CI (set by the user)

The user does not want build-only dependencies on their PC. The packaged app (and, from
step 7, the installer) is built only by GitHub Actions:

- `installer/construire.py` (job `construction`) compiles lingua from lingua-rs with only
  the 12 menu languages (Rust + maturin), creates a separate `build/env`, runs PyInstaller
  in folder mode, copies licenses. It is meant for CI; locally, Kaspersky blocks a Rust
  build script (see JOURNAL_DE_BORD.md #24).
- `installer/installateur.py` (same job) compiles `installer/say4win.iss` with Inno Setup
  (preinstalled on the runner); `pytest -m installateur` then really installs and
  uninstalls it, so those tests skip unless the `CI` variable is set. A `vX.Y.Z` tag
  publishes the installer in a GitHub Release (never tag without explicit approval).
- For a manual check: commit, push, wait for CI (`gh run watch`), then
  `installer/recuperer.py` downloads the build of that commit into `dist/say4win`, or the
  installer with `--installateur` (quit a running say4win first).
- Do not install PyInstaller, maturin, Inno Setup or Rust crates in `.venv` or on the PC.
  The `build` extra in `pyproject.toml` is for CI. Ask the user first if a local build
  ever seems necessary.

## Working rules (set by the user, mandatory)

- **Start of every session**: follow "Reprendre le travail" in `PLAN.md`: read "État
  courant" and the latest journal entry, check `git status` / `git log`, run the test suite,
  skim "Trouvailles par domaine" in `JOURNAL_DE_BORD.md`.
- **One step at a time.** Never start a step without the user's explicit go-ahead in the
  conversation; a go-ahead covers one step only. When a step is finished, stop and ask.
- **Tests**: every new feature gets at least one test; every bug fix starts with a failing
  test that reproduces it. The full default suite must pass before any commit.
- **End of step**: tick the boxes, update "État courant" and add a journal entry in
  `PLAN.md`, then commit and push in the same commit. No release or tag without explicit
  approval.
- Any deviation from `CONCEPTION.md` is raised with the user first, then recorded in both
  files.
- **Logbook**: `JOURNAL_DE_BORD.md` (in French) records every non-obvious problem met while
  working on this project: a command failing for a reason other than a typo, unexpected
  behaviour, anything that needed a hypothesis, a workaround or a retry, environment or
  tool trouble (Windows, antivirus, CI, Claude Code tools). Write the entry **as soon as
  the problem is solved** (open it "en cours" after two failed attempts), following the
  format and rules at the top of that file: continuous `#N` numbering, real time from
  `Get-Date -Format "yyyy-MM-dd HH:mm"`, exact error message, diagnostic, cause marked
  *certaine* or *probable*, discarded leads, resolution, "À retenir". Update the
  "Synthèse" table and "Trouvailles par domaine" at the same time, add a session header
  and a **Bilan** line at the end of a session, never rewrite past entries, never put the
  text being read or secrets in it. Before debugging, check "Trouvailles par domaine" for
  a known fix. Commit the logbook with the work it documents. In the final answer of a
  step, mention how many entries were added and the most notable one.

Public repository: https://github.com/BechirZalila/say4win (MIT). Commits use the GitHub
noreply address configured locally in this repo, not the user's real email.

## Planned architecture (from CONCEPTION.md)

Python 3.12 package under `src/say4win/`, three threads:

- **Main thread**: Win32 message loop receiving `WM_HOTKEY` (`RegisterHotKey`, `MOD_NOREPEAT`).
- **Tray thread**: `pystray` icon and menu (voices per language, active languages, rate,
  start with Windows, open settings/logs, quit).
- **asyncio thread**: `edge-tts` synthesis and playback. Each reading is one cancellable
  task; stop cancels it, empties the queue and cuts the sound. Threads talk through
  `asyncio.run_coroutine_threadsafe`.

Pipeline: hotkey → selection capture → sentence split + language detection (`lingua`,
restricted to active languages) → segments of consecutive same-language sentences →
`edge-tts` per segment (at most two synthesized ahead) → MP3 decoded in memory and played
with `miniaudio`.

## Constraints that are easy to break

- **Selection capture** goes through the clipboard: wait for hotkey modifiers to be
  released, save the clipboard, send Ctrl+C (Ctrl+Shift+C in terminal windows, where Ctrl+C
  interrupts), wait for `GetClipboardSequenceNumber` to change, read, then **restore** the
  previous clipboard content. Mark the copy with `ExcludeClipboardContentFromMonitorProcessing`.
- **Never log the text being read**, only its length and detected languages.
- **No hard-coded UI strings**: the interface is bilingual (French/English, following the
  Windows language unless `interface` is set), with strings in `src/say4win/i18n/fr.json`
  and `en.json` accessed through `t("key")`.
- Settings live in `%APPDATA%\say4win\parametres.json` and are reloaded on change (hotkey
  included); invalid fields fall back to defaults without refusing to start. Default
  languages and voices: `fr-FR-DeniseNeural`, `en-US-AriaNeural`, `ar-TN-ReemNeural`.
- "Start with Windows" uses `HKCU\...\CurrentVersion\Run` and the menu reflects the real
  registry state. Install is per user, without admin rights (Inno Setup, FR/EN).
- Package with **PyInstaller in folder mode, not one-file**: `edge-tts` and `pystray` are
  LGPL-3.0 and must stay replaceable next to the MIT code.
- Windows 11 only (Intel/AMD x64 and ARM64); no macOS/Linux compatibility to preserve.
- The CI builds one app and installer per architecture (`construction` matrix: `windows-latest`
  and `windows-11-arm`, native Python each) and a single Release (`publication` job). The x64
  installer name `say4win-X.Y.Z-setup.exe` must never change or gain an ARM sibling that also
  ends in `-setup.exe`: 0.1.0 to 0.1.2 pick the first asset with that suffix. ARM is
  `say4win-X.Y.Z-setup-arm64.exe`; naming lives in `mises_a_jour.nom_installateur`.
- Default test suite needs neither network nor sound card: `edge-tts` and audio output are
  replaced by test doubles. Real Win32 tests carry the `windows` marker; tests calling the
  Microsoft service carry `reseau` and are excluded by default.
