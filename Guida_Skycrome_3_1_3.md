# Skycrome 3.1.3

## Avvio in Pythonista 3

1. Estrai lo ZIP in File e copia la cartella **Skycrome_3_1_3** completa nei documenti di Pythonista. Tieni insieme `cielo`, `mobile-app`, `cataloghi` e gli altri file. Se usi iCloud, attendi che il download sia completo.
2. In Pythonista apri **mobile-app → main.py** e premi ▶. La prima schermata mostra NGC 2174, la nebulosa Testa di Scimmia. L’immagine è inclusa nel pacchetto e indicata come esempio. Puoi regolarla ed esportarla.
3. Se i pulsanti sono in inglese, apri **… → Language** e scegli **Italiano**. Per tornare all’inglese scegli **… → Lingua → English**. La foto e le regolazioni restano aperte. La preferenza vale anche al prossimo avvio e per l’interfaccia classica se usa lo stesso archivio.
4. Tocca **Apri → File** per TIFF, FITS o altri file. Per il rullino scegli **Apri → Foto**. Il caricamento da Foto comincia solo quando la pagina riceve il file scelto. Se la libreria si richiude senza consegnare una foto, puoi riprovare o chiudere il pannello Apri. Controlla il formato rilevato dopo l’importazione da Foto perché il sistema potrebbe convertire il file.
5. Per tornare ai dialoghi tradizionali chiudi prima la nuova vista, poi esegui **Skycrome_v2_5_0.py** dalla cartella principale. Puoi scegliere la lingua nella schermata iniziale con **Lingua / Language**. Archivio e preset restano condivisi. Evita due istanze simultanee sullo stesso diario.

Su computer avvia `python3 mobile-app/main.py` con Python 3.10 o successivo, Pillow e NumPy. In un ambiente privo di WebView l’app apre il browser locale o stampa l’indirizzo. Il programma deve restare attivo. L’apertura diretta di `index.html` dal file system non avvia il motore.

## Se il selettore si chiude da solo

Con **Apri → Foto**, Skycrome aspetta la consegna del file prima di occupare il motore. Se esci dalla libreria senza scegliere, resta il pannello **Apri**. Puoi chiuderlo con la X in alto a destra.

Se la tua versione di Pythonista non mostra la libreria, scorri **Apri** fino ad **Altri metodi di apertura → Foto con Pythonista**. Se questo selettore o il pannello nativo File sparisce e vedi ancora il caricamento, premi **Annulla**. Il pulsante chiude il messaggio subito e interrompe l’attesa. Se l’app aveva già completato lo sviluppo della nuova foto, vedrai quella revisione. In caso contrario conservi la foto precedente e le sue regolazioni.

Quando Pythonista lascia un pannello in sospeso, Skycrome evita di aprire altri pannelli nativi fino al suo ritorno. Per continuare puoi usare **Foto** oppure **File dalla pagina**. Il salvataggio in archivio resta disponibile. Il comando Annulla non forza la chiusura di una finestra di sistema visibile. Se il pannello è ancora sullo schermo usa il suo comando di annullamento.

## Una prova di un minuto

1. Sull’esempio trascina **Luce → Toni → Gamma** da 1,00 a 1,12. Rilascia e cambia ancora il valore mentre leggi lo stato nella barra in basso. Puoi anche toccare la cifra, scrivere il valore e confermare.
2. Premi il simbolo del confronto vicino al nome della nebulosa. Trascina il divisore per vedere l’originale a sinistra. Su ingressi lineari la vista di partenza riceve una curva globale per rendere leggibile il segnale.
3. Scegli **Diffuso**, **Stelle** e **Finale**. Per attenuare le stelle agisci su **Stelle → Profilo → Diametro**, poi su **Luminosità**. Per un fondo meno levigato riduci **Dettagli → Rumore → Dosaggio** e controlla i veli ai bordi.
4. Tocca **Adatta** per esaminare i pixel dell’anteprima di lavoro alla scala 1 a 1. Per i grandi TIFF il controllo finale dei dettagli si fa sul PNG esportato. Puoi ingrandire anche con due dita o un doppio tocco. A confronto spento sposta la foto trascinandola. Il pulsante con i quattro angoli nasconde le regolazioni e le ripristina al tocco successivo.
5. Quando lo stato indica **Sviluppo completato**, controlla rumore, diametro stellare e aloni a piena scala. Tocca **Esporta → Salva in File** e scegli la cartella di destinazione. Se usi il browser scegli **Prepara download**, poi tocca il nome del PNG.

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
| Menu ••• | Lingua, archivio, modalità notte, diagnostica e guida rapida. Il filtro rosso cambia solo lo schermo. |

