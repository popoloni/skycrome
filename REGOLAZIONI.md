# Skycrome 2.5.0 · Regolazioni avanzate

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
