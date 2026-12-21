# Skycrome 3.0.1

## Avvio in Pythonista 3

1. Estrai lo ZIP in File e copia la cartella **Skycrome_3_0_1** completa nei documenti di Pythonista. Tieni affiancate le sottocartelle `cielo` e `mobile-app`. La sola copia di `main.py` è insufficiente.
2. In Pythonista apri **mobile-app → main.py** e premi ▶. La prima schermata mostra NGC 2174, la nebulosa Testa di Scimmia. L’immagine è inclusa nel pacchetto e indicata come esempio. Puoi regolarla ed esportarla.
3. Tocca **Apri → File** per TIFF, FITS o altri file. Per il rullino scegli **Apri → Foto**. Il caricamento da Foto comincia solo quando la pagina riceve il file scelto. Se la libreria si richiude senza consegnare una foto, puoi riprovare o chiudere il pannello Apri. Controlla il formato rilevato dopo l’importazione da Foto perché il sistema potrebbe convertire il file.
4. Per tornare ai dialoghi tradizionali chiudi prima la nuova vista, poi esegui **Skycrome_v2_5_0.py** dalla cartella principale. Archivi e preset restano condivisi. Evita due istanze simultanee sullo stesso diario.

Su computer avvia `python3 mobile-app/main.py` con Python 3.10 o successivo, Pillow e NumPy. In un ambiente privo di WebView l’app apre il browser locale o stampa l’indirizzo. Il programma deve restare attivo. L’apertura diretta di `index.html` dal file system non avvia il motore.

## Se il selettore si chiude da solo

Con **Apri → Foto**, Skycrome aspetta la consegna del file prima di occupare il motore. Se esci dalla libreria senza scegliere, resta il pannello **Apri**. Puoi chiuderlo con la X in alto a destra.

Se la tua versione di Pythonista non mostra la libreria, scorri **Apri** fino ad **Altri metodi di apertura → Foto con Pythonista**. Se questo selettore o il pannello nativo File sparisce e vedi ancora il caricamento, premi **× Annulla**. Il pulsante chiude il messaggio subito e interrompe l’attesa. Se l’app aveva già completato lo sviluppo della nuova foto, vedrai quella revisione. In caso contrario conservi la foto precedente e le sue regolazioni.

Quando Pythonista lascia un pannello in sospeso, Skycrome evita di aprire altri pannelli nativi fino al suo ritorno. Per continuare puoi usare **Foto** oppure **File dalla pagina**. Il salvataggio in archivio resta disponibile. Il comando Annulla non forza la chiusura di una finestra di sistema visibile. Se il pannello è ancora sullo schermo usa il suo comando di annullamento.

## Una prova di un minuto

1. Sull’esempio trascina **Luce → Toni → Gamma** da 1,00 a 1,12. Rilascia e cambia ancora il valore mentre leggi lo stato nella barra in basso. Puoi anche toccare la cifra, scrivere il valore e confermare.
2. Premi il simbolo del confronto vicino al nome della nebulosa. Trascina il divisore per vedere l’originale a sinistra. Su ingressi lineari la vista di partenza riceve una curva globale per rendere leggibile il segnale.
3. Scegli **Diffuso**, **Stelle** e **Finale**. Per attenuare le stelle agisci su **Stelle → Profilo → Diametro**, poi su **Luminosità**. Per un fondo meno levigato riduci **Dettagli → Rumore → Dosaggio** e controlla i veli ai bordi.
4. Tocca **Adatta** per passare alla scala 1 a 1 in pixel CSS. Puoi ingrandire anche con due dita o un doppio tocco. A confronto spento sposta la foto trascinandola. Il pulsante con i quattro angoli nasconde le regolazioni e le ripristina al tocco successivo.
5. Quando lo stato indica **Sviluppo completato**, controlla rumore, diametro stellare e aloni a piena scala. Per salvare scegli **Esporta → Salva in archivio**.

## Cosa vedi mentre regoli

Durante il gesto la dicitura **Anteprima rapida** identifica una simulazione locale ridotta. Tiene conto dei livelli già calcolati e delle differenze fra i parametri. La simulazione di deconvoluzione, rumore, separazione stellare e correzione del gradiente può differire visibilmente dal risultato preciso. La vista del livello isolato risponde alle regolazioni che agiscono su quel livello. L’istogramma RGB, presente sugli schermi più grandi, campiona l’ultima immagine confermata.

Dopo il rilascio l’app aspetta 220 ms per raggruppare modifiche ravvicinate, quindi ricalcola dalla sorgente con il motore 2.5.0. Una modifica più recente ha precedenza su quelle rimaste in coda. Il risultato di una vecchia richiesta non sostituisce la tua regolazione. Durante questo calcolo puoi continuare a lavorare. Una lettura, un salvataggio o un selettore nativo possono invece sospendere le regolazioni. Il pulsante **Esporta** usa sempre la ricetta corrente e attende il calcolo necessario. Il file esportato non passa dal canvas di anteprima.

