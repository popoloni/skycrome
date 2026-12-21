# Skycrome 2.5.0

**Su iPhone o iPad basta il file `Skycrome_v2_5_0.py`.** Aprilo in Pythonista 3 e premi ▶. Puoi tenere anche la versione precedente. Il catalogo è incorporato. Per eseguire il progetto modulare, apri `Avvia.py` tenendo accanto la cartella `cielo`.

Skycrome è il nuovo nome di Cielo DWARF. La versione 2.5.0 mantiene il motore fotografico, il catalogo e l’interfaccia classica. I nuovi master FITS riportano `Skycrome 2.5.0` nel campo `CREATOR`.

## Ritrovare il proprio archivio

- **Prima installazione**. L’app salva le sessioni, i preset e il diario in `~/Documents/Skycrome/` dentro Pythonista.
- **Aggiornamento**. Se hai già `~/Documents/DwarfMini/`, Skycrome continua a usarla sul posto, anche se hai messo il nuovo script in una cartella chiamata Skycrome. Se la cartella nuova contiene già `diagnostica.log` o la sottocartella `Preset`, ha la precedenza. Le due cartelle restano separate. Per vedere quella attiva scegli **Diagnostica → Percorso del registro**.
- **Sessioni**. Dal menu iniziale scegli **Riapri un risultato** per ritrovare le immagini salvate.
- **Preset**. Skycrome legge anche le ricette `Cielo DWARF 1`. I nuovi salvataggi e le sostituzioni confermate usano `Skycrome 1`. Se vuoi continuare a usare la vecchia app, salva la ricetta modificata con un nome diverso per conservare l’originale.

## Provare i quattro esempi

1. Scegli **File** e apri lo stack originale. Per il TIFF di Orione conserva la lettura lineare suggerita. Per le immagini già elaborate usa il tipo **Sviluppata**.
2. Scegli il profilo con la stella e **Automatico**. Controlla il risultato con **Anteprima finale**.
3. In **Verifica ed esporta → Preset personali → Esempi 2.5.0** scegli il campo e conferma con **Applica**. Per riprodurre la tavola usa gli stessi file, il profilo indicato e la risoluzione di lavoro standard.
4. Controlla **Anteprima finale** e **Esamina i livelli**. Per una variante entra in **Componi stelle e diffuso**. In **Stelle → Profilo** prova prima il diametro e poi la luminosità.
5. Con **Preset personali → Salva regolazioni attuali** puoi conservare la ricetta per un altro scatto. Per salvare l’immagine scegli una destinazione. Per conservare i due livelli attiva anche **Scegli prodotti da salvare → Salva anche i due livelli**.


| Esempio | Profilo di partenza | Cosa guardare |
| --- | --- | --- |
| NGC 2264 · Cono | Emissione adattiva | Il velo intorno al Cono e la zona più fredda in alto. Se emerge troppa grana riduci **Segnale debole**. |
| IC 443 · Medusa | Emissione adattiva | Contrasto dell’arco e profilo della stella a destra. Se compare un bordo chiaro riduci **Dettagli piccoli**. |
| M33 · Triangolo | Galassia / equilibrato | Bracci più freddi e stelle attenuate. Se emerge grana colorata abbassa **Vividezza**. |
| M42 · Orione | Campo automatico · M42, TIFF lineare | Compressione della parte luminosa e transizione al fondo. Controlla il mosaico intero oltre al ritaglio di M42. |

## Regolare il risultato

Tutte queste voci sono in **Verifica ed esporta**, anche se hai scelto **Personalizza**. L’elaborazione confermata riparte sempre dal raster originale di lavoro. I valori già applicati restano nella ricetta e vengono eseguiti una sola volta.

| Voce | Uso |
| --- | --- |
| **Componi stelle e diffuso** | In **Fusione** scegli Addizione o Scherma e dosa i due livelli. **Diffuso** regola fondo, segnale debole, alte luci e contrasto su tre scale. **Stelle** interviene sul profilo, sul colore e sugli spike facoltativi. **Colore** è dedicato al diffuso. |
| **Toni dei singoli livelli** | Scegli **Diffuso** o **Stelle** per regolare livelli, gamma, contrasto e curve RGB separatamente. La vista mostra il singolo livello prima della fusione. |
| **Regolazioni avanzate** | Scegli **Apri cursori** o una categoria numerica con passi e inserimento diretto. In **Dettagli** trovi deconvoluzione e tre scale. Ci sono inoltre protezione dei veli, riduzione selettiva del rumore, stima del gradiente e soglia stellare. |
| **Rifinitura · toni e rumore** | Gestisce i toni complessivi dopo la fusione e il dosaggio generale della riduzione del rumore durante lo sviluppo. |
| **Preset personali** | Salva, applica o elimina ricette locali. Permette anche di provare i quattro esempi integrati nel file singolo. |

