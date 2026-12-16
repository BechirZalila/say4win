# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project state

say4win is a Windows 11 tray app that reads the selected text aloud on a global shortcut
(default Ctrl+Alt+Space, press again to stop), like macOS "Speak selection". It detects the
language sentence by sentence and switches voice between languages, using the online
Microsoft Edge TTS service through the `edge-tts` library.

The repository is still in the **design phase**: there is no code, build, lint or test
tooling yet. `CONCEPTION.md` (in French) is the validated design for version 1 and the
source of truth. Read it before writing code, follow its module split and implementation
steps (section 9), and update it when a design decision changes. Do not document commands
here until they exist.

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
- Windows 11 only; no macOS/Linux compatibility to preserve.
