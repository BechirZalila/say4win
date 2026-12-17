# AGENTS.md

say4win is a Windows 11 (x64 and ARM64) tray app (Python 3.12) that reads selected text aloud via a global
shortcut, using Microsoft Edge TTS (`edge-tts`) and sentence-by-sentence language detection
(`lingua`). Identifiers, comments, docs and tests are in French; commit messages are in
English; the UI is bilingual FR/EN through `t("key")`. `CONCEPTION.md` (design) is the source
of truth; `README.md` (EN) and `README.fr.md` must stay in step.

## Start of every session

Follow "Reprendre le travail" in `PLAN.md`:

1. Read "État courant" and the latest journal entry in `PLAN.md`.
2. `git status` and `git log --oneline -5`: tree must be clean and match `origin/main`.
3. Run the default test suite (must pass).
4. Skim "Trouvailles par domaine" in `JOURNAL_DE_BORD.md` for known pitfalls.

## Mandatory working rules (from the user)

- **One step at a time.** Never start work without explicit user go-ahead; a go-ahead covers
  one step only. Stop and ask when the step is done.
- Every feature needs at least one test; every bug fix starts with a failing test that
  reproduces it. The full default suite must pass before any commit.
- End of step: tick boxes, update "État courant" and add a `PLAN.md` journal entry, then commit
  and push in the same commit. **No tag or release without explicit approval**; a tag
  `vX.Y.Z` must match `src/say4win/__init__.py` `__version__` (CI enforces it).
- Any deviation from `CONCEPTION.md` must be agreed with the user first, then recorded in both
  `CONCEPTION.md` and `PLAN.md`.
- `JOURNAL_DE_BORD.md` records every non-obvious problem as soon as it is solved: continuous
  `#N` numbering, real time from `Get-Date -Format "yyyy-MM-dd HH:mm"`, exact error, cause marked
  *certaine*/*probable*, discarded leads, resolution, "À retenir"; update "Synthèse" and
  "Trouvailles par domaine"; never rewrite past entries; no em/en dashes (`-` or `--` only).
  Commit it with the work it documents. Mention new entries in the final answer.
- `CLAUDE.md` holds the same rules and detailed commands; keep it in sync when project setup
  changes.

## Commands

Python 3.12 is installed at `C:\Program Files\Python312`; always use `.venv\`:

```powershell
.venv\Scripts\python -m pytest                                  # default: no network, no sound card
.venv\Scripts\python -m pytest tests/test_main.py::test_name    # single test
.venv\Scripts\python -m pytest -m reseau                        # Microsoft TTS (excluded by default)
.venv\Scripts\python -m pytest -m empaquetage                   # needs dist\say4win built
.venv\Scripts\python -m pytest -m installateur                  # real install/uninstall, CI in practice
.venv\Scripts\ruff check .
.venv\Scripts\ruff format --check .
.venv\Scripts\python -m say4win --version
.venv\Scripts\python -m say4win --diagnostic
.venv\Scripts\python -m say4win --dire "texte"                  # demo read, no settings file
```

- CI (`windows-latest`) runs ruff check, ruff format --check, then default pytest. `addopts`
  excludes `reseau`, `empaquetage` and `installateur`; a later `-m` overrides it. `windows`
  tests run locally/CI and are skipped elsewhere. `installateur` real-install tests also skip
  unless `CI` is set.
- **Never build locally or install build deps** (`pyinstaller`, `maturin`, Inno Setup, Rust).
  CI builds the app and installer. Fetch CI artifacts with
  `.venv\Scripts\python installer\recuperer.py` (or `--installateur`, add `--arm64` for the
  ARM build; quit say4win first). Installer compile is `python installer/installateur.py` (CI
  only); it builds for the architecture of the Python running it.
- CI builds Intel (`windows-latest`) and ARM64 (`windows-11-arm`) in a matrix, then one
  `publication` job makes the Release. Keep the x64 installer name `say4win-X.Y.Z-setup.exe`:
  0.1.0 to 0.1.2 pick the first asset ending in `-setup.exe`, so the ARM one is
  `...-setup-arm64.exe` (names come from `mises_a_jour.nom_installateur`).
- In an OpenCode session `OpenClipboard` is always denied: the 9 tests in
  `tests/test_selection.py` error locally (logbook #32). Run
  `pytest --deselect tests/test_selection.py` and rely on CI for that file.
- Update testing can point at a fake release with `SAY4WIN_URL_MISES_A_JOUR`.

## Architecture and entrypoints

- `src/say4win/__main__.py`: CLI/entry point; no args starts the tray app (`application.executer`).
- Three threads: Win32 message loop for the hotkey (`hotkey.py`), `pystray` tray (`tray.py`,
  menu model in `menu.py`), and an asyncio thread (`BoucleDeFond` in `application.py`) for
  synthesis/playback. They communicate via `asyncio.run_coroutine_threadsafe`.
- Pipeline: selection capture through clipboard (`selection.py`) -> sentence split/language
  detection/segment grouping (`langues.py`) -> `edge-tts` synthesis, max 2 segments ahead
  (`synthese.py`) -> MP3 decode and playback (`lecture.py`, miniaudio) with optional Tk panel
  (`panneau.py`, its own thread).
- `application.py` wires everything: `Bascule` (shortcut toggles read/stop), `Rechargeur`
  (hot-reload settings, hotkey changes), `Controleur` (menu actions/state). Settings live in
  `%APPDATA%\say4win\parametres.json`; logs in `%LOCALAPPDATA%\say4win\logs\`.
- Defaults: `alt+esc`, languages `fr/en/ar`, voices `fr-FR-DeniseNeural`,
  `en-US-AriaNeural`, `ar-TN-ReemNeural`. Do not reject voices absent from
  `edge_tts.list_voices()`: that catalog is incomplete and Denise/Henri still synthesize.
- `installer/` contains PyInstaller spec/build (`construire.py`), Inno Setup script
  `say4win.iss` (UTF-8 with BOM, CRLF) and `installateur.py`; `installer/signpath/` is the
  prepared SignPath application.

## Constraints easy to break

- **Never log the text being read**, only its length and detected languages. A test checks
  log files for leaks (`journaux.py`).
- **No hard-coded UI strings**: add keys to both `src/say4win/i18n/fr.json` and `en.json`,
  use `t()`. A test scans raw source for `t("key"` tokens, including comments/docstrings, and
  checks every used key exists; don't write `t("...")` in prose/docstrings.
- Selection capture goes through the clipboard: wait for modifier release, send neutral key
  `vkE8` while Alt is held, use Ctrl+Shift+C in terminals, wait for clipboard text (not just
  sequence number) and stability, then restore previous content. Clipboard access must retry
  (another app can hold it open).
- `pystray` inspects action `co_argcount`: menu callbacks use the 2-arg wrapper in `tray.py`.
- Tk panel must be created/used/destroyed in its own thread (otherwise `Tcl_AsyncDelete`);
  show it with `WS_EX_NOACTIVATE`/`SWP_NOACTIVATE` to avoid stealing focus.
- Tests replace `edge-tts` and audio output with fakes; playback tests use miniaudio's NULL
  backend. Don't make the default suite depend on network or a sound card.
- Dev-shell caveat: Claude Code-style tools may see a virtualized `%APPDATA%`/`HKCU`; run the
  real app in the user's own terminal to check settings, registry or tray behavior
  (`JOURNAL_DE_BORD.md` #14).
