# Architettura di Skycrome

Il pacchetto Python mantiene il nome `cielo` per compatibilità con gli import esistenti. Lo script autonomo per Pythonista si chiama `Skycrome_v2_5_0.py`.

## Confini del codice

| Componente | Responsabilità |
| --- | --- |
| `cielo/algorithms/` | Moduli numerici per fondo, gradienti, stelle, forme, denoise, deconvoluzione, colore, transizioni, astrometria e profili specifici dei soggetti. |
| `cielo/pipeline.py` | Coordina in memoria il percorso standard e quello per gli stack lineari. Riceve campioni, metadati e opzioni. |
| `cielo/arrays.py` e `catalog.py` | Operazioni in memoria e catalogo locale. Pillow è usato anche per l’interpolazione in memoria. |
| `cielo/formats/` | Lettori e scrittori, profondità dei campioni, orientamento, colore, adattatore mobile e prodotti su disco. |
| `cielo/profiles.py` e `controls.py` | Profili, ordine dei controlli, valori iniziali, visibilità, validazione e modalità a modulo singolo. |
| `cielo/advice.py` | Coordina il riconoscimento, classifica l’ingresso e suggerisce uno dei profili disponibili. |
| `cielo/storage.py` | Individua la cartella locale condivisa da sessioni, preset e diario. Mantiene il collegamento con gli archivi DwarfMini esistenti. |
| `cielo/application.py` | Coordina uno sviluppo, converte i livelli in immagini Pillow e gestisce i file temporanei e il salvataggio della sessione. |
| `cielo/presentation.py` | Produce mappe e confronti in memoria. |
| `cielo/online.py` e `journal.py` | Gestiscono rispettivamente l’astrometria online opzionale e il registro delle elaborazioni. |
| `cielo/api.py` | Punto di ingresso riutilizzabile dalle interfacce. Si importa anche in assenza dei moduli di Pythonista. |
| `cielo/ui/` | Dialoghi e selettori Pythonista, interazione con il dispositivo e interpretazione dei comandi del terminale. |

Gli algoritmi e la pipeline lavorano senza percorsi, dialoghi, rete o codec di file. I lettori possono essere importati senza caricare la pipeline. La suite controlla sia gli import dichiarati nel codice sia quelli effettivi in un processo nuovo.

## Collegare un’altra interfaccia

Questo esempio sviluppa un file con il profilo consigliato dalla 2.5.0. Sostituisci `percorso` con il percorso al file di prova al momento della chiamata.

```python
from cielo import api

def sviluppa(percorso, avanza=print):
    rgb, info = api.load_frame(percorso, max_side=2048)
    info.update(api.read_hints(percorso))
    info, plate = api.analyze_frame(rgb, info, progress=avanza)
    profili = api.profiles_for(info)
    nome = info["suggested_profile"]
    opzioni = profili[nome].copy()
    campi = api.control_fields(opzioni, info["linear"])
    risultato = api.process_frame(rgb, info, opzioni, progress=avanza, plate=plate)
    return nome, campi, risultato
```

`analyze_frame` accetta anche una soluzione già disponibile in `plate`. Il dizionario `info["analysis"]` registra stime, motivazioni e qualità della soluzione. `api.select_frame_type(info, linear=True, mosaic=False)` restituisce una copia con la nuova interpretazione e un altro eventuale consiglio. Per conservare una correzione manuale passa il suo valore da `linear_override` o `mosaic_override`. Il valore `None` ripristina la stima rispettiva.

Il suggerimento è un passaggio esplicito prima dello sviluppo. Pythonista lo avvia automaticamente. Gli script che chiamano direttamente `process_frame` o `render_arrays` e i comandi preesistenti di `Sviluppa.py` mantengono le scelte e i valori iniziali della 2.3.0. Il riconoscimento rapido `solve_field` rimane disponibile. `try_solve_field` esegue anche la seconda ricerca quando necessaria.

Per la prossima GUI conviene conservare `rgb` e `info` come sorgente della sessione. Ogni anteprima parte dai campioni originali. Se cambiano orientamento, ritaglio o scala di lavoro occorre ricalcolare la soluzione del campo per quelle coordinate.

