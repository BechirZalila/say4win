# say4win

*[Version française](README.fr.md)*

Speak the selected text on Windows 11 with a global shortcut, in the spirit of the
macOS "Speak selection" feature (Option+Esc).

Select some text in any application, press **Ctrl+Alt+Space**, and say4win reads it
aloud. The language is detected sentence by sentence and the voice switches automatically
when the text moves from one language to another (French, English and Tunisian Arabic by
default). Press the shortcut again to stop.

> **Status: design phase.** No release yet. See [CONCEPTION.md](CONCEPTION.md) (in French)
> for the design of version 1.

## Privacy

say4win uses the online text-to-speech service behind Microsoft Edge's "Read aloud"
feature, through the [`edge-tts`](https://github.com/rany2/edge-tts) library. **The text
you ask it to read is sent to Microsoft.** This service is not a documented public API and
may change or stop working without notice. Do not use say4win on text you are not allowed
to share.

## Planned features (version 1)

- Global shortcut (default Ctrl+Alt+Space), press again to stop.
- Automatic language detection and voice switching for multilingual text.
- Choice of languages and of one voice per language.
- Tray icon with voices, languages, speech rate and "start with Windows".
- Interface in English and French.
- Per-user installer, no administrator rights needed.

## License

[MIT](LICENSE). Third-party libraries keep their own licenses.
