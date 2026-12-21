# Verifica di Skycrome 2.5.0

[Guida](README.md) · [Controlli e intervalli](REGOLAZIONI.md) · [Confronto fotografico](esempio_250/Skycrome_Confronto_2_5_0.jpg) · [Ricette e misure](esempio_250/comparison.json)

## Risultati

- **261 test superati e uno saltato.** Nella suite principale 237 dei 238 test sono stati eseguiti con esito positivo. La prova opzionale HEIF/HEIC è stata saltata perché il codec era assente. Gli altri tre gruppi di 9, 7 e 8 test sono passati. Sono riusciti anche i controlli addizionali su FITS, TIFF, rampe e ricostruzione delle immagini.
- **Passaggio a Skycrome**. Le prove in `tests/test_archive.py` e `tests/test_legacy_presets.py` coprono cartella nuova, coesistenza dei due archivi, riapertura di una sessione precedente e lettura, modifica e rimozione dei preset. I test confrontano anche il diario con una vecchia sessione interrotta. Nei FITS il nome e la versione del programma nella scheda `CREATOR` sono l’unica differenza ammessa nel confronto dei file.
- **Continuità con Cielo DWARF 2.5.0**. Il resoconto dei 13 ingressi e il JSON dei quattro esempi, che include 24 impronte RGB, coincidono byte per byte con quelli della distribuzione precedente. La tavola fotografica ora riporta Skycrome. I riferimenti storici nei sorgenti di confronto, nelle immagini e nei resoconti precedenti alla 2.5.0 conservano il nome originale.
- **13 ingressi verificati nel flusso guidato.** Quattro TIFF Vaonis, cinque stack DWARF e quattro ulteriori immagini. Le impostazioni automatiche hanno prodotto gli stessi pixel della 2.4.5 su tutte le prove per finale, diffuso, stelle e confronto. Verificata anche l’uguaglianza dei PNG di sviluppo a 16 bit quando richiesti. Per i due campi con Emissione adattiva è stata ripetuta anche la scelta manuale del profilo storico Nebulosa intensa. Un ingresso rimane senza identificazione e riceve il profilo Delicato.
- **Quattro esempi nel file unico.** Per ciascuno, il flusso File → Automatico → Preset personali → Esempi 2.5.0 → salvataggio ha riprodotto i tre raster completi della variante personalizzata, controllati attraverso hash dei pixel PNG decodificati. Le prove hanno usato i selettori Pythonista simulati, il lettore reale e il risolutore locale. La ricetta della tavola è stata anche salvata e riaperta con il gestore dei preset.
- **Controlli combinati su NGC 2174.** Due combinazioni ai limiti degli intervalli, preservando la visibilità dei livelli nel caso basso, hanno prodotto campioni finiti, originale invariato e somma RGB esatta. La prova controlla la stabilità numerica, senza giudicare la resa estetica degli estremi.
- **Interazione e formati.** Controllati cursori, bozze, ritorno ai livelli, annullamento, ripristino, valori non validi, gestione dei preset, alternativa numerica, campo intero e dettaglio. Verificata l’indipendenza del master FITS dalle modifiche di sola visualizzazione. La selezione di un nuovo file e il recupero del diario restano coperti dai test.

## Come leggere la tavola

Le colonne mostrano il profilo suggerito dalla 2.5.0 e lo stesso profilo con le regolazioni indicate in `comparison.json`. Le immagini a destra sono esempi facoltativi. Ogni foto è stata sviluppata per intero prima del ritaglio. I ritagli della singola riga hanno coordinate e scala identiche. Le didascalie riportano solo due delle regolazioni attive. Il JPEG di confronto è compresso. I controlli di uguaglianza usano i dati di immagine prima della codifica JPEG.

| Campo | Dimensioni di lavoro | Profilo | Variazione dei valori RGB sommati sul livello stelle del ritaglio |
| --- | --- | --- | --- |
| NGC 2264 | 1536 × 864 | Emissione adattiva | −22,68% |
| IC 443 | 1536 × 864 | Emissione adattiva | −29,44% |
| M33 | 1920 × 1080 | Galassia / equilibrato | −26,33% |
| M42 | 976 × 2048 | Campo automatico | −19,02% |

Queste percentuali misurano il peso visivo del livello stelle in ciascun ritaglio sulla scala RGB di visualizzazione. Il numero di sorgenti rilevate resta identico fra le colonne di ogni coppia. La misura non quantifica il flusso fisico né garantisce che ogni singola stella sia altrettanto visibile.

**Limiti della verifica.** Prove eseguite su computer con Python 3.12.16, NumPy 2.3.5 e Pillow 13.0.0. Il file singolo supera il controllo di sintassi per Python 3.10 e coincide con la ricostruzione dai moduli. La memoria, la velocità, le finestre native e le versioni delle librerie presenti sul dispositivo richiedono una prova diretta su Pythonista. Il TIFF di Orione ha seguito il percorso mobile con lato lungo di 2048 pixel. Le anteprime hanno precisione inferiore ai prodotti finali. Su M33 il colore della grana residua risulta più evidente e sul Cono la schiarita fa emergere anche parte della trama del fondo.

## Ripetere le prove su computer

La suite di base usa soltanto dati inclusi o sintetici. Il kit contiene i confronti e i resoconti. Le prove con gli originali richiedono i file fotografici corrispondenti.

```sh
python tools/build.py --check
python verifica.py
python -m tests.check_guided foto/*.webp foto/*.jpeg tiff/*.TIF --json guidata.json
python verifiche/confronto.py --foto foto --tiff tiff --uscita risultati
python verifiche/prova_esempi.py --foto foto --tiff tiff
python verifiche/prova_estremi.py "foto/stacked(2).webp"
```

La prova dei quattro esempi usa i nomi degli originali elencati in `esempio_250/comparison.json`. Per includere gli altri quattro ingressi passa anche i rispettivi percorsi a `tests.check_guided`. Cambiando versione dei codec, sistema o librerie matematiche possono cambiare gli hash. I confronti diretti con la versione precedente vengono effettuati nello stesso ambiente.

[Suite](evidenze/suite_250.txt) · [Sessioni guidate](evidenze/guidata_250.json) · [Esempi su file unico](evidenze/esempi_250.txt) · [Valori estremi](evidenze/estremi_250.txt)