1. Ricava la lista ordinata dei profili da `profiles_for`. Per lavorare su un solo modulo ottieni una copia con `single_module_options(opzioni, lineare, modulo)`.
2. Crea i controlli con `control_fields(opzioni, lineare, module=None)`. Ogni voce espone `key`, `title`, `type` e `value`. I controlli numerici visualizzano percentuali, i selettori usano booleani.
3. Passa tutti i valori visibili ad `apply_controls(opzioni, campi, valori)`. La funzione restituisce una copia e accetta anche la virgola decimale. Scarta la bozza se la validazione fallisce.
4. Esegui lo sviluppo fuori dal ciclo grafico. Inoltra al thread della GUI le stringhe ricevute da `progress` e visualizza soltanto la revisione più recente.
5. Con `process_frame` ottieni in ordine finale, diffuso, contributo stellare, sorgenti e rapporto. I primi tre elementi sono immagini Pillow RGB a 8 bit. Con `render_arrays` sono matrici NumPy `uint8`. La somma dei livelli diffuso e stellare ricompone il finale.
6. Per conservare la precisione usa `display_sink` prima della quantizzazione a 8 bit. `linear_sink` serve al master lineare sul percorso FITS. Consuma i campioni al momento della chiamata o copiali se devono sopravvivere al calcolo.
7. Riutilizza `comparison_image` e `draw_map` per le viste derivate. Per il flusso di salvataggio usa `render_revision` con la cartella temporanea della revisione. Prepara l’eventuale `confronto.png` e chiama `publish_session` dopo la conferma. Il dizionario delle uscite usa `solve`, `layers`, `compare`, `png16` e `master`. La sessione compare nella cartella finale con una sola rinomina.

La GUI in stile AstroScope Balcony Edition rimane una fase successiva. I selettori del sistema, l’impaginazione, la navigazione e il consenso per il servizio online appartengono all’interfaccia. Il punto di riferimento per i parametri resta il codice condiviso.

## Analisi delle foto a emissione

`algorithms/kind.py` calcola mediane RGB per celle in strisce di altezza limitata. Cerca blocchi contigui di celle con eccesso di rosso rispetto al cielo, stima il rumore robusto e misura l’area del nucleo più denso sopra il 90% della scala. La misura riguarda la risoluzione di lavoro. Si evita la classificazione su immagini con lato corto sotto 120 px, lato lungo sopra 4096 px o meno di 250 celle.

`advice.py` incrocia queste misure con la famiglia del catalogo, la curva dei toni e la copertura. `profiles.py` aggiorna i valori iniziali solo per il profilo aggiuntivo. Per ripetere un’elaborazione conviene conservare sia le opzioni sia i dati di analisi. I profili espliciti preesistenti restano invariati.

Nella pipeline `algorithms/filaments.py` lavora sulla luminanza del segnale diffuso e su due differenze di colore dopo il trattamento del rumore. Il guadagno dei rossi cala sulle creste intense. `algorithms/bright.py` isola gli aloni misurati prima della riduzione delle sorgenti puntiformi e li ricompone una sola volta dopo la deconvoluzione. La separazione dei contributi usa finestre con bordi sfumati, anche per aloni vicini o parzialmente fuori campo.

Dalla 2.4.3 il percorso adattivo conserva un solo canale prima della riduzione del rumore. `algorithms/ridges.py` corregge la stima filtrata con una doppia inversione regolarizzata. Il primo termine usa una PSF effettiva ampliata per considerare il filtraggio. Il secondo usa la PSF stellare misurata per recuperare parte del residuo prima della riduzione del rumore. Si annulla la componente continua di ciascuna correzione. Il tensore di struttura orienta il filtraggio lungo i filamenti. La correzione viene attenuata sul fondo, sui bordi inaffidabili e sulle parti sature.

`algorithms/stellar_recovery.py` verifica i picchi dello scatto e il loro contributo nel livello separato. Per le coppie ravvicinate controlla anche gli avvallamenti a distanza ridotta lungo l’asse interferito. Solo la contrazione usa i centri rettificati. Le coordinate della soluzione astrometrica e il campione della PSF rimangono invariati. Il rapporto distingue `stellar_recovered`, `stellar_recentered` e `stellar_companions`. Queste sono misure interne, distinte dal conteggio sul campione comune di verifica.

Il codice di sviluppo non carica immagini di confronto. Le coordinate di campionamento di IC 443 e NGC 2264 e la registrazione affine del riferimento sono confinate ai controlli facoltativi nella cartella `verifiche`.

