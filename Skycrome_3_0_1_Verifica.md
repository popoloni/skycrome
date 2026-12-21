# Skycrome 3.0.1 · Apertura delle foto e annullamento

**21 dicembre 2026** · Interfaccia mobile 3.0.1 · Motore e interfaccia classica 2.5.0

## Cosa succedeva

Nella 3.0.0, se la libreria si chiudeva durante lo scorrimento, il messaggio di caricamento poteva restare visibile anche dopo aver premuto la X.

In una simulazione con la 3.0.0, trattenendo il ritorno del selettore e la risposta al comando di annullamento, la X lasciava la finestra visibile. Anche dopo aver sbloccato la risposta HTTP, il selettore occupava ancora l’unico esecutore e lo sviluppo successivo rimaneva in coda. La prova riproduce il blocco dell’app. Il diario precedente non permette di stabilire perché iOS avesse chiuso il pannello.

## Cosa è cambiato

- **Apri → Foto** usa il selettore integrato nella pagina. Fino alla consegna del file il motore resta disponibile. Se la scelta viene abbandonata, puoi riprovare o chiudere Apri.
- **× Annulla** chiude il caricamento all’istante anche se la richiesta è ancora in viaggio. Ogni apertura ha un identificatore distinto. Una risposta tardiva non può annullare una foto più recente.
- **Foto con Pythonista** resta fra gli altri metodi. La scelta nativa gira separatamente. Durante l’attesa il motore verifica l’annullamento ogni 300 ms circa. Se il pannello sparisce, usa × Annulla. Il motore ignora la scelta restituita in ritardo. Se il sistema non rilascia il pannello, per il momento usa Foto o File dalla pagina. Evitiamo così di presentare contemporaneamente due finestre native.
- Il diario distingue la scelta nativa, il trasferimento, la decodifica, l’annullamento, l’esito della condivisione e il rilascio delle risorse. La copia del diario e il file scaricato contengono una sola copia dell’interruzione archiviata.
- La memoria corrente e il picco storico del processo sono distinti. La lettura corrente usa “n.d.” se non disponibile.

## Prove effettuate

Linux x86-64, Python 3.12.16, NumPy 2.3.5, Pillow 13.0.0, Chromium 151.0.7922.34. Pannelli iOS e risposte di sistema simulati. Il server, la pagina e lo sviluppo usano il codice della distribuzione.

| Controllo | Esito |
| --- | --- |
| Prove mobili Python | 66 superate, incluse la chiusura del worker con selettore sospeso e la ripresa della sorgente temporanea |
| Suite classica | 261 superate, una saltata per assenza del codec HEIF/HEIC di Pillow. Superati anche i controlli aggiuntivi di verifica.py |
| Playwright, selettore su schermo touch simulato 834 × 1194 | 9 prove superate. La X ha nascosto il messaggio in 0,8 ms in una prova con risposta HTTP sospesa. È il tempo fra evento e aggiornamento del DOM, esclusa la presentazione fisica |
| Playwright, regressione generale | 15 controlli superati, inclusi sette formati di schermo, TIFF a 16 bit, annullamento ed esportazione |
| Gamma durante un calcolo, anteprima 531 × 299 | Su 48 campioni per modalità, il 95º percentile fra evento e fotogramma successivo è stato 19,1 ms con WebGL 2 emulato e 21,0 ms con Canvas 2D |
| Parità dei PNG 3.0.0 e 3.0.1 | Impronte SHA-256 identiche per 50 immagini di dieci revisioni e 6 esportazioni, inclusa quella a 16 bit. Altri 15 controlli su viste già prodotte |

Nella prova del selettore è stato possibile annullare, modificare Gamma, completare lo sviluppo di M33, importare di nuovo M33 e ignorare il risultato del pannello precedente quando è stato rilasciato. L’importazione dalla pagina e quella con Pythonista hanno prodotto lo stesso PNG fornendo i medesimi byte. Il sistema può convertire una foto durante la selezione. Per confronti rigorosi e per TIFF o FITS, apri lo stesso originale da File.

### Ripetizione della sequenza fotografica

L’esempio iniziale è NGC 2174. Seguono il JPEG di M33 a 1290 × 1290, quattro regolazioni della fusione, il TIFF di Orione a 976 × 2048 di lavoro, il salvataggio, la condivisione simulata, l’annullamento di Foto, un nuovo sviluppo di Orione e due riaperture di M33. I campi risolti hanno 18 e 251 corrispondenze, rispettivamente. I quattro valori di opacità stellare usati nella prova sono 80, 60, 40 e 70%.

| Memoria del processo Python in MiB | 3.0.0 | 3.0.1 |
| --- | ---: | ---: |
| Picco storico della prova | 375,90 | 326,46 |
| Durante la prima riapertura di Foto dopo la condivisione | 239,64 | 235,33 |
| Durante la seconda riapertura, dopo un nuovo sviluppo di Orione | 239,64 | 258,20 |

Il picco è sceso in questa prova, mentre alla seconda riapertura la memoria residente è salita. Il risultato dipende anche dall’allocatore e dalle pagine ancora residenti. Il nuovo metodo usa, quando possibile, un file temporaneo privato per la sorgente precedente da 4 MiB in su. Una scelta annullata conserva i valori originali a piena precisione.

### Limiti e controllo sul dispositivo

Le misure Linux escludono WebView, GPU e libreria Foto del dispositivo. Restano da verificare su un iPhone o iPad fisico la presentazione e la chiusura dei pannelli, le autorizzazioni, l’eventuale conversione del file da parte di iOS e le misure di memoria Mach. La X interrompe l’attesa dell’app. Un’operazione nativa già cominciata può continuare fino alla restituzione del controllo da parte di iOS.

Per controllare il caso originale, apri una foto e poi **Apri → Foto**. Scorri e torna indietro senza selezionare. Chiudi Apri e verifica di poter modificare Gamma sulla stessa immagine. Scegli poi una seconda foto e controlla che il campo e le regolazioni siano quelli nuovi. Se usi il selettore opzionale di Pythonista e questo sparisce, premi **× Annulla** e prosegui con **Foto**. La barra di stato apre il diario.

Il repository include le prove in `mobile-tests/`. La sequenza storica completa richiede i due originali. Nel repository sono disponibili anche cinque esempi riproducibili, incluso un TIFF di Orione a risoluzione di lavoro. Le prove con selettore simulato non contattano servizi esterni.