Prima di cambiare foto, esporta il risultato. Per riutilizzare le impostazioni tocca il segnalibro e scegli **Salva regolazioni attuali**. L’archivio conserva i prodotti già scritti. Per rielaborare dal segnale originale riapri lo stack e richiama il preset.

## Dal TIFF al PNG a risoluzione originale

1. In **Apri**, scegli il **Lato massimo dell’anteprima di lavoro**. Con **2048 px · Più dettaglio** puoi valutare meglio le stelle e le strutture fini. Con **1280 px · Meno memoria** riduci il carico durante le regolazioni. Il limite si applica alla prossima apertura e può influire sull’analisi del campo e sulla resa.
2. Scegli **File** e apri il TIFF originale a 16 bit. Se Skycrome lo riduce per lavorare, sotto la foto vedrai **Anteprima** con le dimensioni di lavoro. Per tutta la sessione con quella foto, l’app conserva una copia temporanea del TIFF. Lascia spazio libero per la copia e per i PNG che vuoi produrre.
3. Tocca **Esporta**. La voce **Risoluzione del TIFF originale** è già attiva per i TIFF a 16 bit compatibili che superano le dimensioni di lavoro. Leggi la misura accanto a **PNG finale**. Per esempio, un mosaico da 2880 × 8640 px può avere un’anteprima da 683 × 2048 px e mantenere tutti i 2880 × 8640 px nel file finale.
4. Per ottenere una copia più piccola, disattiva **Risoluzione del TIFF originale** e verifica la nuova misura. La scelta vale per i PNG finali e per i due livelli separati. Mappe e confronto si basano sempre sull’anteprima di lavoro.
5. Seleziona i prodotti e la destinazione. Durante l’esportazione a risoluzione originale Skycrome rilegge il TIFF a strisce, applica la regolazione globale e ricava i dettagli fini dai pixel originali. Attendi il completamento. Puoi interrompere il calcolo finché compare **Annulla**. Una volta aperta la destinazione usa i comandi di iOS.

**Dimensioni e profondità di colore sono indipendenti.** Il PNG finale è RGB a 8 bit per canale. **PNG a 16 bit**, selezionato inizialmente per un TIFF a 16 bit, aggiunge una seconda immagine con più livelli tonali per ulteriori ritocchi. Per conservare esattamente il file a 16 bit usa **Salva in File**. Il PNG sviluppato è già elaborato. Conserva lo stack originale a parte.

Se la voce della risoluzione manca, verifica il formato e le dimensioni. Un’immagine che rientra nel limite di lavoro è già a grandezza originale. Per un grande TIFF passato da Foto, riprova con **Apri → File**. Lo sviluppo a risoluzione originale richiede un TIFF classico non compresso, a strisce, RGB con canali intercalati o in scala di grigi, a 16 bit interi senza segno e senza canale alfa. I limiti sono 24 000 px per lato e 70 milioni di pixel complessivi. Per gli altri formati il PNG finale usa le dimensioni di lavoro.

## Come controllare le stelle e gli aloni

Nella versione 3.1.3, l’esportazione a risoluzione originale riduce il bordo luminoso che può formarsi attorno alle stelle quando il motore recupera il profilo più stretto del TIFF. Nei campi lineari cerca anche gli anelli residui attorno alle stelle immerse nella nebulosità. La correzione è automatica. Un alone ampio o un velo di nebulosità possono essere già presenti nella ripresa.

1. Esporta il PNG e aprilo al 100%. Controlla una stella sul fondo scuro, una nella nebulosa e una coppia ravvicinata. Per confrontare due esportazioni usa lo stesso ingrandimento, lo stesso limite di lavoro e la stessa sorgente.
2. Se una stella ha un alone evidente, torna a **Stelle → Profilo → Riduci aloni** e aumenta poco alla volta. Se le stelle più tenui si perdono, alza **Stelle deboli**. Alterna **Diffuso**, **Stelle** e **Finale** per capire in quale livello compare l’effetto.
3. Se compaiono anelli dopo aver aumentato la nitidezza, controlla **Dettagli → Deconvoluzione → Anti anelli** quando disponibile. Confronta il risultato anche con una deconvoluzione più leggera. Esporta di nuovo per valutare i dettagli nativi.