## Campi misti nella 2.4.4

La funzione `_mixed_evidence` di `algorithms/kind.py` valuta la componente fredda su una griglia di mediane e misura quanto rosso coerente la circonda. Richiede anche una seconda zona di supporto a distanza di oltre quattro celle. Il risultato è un indizio cromatico, non una classificazione spettroscopica. I punteggi `cool_peak_dn` e `cool_extended_dn` sono relativi alla scala di visualizzazione. La scelta del ramo avviene con `mixed_emission` nel solo profilo adattivo.

`algorithms/mixed.py` usa il colore su scale diverse nei punti in cui la differenza tra rosso e verde cambia segno. Per il contrasto dei bordi usa un residuo locale del canale rosso, pesato con la luminosità e con il colore dell’area circostante. I valori vicini al nero limitano la correzione. La compressione dei colori fuori gamma è comune al percorso adattivo classico.

`algorithms/stellar_recovery.py` applica una seconda soglia in prossimità di centri già misurati. Richiede conferma nell’immagine e nel livello stellare. Dopo la contrazione, `algorithms/stellar_color.py` valuta il colore delle ali rispetto al fondo locale e attenua le intensità intermedie. Gli spike di `algorithms/galaxies.py` si possono applicare dopo questo passaggio. Il valore automatico per i campi misti è zero.

## Diagnostica e regolazioni

L’interfaccia modifica una copia dei parametri con `_ios_edit_fields`. Il percorso di conferma riutilizza `apply_controls`. Le immagini si ricalcolano soltanto dopo la conferma di nuove opzioni o quando serve un prodotto ad alta profondità ancora assente.

La funzione di avanzamento può esporre un metodo `detail(messaggio)` per ricevere i due eventi del bilanciamento. Il registro Pythonista li raccoglie senza cambiare la sequenza di messaggi del terminale. Le maschere del bilanciamento vengono calcolate a blocchi di 64 righe. I guadagni RGB restano comuni all’intera immagine.

## Rifinitura dopo lo sviluppo nella 2.4.5

Le opzioni di base si possono integrare senza modificare il profilo.

```python
opzioni = dict(profili[nome], noise_amount=0.90,
               finish=api.finish_settings(dict(gamma=1.04, contrast=12,
                      rgb=[32,68,132,192], red=[32,65,129,192])))
risultato = api.process_frame(rgb, info, opzioni, plate=plate)
```

- `algorithms/noise_control.py` ricava le intensità effettive in una copia, dopo la scelta delle regolazioni per il campo. La ricetta originale rimane ripetibile. Il rapporto raccoglie i valori effettivi. Il parametro `noise_amount` è una frazione fra 0 e 1.
- `algorithms/finish.py` valida e copia la bozza con `finish_settings`. Le chiavi sono facoltative. Nero e bianco sono interi ordinati da 0 a 255, gamma è compresa fra 0,5 e 2, contrasto è un intero con segno tra −100 e 100. Le quattro curve hanno ognuna quattro uscite intere ordinate con estremi fissi 0 e 255. L’interpolazione cubica di Hermite mantiene la monotonia.
- La sequenza è livelli, gamma, contrasto globale, curva comune e curve per canale. Sul risultato di visualizzazione in virgola mobile `finish_layers` usa tabelle interpolate di 65.536 campioni per canale, in strisce di 64 righe. Le curve si applicano allo stesso modo a totale e diffuso. Le stelle esportate sono la differenza intera finale. I toni non entrano nel master FITS. Variare la riduzione del rumore modifica invece il segnale prima dello stretch, anche nel master.
- `ui/finish_panel.py` usa una bozza privata e due viste neutre a 8 bit. La vista completa ha lato massimo 620 px e il dettaglio centrale usa al massimo 420 × 420 px. Per una riapertura con toni già attivi, il callback facoltativo `progress.before_finish` crea queste viste prima della curva. Il riferimento al raster completo scade al ritorno. Il pannello usa `presentation.py` per istogramma e anteprima, e `formats/products.py` per il PNG temporaneo in memoria. I grafici delle curve individuali mostrano la distribuzione dopo i passaggi precedenti.
- Il pannello non esegue il motore nel thread dei controlli. Il rilascio del cursore applica la curva alla miniatura. La conferma con `Applica` riavvia l’elaborazione alla risoluzione di lavoro. La voce `opzioni` di `elaborazione.json` consente di ripetere lo sviluppo dall’originale con lo stesso profilo e la stessa soluzione astrometrica.