**Anteprima.** Nella composizione rilascia il cursore per aggiornare la vista. **Prima** confronta con le impostazioni all’apertura. **Dettaglio** passa dal campo ridotto a un ritaglio centrale a scala nativa. Entrambe le viste sono a 8 bit. Il profilo delle stelle, la stima del cielo e gli spike possono differire a piena risoluzione. Nei cursori di sviluppo puoi consultare il finale e il diffuso attuali mentre prepari la ricetta. Il calcolo di rumore, separazione, gradiente e deconvoluzione avviene soltanto dopo **Applica**. Controlla **Anteprima finale** prima di esportare.

**Ripristino.** In un pannello, **Ripristina** azzera le modifiche della relativa famiglia. Nel compositore vale per tutte e quattro le schede, lasciando intatte le curve individuali e le regolazioni di sviluppo. **Annulla** scarta la bozza. Per tornare ai valori di partenza scegli di nuovo il profilo tramite **Cambia profilo**. Se una fase è spenta verifica la sua attivazione e intensità in **Regola e riprova**. La deconvoluzione necessita anche di stelle misurabili.

**Preset.** I file JSON risiedono in `Preset/` dentro la cartella attiva. Puoi modificare le etichette suggerite per telescopio e soggetto al salvataggio. I preset con le etichette più pertinenti compaiono per primi. Nessuno si applica automaticamente. **Completo** richiama anche i comandi base compatibili con il profilo e il modulo. **Solo extra** e gli esempi sostituiscono le rifiniture, le curve dei livelli, le impostazioni avanzate e il dosaggio relativo del rumore. I controlli extra assenti nella ricetta tornano neutri. Rimangono il profilo attivo, i dati del campo, il tipo di ingresso e le opzioni di esportazione. Per sostituire o eliminare un preset è richiesta una conferma.

**Uscita.** La somma RGB del diffuso e del contributo stellare esportati ricostruisce il PNG finale a 8 bit anche se nel compositore hai scelto Scherma. Per rifare la somma scegli **Addizione** al 100%. Per cambiare la composizione riparti invece dallo scatto e dalla ricetta. L’eventuale master FITS lineare viene scritto prima dei ritocchi di visualizzazione.

## Rifinire il risultato dopo Automatico

Dopo il primo sviluppo apri **Verifica ed esporta → Rifinitura · toni e rumore**. Puoi usarlo anche dopo **Personalizza**. Se lasci invariati i controlli, lo sviluppo resta quello della 2.4.5.

| Scheda | Come usarla |
| --- | --- |
| **Rumore** | Il 100% mantiene le intensità selezionate. Per attenuare la pulizia prova 90%. Lo 0% spegne la riduzione dedicata di luminanza, colore e fondo, dove presente. La separazione stellare e le protezioni dello sviluppo rimangono attive. La scheda è disponibile se almeno uno di questi tre controlli è attivo. |
| **Livelli** | Il nero e il bianco usano la scala 0–255. Alzare il nero o abbassare il bianco può tagliare dettagli. Guarda le percentuali RGB agli estremi. Gamma sopra 1 schiarisce i mezzitoni. Il contrasto globale da −100 a +100 agisce sull’intera scala tonale. Lo zero è neutro. Il contrasto locale di base è in **Regola e riprova**. |
| **Curve** | Seleziona **RGB** per tutti i canali, oppure **Rosso**, **Verde** o **Blu**. Regola le uscite corrispondenti agli ingressi 32, 64, 128 e 192. Il grafico mostra la curva selezionata e l’istogramma all’ingresso di quel passaggio. I punti si fermano prima di incrociarsi. |