## Esportazione e archivio

Puoi inviare i prodotti direttamente da **Esporta**. La casella **Conserva una copia in archivio** è disattivata all’apertura del pannello. Attivala se desideri ritrovare in Skycrome anche il rapporto e i file generati. Per consultarli scegli **… → Archivio** o **Apri → Archivio**.

| Comando | Risultato |
| --- | --- |
| Salva in File | Invia il PNG finale e i prodotti aggiuntivi selezionati alla destinazione scelta in iOS. |
| Salva PNG in Foto | Aggiunge i PNG selezionati alla libreria. Consenti a Pythonista di aggiungere foto se il sistema lo chiede. Per il master FITS usa File. |
| Condividi | Apre il pannello di condivisione di iOS. Se ci sono più file, li riunisce in uno ZIP. |
| Scegli singoli file | Prepara l’elenco, compresi i rapporti JSON. Seleziona solo ciò che ti serve e scegli la destinazione. |
| Salva in archivio | Conserva i prodotti e il rapporto in Skycrome. Puoi esportarli anche in seguito. |
| Prepara download | Nel browser, tocca i nomi dei file da scaricare. Salva i file temporanei prima di chiudere la sessione o preparare una nuova esportazione. |

Per salvare **solo il PNG finale** da un TIFF, deseleziona **PNG a 16 bit** e gli altri file aggiuntivi. Per salvare **solo il PNG a 16 bit**, attiva la voce corrispondente e tocca **Scegli singoli file**. Deseleziona il file che termina in `_finale.png`, seleziona quello che termina in `_sviluppo_16bit.png` e premi **Salva in File**.

**Diffuso e solo stelle** genera due PNG a 8 bit. Sommando i valori RGB di `_senza_stelle.png` e `_stelle_ridotte.png` si ricostruisce il finale a 8 bit. Puoi aggiungere il confronto, la mappa locale se il campo è stato riconosciuto e, per un FITS lineare, il **Master FITS** prima delle correzioni di visualizzazione. I trasferimenti diretti escludono i rapporti JSON. Per consultare i parametri cerca `elaborazione.json` nell’elenco dei singoli file o nell’archivio.

## Memoria e diagnostica

Tocca la barra di stato o scegli **… → Diagnostica**. Il diario distingue la memoria residente attuale dal picco storico e riporta “n.d.” dove la misura non è disponibile. Per i selettori nativi distingue il tempo di scelta dal tempo di elaborazione. Per Foto e File dalla pagina le misure del motore cominciano a trasferimento concluso. Con un grande TIFF, cerca la riga **TIFF** per confrontare le dimensioni originali con quelle dell’anteprima.

Puoi copiare il diario o salvarlo in File da Pythonista. La posizione effettiva compare nel pannello. Normalmente è `~/Documents/Skycrome/diagnostica.log`. Se era attivo l’archivio storico `DwarfMini`, l’app può riutilizzarlo sul posto. L’indicazione **motore 2.5.0** è corretta anche con l’editor 3.1.3.

Se la memoria scarseggia, salva il preset, riapri la sorgente a **1280 px** ed esporta solo i file necessari. Se Skycrome segnala che il TIFF originale non è più disponibile, controlla lo spazio libero e riapri il file da **File**. Le copie temporanee servono alla sessione corrente. Mantieni l’originale nella tua cartella.

## Dati e connessioni

La pagina e il server comunicano su 127.0.0.1. Ogni avvio usa un indirizzo di sessione privato. Per le aperture dalla pagina il limite di invio locale è 300 MiB. Il riconoscimento iniziale avviene sul dispositivo. **Mappa online facoltativa** contatta Astrometry.net solo con chiave e consenso esplicito, inviando dimensioni e fino a 350 posizioni stellari. Il file fotografico resta locale. Un trasferimento di dati già iniziato, un’esportazione o una richiesta esterna possono ritardare la chiusura.

Il pacchetto contiene un esempio derivato dalla foto del progetto. Tienilo presente prima di ridistribuirlo.