## Distribuzione

`tools/build.py` analizza gli import locali e ordina i moduli necessari per Pythonista in un unico sorgente. Controlla conflitti di nomi e dipendenze cicliche. Il file generato funziona senza i moduli locali, il progetto precedente e la suite. Mantieni gli import interni assoluti e aggiorna i test quando aggiungi nuove esigenze di distribuzione. Il codice in `tests/reference/` è esclusivamente un riferimento per il confronto.

## Estensione 2.5.0 e passaggio alla prossima interfaccia

Le opzioni restano un dizionario serializzabile in JSON. La firma di `process_frame` rimane quella delle versioni precedenti. L’editor usa `advanced_settings` per espandere i valori predefiniti e `active_advanced` per memorizzare solo quelli cambiati. `ADVANCED_RANGES` contiene le terne minimo, massimo, neutro. Ogni controllo ha una sola posizione nei pannelli.

- `algorithms/advanced.py` verifica le 48 chiavi numeriche e la fusione. Il percorso neutro evita i nuovi passaggi. `pipeline.py` normalizza la ricetta prima di consegnare un master o un'immagine a un destinatario.
- `algorithms/noise_structure.py`, i moduli del fondo e i separatori intervengono nei rispettivi stadi, anche nel percorso dedicato ai TIFF lineari. `algorithms/deconvolution.py` condivide il campo delle PSF con `ridges.py`. I guadagni delle tre scale agiscono sulla correzione del diffuso.
- `algorithms/composition.py` riceve i due livelli alla stessa scala dopo lo sviluppo. `diffuse_edit.py` tratta luce e colore, `stellar_edit.py` lavora sui profili delle stelle misurate. Seguono le due curve indipendenti, le opacità, la fusione e la rifinitura globale. I due PNG vengono ripartiti in aritmetica intera. Il livello stelle consegnato tiene già conto di tutti gli effetti di fusione.
- `api.compose_layers(diffuse, stars, sources, options)` accetta due array RGB di visualizzazione normalizzati fra 0 e 1. `sources` contiene coordinate (x, y) per i raggi opzionali. Restituisce tre array float, nell’ordine finale, diffuso, contributo delle stelle. Usa gli ingressi neutri prima delle regolazioni e richiama `process_frame` sull’originale per le modifiche a separazione, gradiente, rumore o PSF.
- `presentation.layer_preview` lavora sulle due viste di ciascun livello. I callback di avanzamento `before_layers`, `before_raw_layers` e `before_finish` consentono la riapertura senza applicare due volte le stesse correzioni. L’interfaccia conserva le sole miniature di queste fasi. Le viste di sviluppo sono statiche fino alla conferma.
- `presets.py` gestisce lettura, convalida, copia e sostituzione delle ricette sul dispositivo. I file sono limitati a 64 KiB e usano un identificatore distinto dal nome visibile. Il richiamo mantiene i flag del profilo e il campo corrente. `api.example_settings` applica le regolazioni extra di un esempio esplicito senza scrivere un file.
- `ui/advanced_panel.py`, `ui/finish_panel.py` e `ui/presets_ui.py` implementano i comandi della UI classica. I moduli di Pythonista vengono importati solo durante l’uso.

Esempio modulare con la ricetta facoltativa della Medusa.

```python
from cielo import api

rgb, info = api.load_frame("stacked(1).webp")
info.update(api.read_hints("stacked(1).webp"))
info, plate = api.analyze_frame(rgb, info)
options = api.profiles_for(info)[info["suggested_profile"]]
options = api.example_settings(options, "IC443")
options["advanced"]["sat_red"] = -12
final, diffuse, stars, xy, report = api.process_frame(rgb, info, options, plate=plate)
```

Per una nuova interfaccia è sufficiente creare una copia privata delle opzioni, inviare le bozze alla funzione di anteprima e avviare l’elaborazione completa alla conferma. La logica di lettura e di pubblicazione resta in `formats` e `application`. Il percorso di prova è descritto in [VERIFICA.md](VERIFICA.md).