- Muovi un cursore e rilascialo per aggiornare i toni. I tasti **−** e **+** avanzano di una unità, o di 0,01 per la gamma. Con **Prima dei toni** puoi controllare l’immagine prima di livelli e curve. **Dettaglio** passa al ritaglio centrale. L’anteprima è ridotta a 8 bit.
- **Applica** ricalcola dallo scatto originale e torna al menu. La riduzione del rumore cambia solo dopo questo passaggio. Usa **Anteprima finale** per controllare la versione alla risoluzione di lavoro. **Esamina i livelli** permette di escludere le stelle dal confronto.
- **Annulla** scarta la bozza corrente. **Ripristina** rimette i toni neutri e il cursore del rumore al 100%. Premi **Applica** per confermare il ripristino. **Cambia profilo** riparte dai valori del nuovo profilo.
- Per regolare solo il rumore di luminanza o solo quello cromatico usa **Regola e riprova**. Questi sono i valori base. Il cursore in **Rifinitura** li moltiplica insieme al valore di pulizia del fondo, quando previsto. Il pannello mostra anche le percentuali effettive.
- Se il pannello grafico non si apre per un errore Python, sono disponibili le stesse regolazioni con menu numerici. Il salvataggio avviene soltanto dopo aver scelto la destinazione.


---


Parti dal profilo suggerito. Confronta la stessa zona alla risoluzione di lavoro, cambiando un valore per volta. Controlla un tratto di cielo vuoto, una struttura debole e una stella luminosa con una compagna vicina.

**Neutro** mantiene l’effetto del profilo scelto. Le chiavi tra parentesi indicano i nomi nella ricetta. In `advanced` i valori sono interi, tranne la modalità di fusione. Le chiavi omesse assumono il valore neutro.

## Da dove iniziare

| Problema | Prima prova | Cosa verificare |
|---|---|---|
| La nebulosità finisce troppo bruscamente | Morbidezza del fondo 25, poi segnale debole 15 | Il passaggio al cielo deve restare graduale anche vicino alle bande scure. |
| Il fondo è granuloso e i filamenti si perdono | Pulizia solo cielo 25 e Protezione nebulosità debole 30 | Confronta il diffuso da solo. Se il fondo è già pulito, prova invece il rumore complessivo al 90%. |
| I filamenti sono morbidi | Dettaglio medio +15, poi fine +5 | Se compare grana, aumenta la Soglia sul rumore a 20. |
| Le stelle piccole scompaiono | Protezione stelle deboli 35, poi Diametro 105 | Se mancano già nel livello stellare, riduci la Soglia di separazione a 90 e ricontrolla la separazione. |
| Le zone rosse sono troppo uniformi | Saturazione rossi −15 | Cerca sfumature nella nube e verifica il colore delle stelle separatamente. |

Sono punti di partenza. Prima di aumentare la nitidezza correggi il fondo e controlla la separazione delle stelle.

## Sviluppo dall’originale

Questi controlli richiedono un nuovo sviluppo. Una semplice fusione di due livelli già pronti non può applicarli.

### Separazione, gradiente e rumore

| Controllo e chiave | Intervallo | Neutro | Effetto |
|---|---|---|---|
| Soglia di separazione (`star_threshold`) | 60–150% | 100% | Più bassa rileva sorgenti più deboli. Controlla che nodi luminosi e rumore non finiscano fra le stelle. |
| Dimensione campioni (`grid_scale`) | 50–200% | 100% | Celle piccole seguono variazioni più locali. Celle grandi riducono il rischio di sottrarre luce estesa. |
| Protezione emissione (`gradient_protect`) | 0–100% | 0% | Riduce il peso delle zone con probabile nebulosità nella stima del fondo. Nei mosaici rende anche più regolare la superficie. |
| Protezione nebulosità debole (`preserve_faint`) | 0–100% | 0% | Restituisce parte del segnale coerente attenuato dalla pulizia, soprattutto nelle periferie. |
| Conservazione trama (`preserve_texture`) | 0–100% | 0% | Conserva variazioni fini dove rileva struttura. Valori alti possono far riaffiorare grana. |
| Scala del rumore (`noise_scale`) | 50–200% | 100% | Sotto 100 conserva più struttura. Sopra 100 estende la pulizia a macchie più larghe. |
| Pulizia solo cielo (`sky_denoise`) | 0–100% | 0% | Aggiunge levigatura soprattutto nelle aree prive di segnale riconoscibile. |