## Campo, profili e regolazioni

L’analisi parte a ogni apertura. Il catalogo locale prova a riconoscere il campo e il motore stima se l’immagine è lineare o già sviluppata e se è un mosaico. Se il riconoscimento fallisce, puoi continuare. **Mappa** è attiva solo quando la soluzione locale è valida.

| Comando | Uso |
| --- | --- |
| Nome del campo o icona informazioni | Leggi scala, stelle abbinate e motivazione del profilo. Correggi le stime se conosci la sorgente. Ricalcola in automatico riparte dai valori suggeriti. |
| Profilo con bacchetta | Scegli uno sviluppo completo o un modulo singolo fra quelli compatibili. Il cambio reimposta le regolazioni e può essere annullato. |
| Segnalibro | Salva, applica, sostituisci o elimina preset. Gli esempi Cono, Medusa, M33 e Orione sono scelte manuali di regolazione. |
| Frecce | Annulla o ripeti una modifica. La cronologia conserva al massimo 45 passaggi per foto. La freccia circolare ripristina il profilo attivo. |
| Luce | Livelli, gamma, contrasto, segnale debole, fondo, gradiente e fusione |
| Colore | Saturazione, vividezza, temperatura, tinta, bande cromatiche e bilanciamento sulle stelle |
| Stelle | Profilo, riduzione, separazione, aloni, cromia e spike facoltativi |
| Dettagli | Rumore, protezione del segnale debole, deconvoluzione, nitidezza su più scale |
| Curve | Finale, diffuso o stelle. Scegli RGB o un canale, trascina i nodi oppure scrivi le ordinate. |
| Menu ••• | Archivio, modalità notte, diagnostica e guida. Il filtro rosso cambia solo lo schermo. |

Per iniziare un’altra foto premi **Apri**. Esporta la resa e salva il preset prima di cambiare sorgente se ti servono entrambi. L’archivio conserva i prodotti già scritti. Per rielaborare dal segnale originale riapri lo stack e richiama il preset.

## Memoria e salvataggio

Il limite iniziale di 2048 px sul lato lungo è lo stesso del percorso mobile classico. Se hai poca memoria, seleziona **1280 px** in Apri prima di caricare la foto. Anche l’uscita avrà quel limite. Cambiare il limite non modifica la foto già aperta. Per confrontare due versioni parti dallo stesso file e usa uguali dimensioni, ricetta e decoder.

Il PNG finale e il rapporto di elaborazione sono sempre salvati. Sono opzionali i livelli separati, il confronto e, quando disponibili, mappa, PNG a 16 bit o master FITS lineare. La somma dei livelli diffuso e stellare esportati ricostruisce il finale RGB a 8 bit. Il master lineare precede le correzioni di visualizzazione. La versione 2.5.0 nei dati del motore è intenzionale.

Dalla conferma di esportazione o dall’archivio seleziona i prodotti per File, Foto o Condividi in Pythonista. Foto accetta i PNG. Condividi raggruppa più file in uno ZIP. Nel browser tocca il nome per scaricarlo.

Il diario si apre toccando la barra di stato. Mostra la memoria residente del processo e il picco storico separatamente, con “n.d.” dove la misura non è disponibile. Per la scelta nativa distingue la durata del pannello dal tempo di elaborazione. Per Foto e File dalla pagina le misure del motore cominciano a trasferimento concluso. Puoi copiarlo o salvarlo in File da Pythonista. La posizione effettiva compare nel pannello. Normalmente è `~/Documents/Skycrome/diagnostica.log`. Se era attivo l’archivio storico `DwarfMini`, l’app può riutilizzarlo sul posto. Nessuna migrazione automatica.

Per ridurre la pressione sulla memoria, al cambio foto il motore può appoggiare la sorgente corrente in un file temporaneo privato. Il file mantiene i valori a virgola mobile esatti e si libera quando la vecchia sorgente viene rilasciata. Se la scrittura non riesce, il motore conserva la sorgente in memoria.

## Dati e connessioni

La pagina e il server comunicano su 127.0.0.1. Ogni avvio usa un indirizzo di sessione privato. Per le aperture dal browser il limite di invio locale è 300 MiB. Il riconoscimento di default avviene sul dispositivo. **Mappa online facoltativa** contatta Astrometry.net solo con chiave e consenso esplicito, inviando dimensioni e fino a 350 posizioni stellari. Il file fotografico resta locale. Un trasferimento di dati già iniziato, un’esportazione o una richiesta esterna possono ritardare la chiusura.

Il pacchetto contiene un esempio derivato dalla foto del progetto. Tienilo presente prima di ridistribuirlo. I test su computer, le misure e i limiti sono riportati in `Skycrome_3_0_1_Verifica.md`.
