# Skycrome in English and Italian

## Change the language

Open **… → Language** in the editor and select **English** or **Italiano**. In the classic Pythonista script choose **Language / Lingua** on the first screen. The illustrated 3.1.3 guide shows the Italian controls. You can switch to Italian to follow a lesson and switch back without reopening your photo.

Skycrome stores a short language code in `language.txt` in the local archive. Editors using the same archive share this preference. On first use the web editor reads the browser’s preferred languages and classic uses the system locale. English is the fallback. No online translation service is required.

| English | Italiano |
|---|---|
| Open → Files or Photos | Apri → File o Foto |
| Light → Tones → Gamma | Luce → Toni → Gamma |
| Stars → Profile → Diameter | Stelle → Profilo → Diametro |
| Final / Diffuse / Stars | Finale / Diffuso / Stelle |
| Export → Original TIFF resolution | Esporta → Risoluzione del TIFF originale |
| Export → Save to Files | Esporta → Salva in File |
| Export → Save PNG to Photos | Esporta → Salva PNG in Foto |
| Keep a copy in the archive | Conserva una copia in archivio |
| Export → Save to archive | Esporta → Salva in archivio |

## Cambiare lingua

Nell’editor apri **… → Lingua** e scegli **Italiano** o **English**. Puoi cambiare lingua mentre lavori, mantenendo la foto e le regolazioni. Nell’interfaccia classica usa **Lingua / Language** nella schermata iniziale. La scelta vale anche al prossimo avvio e per le altre interfacce che usano lo stesso archivio.

## Desktop and automation

For one session or one command, pass `--lang en` or `--lang it`. This overrides any saved preference for the run. The optional `SKYCROME_LANG` environment variable sets the initial language when there is no saved preference.

```sh
python mobile-app/main.py --lang en
python Sviluppa.py --lang it --help
python Sviluppa.py examples/M33/input.jpg build/galaxy --lang en --profile galaxy
```

Profile and module identifiers, JSON keys, preset names and filenames stay the same across languages. Both English and Italian command options work in either language. Captions in comparisons and map annotations follow the active language. Photo pixels and layer values are independent of the language. The exported diagnostic log retains its original entries for support. System dialogs and messages from other software can use the device language.

## Add another language

1. Create a UTF-8 module such as `cielo/locales/fr.py`. Use the source strings from the existing English dictionaries as keys. Preserve punctuation, Unicode characters, line breaks and placeholders. Named placeholders can change position. Keep the order and format of positional placeholders.
2. Import your dictionary at the top of `cielo/i18n.py`, for example `from cielo.locales.fr import FR`. Register `'fr': ('Français', FR)` in `_LANGUAGES`. Use a lowercase base language code and the native name. Missing entries inherit English. The same registry supplies both menus and the command-line choices.
3. Add `cielo/locales/fr.py` to `tools/ios-files.txt`. Rebuild the standalone script with `python tools/build.py` and the ZIP with `python tools/build_ios.py`. The web host delivers the same dictionaries through the local session’s `i18n.js` route.
4. Run `python -m unittest tests.test_i18n` to check placeholders, labels, fallback and preferences. Add representative browser checks for your language and run the [complete checks](https://github.com/popoloni/skycrome/blob/main/BUILDING.md). Check long labels, decimals and the map on a narrow phone.

A minimal catalogue looks like this.

```python
FR = {
    'Apri': 'Ouvrir',
    'Lingua': 'Langue',
    'Salvato in {folder}': 'Enregistré dans {folder}',
}
```

When adding a control, translate the label at display time with `tr` and keep its existing machine identifier. Use `data-tr` for static HTML labels. Use an explicit template with opaque values for file paths or user input. Engine messages that arrive already formatted can use named templates. Only fields listed in `NESTED_UI_FIELDS` contain further translatable text.