Per un mosaico urbano attiva la correzione del gradiente e verifica la sua intensità nel profilo. Se il modello sottrae parte della nube, prova prima Protezione emissione 30 e poi Dimensione campioni 120. Se il soggetto riempie il campo, può mancare cielo libero per distinguere il gradiente dalla nebulosità.

Il **rumore complessivo** va da 0 a 100% (neutro 100, `noise_amount` da 0 a 1 nella ricetta). Moltiplica le intensità di luminanza, crominanza e, quando prevista, pulizia del fondo. A zero si disattiva la riduzione dedicata, incluse le quattro regolazioni avanzate del rumore. Separazione e deconvoluzione restano indipendenti.

### Deconvoluzione adattiva

Attiva la deconvoluzione nel profilo e regola separatamente le intensità **diffuso** e **stelle**. La PSF descrive come appare una sorgente puntiforme. Con meno di otto stelle campione affidabili il motore salta il recupero. Su foto già sviluppate la stima include gli effetti delle elaborazioni precedenti.

| Controllo e chiave | Intervallo | Neutro | Effetto |
|---|---|---|---|
| Scala PSF (`psf_scale`) | 60–160% | 100% | Modifica la larghezza stimata localmente su entrambi i livelli. Prova passi di 5%. |
| Protezione anelli (`ring_guard`) | 0–100% | 0% | Limita i bordi chiari e scuri introdotti dal recupero e la perdita di luce nelle ali stellari. |
| Soglia sul rumore (`deconv_threshold`) | 0–100% | 0% | Aumentandola, diminuisce il recupero dove il contrasto del diffuso è vicino al rumore. |
| Regolarizzazione (`regularization`) | 40–200% | 100% | Aumentandola, il recupero di diffuso e stelle diventa più prudente. |
| Dettaglio multiscala fine (`fine_detail`), medio (`medium_detail`), ampio (`large_detail`) | −100…+100% | 0% | Modifica la quota di correzione del diffuso per ciascuna scala. −100 azzera quella quota, +100 la raddoppia prima delle protezioni. |

Le tre bande si sovrappongono gradualmente e seguono la PSF locale. Con intensità diffuso a zero i tre controlli di dettaglio restano inattivi. Il contrasto locale descritto sotto agisce invece sul diffuso già sviluppato.

## Livello diffuso

| Controllo e chiave | Intervallo | Neutro | Effetto |
|---|---|---|---|
| Livello cielo (`sky_target`) | 0–70 | 0 | Imposta un obiettivo sulla scala 0–255. Zero lascia il cielo invariato. La correzione viene saltata se la stima è troppo scura o chiara. |
| Morbidezza del fondo (`sky_softness`) | 0–100% | 0% | Attenua le transizioni nelle periferie a basso contrasto. |
| Segnale debole (`faint_lift`) | 0–100% | 0% | Schiarisce il segnale debole sopra il cielo dove trova riscontro nei pixel vicini. |
| Compressione alte luci (`highlights`) | 0–100% | 0% | Comprime gradualmente i nuclei luminosi del diffuso. |
| Contrasto locale piccolo (`local_small`), medio (`local_medium`), ampio (`local_large`) | −100…+100% | 0% | Attenua o accentua rispettivamente trame, filamenti e strutture estese. |
| Saturazione diffuso (`color_gain`) | 0–200% | 100% | A zero rende il diffuso monocromatico prima delle curve. |
| Temperatura (`temperature`), tinta (`tint`) | −100…+100% | 0% | Valori positivi scaldano o spostano verso il magenta. Valori negativi raffreddano o spostano verso il verde. |
| Vividezza (`vibrance`) | −100…+100% | 0% | Interviene di più sui colori poco saturi. |
| Riduzione verde in eccesso (`suppress_green`) | 0–100% | 0% | Riduce solo il verde che supera entrambi gli altri canali. |
| Saturazione selettiva (`sat_red`, `sat_yellow`, `sat_green`, `sat_cyan`, `sat_blue`, `sat_magenta`) | −100…+100% | 0% | Regola rosso, giallo, verde, ciano, blu e magenta con passaggi graduali tra colori vicini. |
| Tonalità rossi (`red_hue`), ciano (`cyan_hue`) | −30°…+30° | 0° | Con valori positivi il rosso vira verso il giallo e il ciano verso il blu. |

## Livello stelle

| Controllo e chiave | Intervallo | Neutro | Effetto |
|---|---|---|---|
| Diametro (`star_size`) | 50–150% | 100% | Stringe o allarga il profilo intorno al picco esistente. La variazione di diametro è approssimativa. |
| Luminosità (`star_light`) | 0–200% | 100% | Modula la luminosità con attenuazione del guadagno vicino al bianco. Zero spegne le stelle. |
| Saturazione stellare (`star_color`) | 0–200% | 100% | Regola la saturazione stellare prima di temperatura e tinta. |
| Riduzione aloni (`halo_reduction`) | 0–100% | 0% | Attenua le ali esterne deboli presenti nel livello stellare. |
| Protezione stelle deboli (`protect_stars`) | 0–100% | 0% | Sostiene i picchi deboli già presenti e limita l’effetto di riduzione e attenuazione. |
| Temperatura (`star_temperature`), tinta (`star_tint`) | −100…+100% | 0% | Stesse direzioni del diffuso, solo sulle stelle. |
| Spike · Intensità artificiale (`spike_strength`) | 0–100% | 0% | Applica quattro raggi artificiali su un massimo di 12 stelle rilevate. Un valore positivo sostituisce gli spike del profilo. |
| Lunghezza (`spike_length`), angolo (`spike_angle`) | 20–200%, 0–89° | 100%, 0° | Scala e ruota i raggi quando Intensità artificiale supera zero. |
| Spike · Soglia di luminosità (`spike_threshold`) | 20–100% | 80% | Richiede un picco almeno pari a questa frazione del più luminoso tra i candidati. |

Una stella assente dal livello separato non ricompare con la protezione. Controlla anche **Riduzione stelle** nel profilo. Per un risultato pulito evita di sommare una riduzione forte, una dimensione molto piccola e la massima attenuazione degli aloni.

## Curve, fusione e uscita

Le regolazioni tonali si applicano separatamente a diffuso (`diffuse_finish`) e stelle (`stars_finish`) prima della fusione. La rifinitura globale (`finish`) segue la fusione e agisce sia sul composito sia sul diffuso. In ciascun gruppo l’ordine è il seguente.

1. **Nero e bianco** (`black`, `white`) sulla scala 0–255, neutri 0 e 255. Il nero deve precedere il bianco. Restringere l’intervallo può tagliare ombre e luci.
2. **Gamma** (`gamma`) da 0,5 a 2, neutro 1. Sopra 1 schiarisce i mezzitoni. **Contrasto** (`contrast`) da −100 a +100, neutro 0.
3. **Curva RGB** (`rgb`), poi canali (`red`, `green`, `blue`). Scegli quattro interi strettamente crescenti fra 1 e 254. Gli ingressi fissi e le uscite neutre sono 32, 64, 128, 192. Per aprire le ombre del solo diffuso prova 35, 67, 128, 192 sulla sua curva RGB.

| Controllo e chiave | Intervallo | Neutro | Effetto |
|---|---|---|---|
| Opacità diffuso (`diffuse_opacity`), stelle (`stars_opacity`) | 0–100% | 100% | Dosa i livelli dopo le rispettive curve. Zero esclude il livello anche se protetto. |
| Fusione (`blend`) | `add`, `screen` | `add` | Con Addizione (`add`) la somma può raggiungere il bianco. Con Scherma (`screen`) le stelle contribuiscono meno sopra le zone già luminose. |
| Protezione alte luci (`protect_lights`) | 0–100% | 0% | Comprime il contributo stellare vicino al bianco durante la fusione. |

Il livello stelle esportato è la differenza tra composito e diffuso finali. Per ricostruire il risultato somma i due livelli esportati una sola volta, anche se hai scelto `screen`. Curve, colore e fusione lavorano sulla resa visiva e lasciano invariato l’eventuale FITS lineare salvato prima dello stretch.

**Limiti.** Griglie fitte, maschere del rumore e deconvoluzione richiedono tempo e memoria, soprattutto sui grandi mosaici. Una prova ridotta può modificare la PSF e la separazione. Verifica alla risoluzione finale. I dettagli già saturi o persi per compressione restano irrecuperabili. Colore, raggi e riduzione delle stelle sono scelte estetiche. Per misure fotometriche usa i dati originali.
