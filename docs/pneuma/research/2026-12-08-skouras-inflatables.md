# Skouras et al., *Designing Inflatable Structures* — insight, gap e roadmap per Pneuma

> Data: 2026-12-08 · Stato: **prima versione, da discutere** · Base: branch di integrazione
> `claude/inflatable-structures-modeling-xbbu0f` (dopo PR 4).
> Fonte: M. Skouras, B. Thomaszewski, P. Kaufmann, A. Garg, B. Bickel, E. Grinspun, M. Gross,
> *Designing Inflatable Structures*, ACM TOG 33(4), SIGGRAPH 2014
> ([PDF](https://studios.disneyresearch.com/wp-content/uploads/2019/03/Designing-Inflatable-Structures.pdf)).
>
> **Nota sulla lettura.** Il proxy del container ha rifiutato il download diretto del PDF; il testo è
> stato letto tramite lo strumento di fetch (copia memorizzata). Equazioni e numeri qui sotto sono
> riportati da quella lettura: le formule esatte del raccordo (smoothing) e i pesi vanno ricontrollati
> sul PDF prima di implementarli. Le affermazioni marcate **[IPOTESI]** sono mie e non verificate.

---

## 1. Il paper in breve

**Problema.** Dato un bersaglio 3D (mesh chiusa) e una rete di cuciture disegnata dall'utente sulla
superficie, trovare la forma **piana** dei pannelli tale che, cuciti e gonfiati, approssimino il
bersaglio. Materiale: film/tessuto **quasi inestensibile** (PVC, foil, vinile) che resiste alla
trazione ma si piega e si increspa liberamente.

**Modello di simulazione (tension field theory).**
- Deformazione descritta dal tensore di Cauchy–Green 2×2 della membrana, con stiramenti principali
  λ₁ ≥ λ₂; incomprimibilità → spessore 1/(λ₁λ₂).
- Energia base Neo-Hookean `κ (tr Ĉ − 3)` sul tensore 3×3 aumentato.
- **Energia rilassata** a tre regimi:
  - *slack* (λ₁ < 1 e λ₂ < 1): energia nulla;
  - *wrinkled* (λ₁ ≥ 1, λ₂ < λ̃₂ = 1/√λ₁): energia valutata con λ₂ sostituito dal suo ottimo λ̃₂ —
    la membrana "sceglie" la grinza invece di comprimersi;
  - *taut*: energia originale.
- L'energia rilassata è **convessa ma solo C¹**; le transizioni sono raccordate con interpolazione
  quadratica.
- Triangoli a deformazione costante; pressione come gradiente del volume (come da noi).
- Il campo di compressione "scartato" indica **dove e in che direzione** si formano le grinze.

**Efficienza (il dato più utile per noi).** Orsacchiotto: Neo-Hookean pieno a ~59k elementi oltre
**2 ore**; modello rilassato a 3k / 15k / 59k elementi in **4,5 / 77 / 157 s**, con le mesh grosse
già sufficientemente accurate. Il modello rilassato evita di dover risolvere le grinze con la mesh.

**Design inverso.**
- Variabili: posizioni 3D gonfiate **x** e posizioni 2D dei pannelli **X**, insieme.
- `min_{x,X} E(x, X)` soggetto a `f(x, X) = 0` (equilibrio delle forze in ogni nodo), risolto con
  **SQP** (Byrd et al. 2010) con remeshing integrato.
- Termini di obiettivo:
  1. **distanza dal bersaglio** con campo implicito MLS: i vertici possono **scivolare** sulla
     superficie bersaglio (conta la forma, non la parametrizzazione);
  2. **posizione delle cuciture**: penalità L2 verso le curve disegnate, peso σ per cucitura
     (l'utente sceglie fra fedeltà di forma e fedeltà del disegno delle cuciture);
  3. **fabbricazione**: lunghezze uguali dei due lati di una cucitura, bordi dei pannelli lisci.
- Regolarizzatore Laplaciano (tipo Tutte) sui vertici interni dei pannelli: elimina il nullspace dello
  scivolamento e mantiene triangoli ben fatti.
- **Appiattimento iniziale**: prima i bordi (lunghezze e angoli, pochi passi di Newton), poi l'interno
  con un solo sistema Laplaciano (Wang 2008). Poco sensibile al punto di partenza.
- **Connessioni interne** (pannelli nascosti fra due cuciture): allargano lo spazio delle forme
  ottenibili; servono per concavità e pieghe nette.
- Cuciture disegnate come spline di Hermite proiettate lungo geodetiche approssimate; possono
  scivolare durante l'ottimizzazione se il loro peso è basso.

**Risultati.** 692–14 436 elementi; anteprima (< 5 % di errore) da 4 s a 137 s, convergenza piena da
21 s a ~30 min (CPU 12 core, solo il solver lineare parallelo). Tre prototipi in PVC tagliati a
macchina e saldati a caldo.

**Limiti dichiarati.** Pannelli troppo sottili; connettività delle cuciture non aggiornata in
automatico; connessioni interne non dedotte in automatico; **nessuna gestione di collisioni e
auto-intersezioni**; regioni piane e spigoli convessi vivi difficili da ottenere (andrebbero segnalati
come infattibili in anticipo).

---

## 2. Insight utili per Pneuma

| # | Insight | Perché conta per noi |
|---|---|---|
| I1 | **Energia rilassata a stiramenti principali** al posto di "rigidezza ridotta in compressione" | Il nostro `buckling_ratio` riduce `k_warp`/`k_weft` per **asse** (E11<0, E22<0) nel riferimento ordito/trama: non è invariante per rotazione e non rappresenta grinze in diagonale. Il modello rilassato è convesso → blocchi Hessiani PSD naturali, ottimi per VBD. |
| I2 | **Mesh grossa + modello rilassato ≈ mesh fine + energia piena**, a una frazione del costo | Coerente con "priorità efficienza": la qualità si spende in iterazioni e in fisica corretta, non in milioni di triangoli. Le grinze vere (immagine 2) diventano un tier *reference* opzionale o un effetto di visualizzazione guidato dal campo di compressione. |
| I3 | **Campo di compressione = mappa delle grinze** (posizione e direzione) | Nuova mappa nella UI accanto a quella di tensione: "dove fa le pieghe e in che verso". Utile anche per decidere dove mettere cuciture o tiranti. |
| I4 | **Ottimizzare forma 3D e cartamodello insieme** sotto vincolo di equilibrio | La simulazione non deve essere in tempo reale: possiamo permetterci un ciclo di ottimizzazione da secondi/minuti con il solver che già abbiamo come "forward". |
| I5 | **Distanza dal bersaglio con scivolamento** | Da noi più semplice: query del punto più vicino su `wp.Mesh` (BVH Warp, su GPU) invece dell'MLS implicito. |
| I6 | **Cuciture come curve sul 3D con peso** | È esattamente lo strumento che manca per passare da "forme generate" a "forme progettate a pannelli" (immagini 1 e 2). |
| I7 | **Connessioni interne** come leva di forma | Il nostro `Membrane` fra due curve è già un pannello interno: va solo trattato anche come variabile del design inverso. |
| I8 | **Vincoli di fabbricazione dentro l'ottimizzazione** (lunghezze delle cuciture, bordi lisci) | Il cartamodello esportato è cucibile per costruzione, non corretto a valle. |
| I9 | **Appiattimento in due tempi** (bordi poi interno) | Inizializzazione robusta ed economica dei pannelli; basta per l'anteprima del cartamodello anche senza ottimizzazione. |
| I10 | **Infattibilità da segnalare presto** (piani, spigoli vivi) | Strumento di analisi: colorare sul bersaglio le zone dove la curvatura richiesta non è ottenibile solo con pressione. |
| I11 | Il paper **non gestisce il contatto** | Per strutture ibride e avvolgimenti (immagini 3 e 4) il contatto è indispensabile: qui il paper non ci aiuta, serve altra letteratura (§5). |

---

## 3. Le quattro immagini: cosa richiedono

| Img | Cosa si vede | Classe | Cosa serve al software |
|---|---|---|---|
| 1 | Scultura cellulare: nodi sferici e tubi che si diramano, genus alto, finestre trasparenti, molte cuciture visibili | **Volume gonfiato libero**, a pannelli | camera da mesh qualsiasi (c'è già), **cuciture/pannelli sul 3D**, materiali diversi per pannello (opaco/trasparente), **cartamodello** e design inverso. **[IPOTESI]** una sola camera o poche camere comunicanti. |
| 2 | Forma organica a lobi, pieghe profonde fra i lobi, grinze fini visibili | **Volume gonfiato libero** con concavità | design inverso con **connessioni interne/tiranti** per le gole fra i lobi, **modello rilassato** per le grinze, **auto-contatto** (i lobi si toccano). |
| 3 | Telo elastico appeso per punti, bordo rigido sagomato, decine di "gocce" pendenti con pesi | **Ibrido**: bordo che dà forma + membrana elastica caricata a gravità | **materiale iperelastico a grandi deformazioni** (stretch > 100 %), carichi puntuali/masse, sospensioni da punti, bordo-telaio. **[IPOTESI]** il bordo potrebbe essere un tubo gonfiato o un profilo rigido imbottito: va previsto in entrambi i modi. |
| 4 | Anelli/cerchi orizzontali avvolti da una manica di tessuto elastico che forma superfici a sella fra un anello e l'altro | **Ibrido**: elementi che danno forma + membrana avvolgente | **avvolgimento** (membrana chiusa attorno a un elemento, senza cuciture, che scivola), **contatto membrana–elemento con attrito**, pre-tensione, **form-finding** delle superfici a sella. Caso richiesto: **elemento in pressione completamente avvolto da membrana elastica**. **[IPOTESI]** nell'immagine gli anelli sembrano rigidi (alluminio); nel nostro caso possono essere tubi in pressione, che la membrana schiaccia un po'. |

| 5 | Anelli/archi incrociati (rigidi o in pressione) che si toccano, con membrana elastica tesa fra loro e verso punti a terra; bordi liberi a cuspide, superfici a sella | **Ibrido**: telaio di anelli + membrana pre-tesa | membrana attaccata a **più di due curve** e a punti, **bordi liberi** (eventualmente con cavo di bordo/orlo), form-finding a pre-tensione, contatto/giunto fra anelli che si incrociano, attacco **scorrevole** lungo l'anello. **[IPOTESI]** il telaio è un tubo rigido sottile; da noi può essere un tubo in pressione, che allora si flette sotto il tiro della membrana. |
| 6 | Superficie elastica di tipo "superficie minima" con molti fori, tesa fra punti e aste sottili | **Ibrido**: membrana pre-tesa sospesa per punti | membrana con **topologia qualsiasi (fori)**, **bordi liberi dei fori**, punti di tiro con cavi, form-finding. Nota fisica: un foro con bordo libero non può stare in equilibrio con tensione isotropa uniforme (sul bordo la tensione normale deve annullarsi), quindi attorno ai fori la tensione diventa anisotropa e la forma del foro dipende dal materiale: un modello "bolla di sapone" puro non basta, serve il materiale elastico vero (R2) o un orlo con cavo. **[IPOTESI]** i fori potrebbero avere un orlo rinforzato. |

Due famiglie emergono chiaramente:
- **Famiglia A — volumi gonfiati** (img 1–2, il paper): il problema centrale è *inverso*
  (forma → pannelli) con film poco estensibile.
- **Famiglia B — strutture ibride** (img 3–6): il problema centrale è *diretto ma più fisico*
  (grandi deformazioni elastiche, contatto, avvolgimento, pre-tensione), con un cartamodello
  "compensato" (il telo elastico si taglia più piccolo della forma finale).

---

## 4. Gap rispetto al nucleo attuale

Stato attuale (report di fase 1 e codice): membrana ortotropa St.Venant–Kirchhoff senza Poisson con
`buckling_ratio`; flessione a cerniera; cuciture punto-su-bordo e baricentriche; gas isotermo per
camera con rete di pompe/valvole; collider = solo suolo; ancoraggi = vertici bloccati; entità `Tube`,
`Shell`, `Membrane`, `Flap`, `Chamber`, `Anchor`. Nessun cartamodello, nessun design inverso.

| ID | Gap | Famiglia | Gravità | Note |
|---|---|---|---|---|
| **G-A** | **Grinze / tension field** corretto (stiramenti principali) e mappa di compressione | A, B | alta | oggi `buckling_ratio` per asse; ingrediente base del paper (I1–I3). |
| **G-B** | **Materiale iperelastico a grandi deformazioni** (Neo-Hookean / Mooney–Rivlin / Ogden, membrana incomprimibile, opzione ortotropa per maglia) | B | alta | St.VK non è affidabile oltre ~10–20 % e diventa instabile in compressione forte; la lycra lavora al 50–300 % **[IPOTESI: valori da verificare su schede tecniche]**. |
| **G-C** | **Contatto** membrana–camera, membrana–membrana, auto-contatto, con spessore e attrito | A (lobi), B (avvolgimento) | **critica per B** | oggi solo il suolo. Senza contatto niente avvolgimento, niente gonfiaggio da piatto, niente lobi che si toccano. |
| **G-D** | **Avvolgimento** come entità: manica/guaina chiusa attorno a un elemento, pre-tensione, scivolamento; e **tasca/guaina** (pocket) in cui un tubo è infilato | B | alta | caso esplicito di Jacopo. |
| **G-E** | **Cuciture e pannelli sul 3D** (rete di cuciture che divide una superficie in pannelli, ognuno con tessuto e direzione di trama) | A | alta | oggi le camere sono mesh generate senza pannelli. |
| **G-F** | **Appiattimento e cartamodello** (export 1:1, margini di cucitura, compensazione) | A, B | alta | M4 del piano, non iniziata. |
| **G-G** | **Design inverso** (bersaglio → pannelli), con connessioni interne | A | alta | A08 del piano. |
| **G-H** | **Elementi 1D e carichi**: tiranti/cavi solo-trazione, aste/anelli rigidi o elastici, giunti fra anelli che si incrociano, masse puntuali, sospensioni | B (img 3–6) | media | il piano li cita (tiranti), il nucleo non li ha. |
| **G-M** | **Membrana con bordo qualsiasi**: attaccata a N curve e a punti, bordi liberi con o senza cavo/orlo, fori; attacco scorrevole lungo un anello | B (img 4–6) | alta | oggi `Membrane` va da una curva a un'altra (o con un bordo libero), con topologia a striscia. |
| **G-I** | **Form-finding** di membrane pre-tese (superfici minime / densità di forza) come stato iniziale dei teli fra elementi | B | media | oggi il riposo dei teli è la superficie rigata iniziale. |
| **G-J** | **Analisi di fattibilità** della forma bersaglio | A | bassa | I10. |
| **G-K** | **Materiali diversi per pannello** sulla stessa camera (es. finestre trasparenti) | A | bassa | `face_fabric` esiste già nel modello compilato: serve esporlo nel documento. |
| **G-L** | **Grinze fini risolte** (pieghe vere, img 2) | A | bassa | solo tier *reference*: mesh fine + flessione; oppure resa grafica guidata dal campo di compressione. |

---

## 5. Letteratura complementare (da leggere nelle fasi indicate)

- Skouras et al., *Computational Design of Rubber Balloons*, Eurographics 2012
  ([PDF](https://la.disneyresearch.com/wp-content/uploads/Computational-Design-of-Rubber-Balloons-Paper.pdf)) —
  stesso gruppo, **design inverso con materiale iperelastico** (forma a riposo di un palloncino di
  gomma): è il ponte fra il paper del 2014 e la famiglia B. → fasi R2, R6.
- Panetta et al., *Computational Inverse Design of Surface-based Inflatables*, SIGGRAPH 2021
  ([EPFL](https://infoscience.epfl.ch/record/288145)) — due fogli saldati lungo curve; ottimizzazione
  delle linee di saldatura per una superficie bersaglio. Utile per pannelli "a cuscino" e drop-stitch (U4).
- Cutting pattern di strutture a membrana sostenute da telai e pneumatiche
  ([arXiv 1712.04598](https://arxiv.org/pdf/1712.04598)) — compensazione del cartamodello per membrane
  pre-tese: è il caso dell'immagine 4. → fase R7.
- Strutture pneumatiche ibride (tesi TU Wien, Kirsten 2015,
  [PDF](https://repositum.tuwien.at/bitstream/20.500.12708/4941/2/Kirsten%20Clive%20Edward%20-%202015%20-%20Pneumatic%20hybrid%20structure%20a%20prototypical%20quick...pdf)) — tubi in pressione + membrana. → fase R5.
- Contatto: **[IPOTESI da verificare]** VBD (Chen et al., 2024) include già collisioni con penalità e
  un limite di passo per evitare penetrazioni; per il tier *reference* si può valutare un approccio a
  barriera (IPC per codimensionali). Da confrontare con DAT già citato per nedo.

---

## 6. Proposta di roadmap (da aggiungere a PLAN.md §7)

Principi: (1) prima la fisica che serve a **entrambe** le famiglie (grinze, contatto); (2) poi le due
famiglie in parallelo; (3) ogni fase ha una **scena d'oro** con risultato analitico o confrontabile;
(4) la simulazione può essere lenta: si spende in correttezza.

| Fase | Contenuto | Dipende da | Scena d'oro / accettazione | Taglia **[IPOTESI]** |
|---|---|---|---|---|
| **R1** Tension field | energia rilassata a stiramenti principali (slack/wrinkled/taut, raccordo C¹) per film quasi inestensibili, Hessiana PSD per VBD; mappa "grinze" (direzione e intensità della compressione) in `read()` e nella UI; `buckling_ratio` resta come opzione legacy | — | **G13** trave gonfiabile a sbalzo: momento di grinza `M_w = π p r³/2` (±10 %); **G14** cuscino quadrato (2 pannelli piani cuciti): spessore al centro e accorciamento dei lati contro valori di letteratura; gradiente vs differenze finite | M |
| **R2** Iperelastico | membrana incomprimibile Neo-Hookean, Mooney–Rivlin, Ogden; opzione ortotropa per maglia; preset "lycra/spandex" con `TODO(source)`; rilassamento tension field anche qui | R1 (struttura dei kernel) | **G15** palloncino sferico Neo-Hookean: curva pressione–stiramento analitica e **massimo di pressione a λ = 7^{1/6} ≈ 1,383** (solver in controllo di volume per superare il punto limite) | M |
| **R3** Contatto | contatto punto–triangolo e spigolo–spigolo con BVH Warp (`wp.Mesh`/hash grid), spessore, attrito; auto-contatto; nello stesso grafo CUDA; tier reference con passo limitato anti-penetrazione | — | **G16** sfera premuta su piano/sfera (area di contatto vs pressione: `F = Δp · A`); **G17** nessuna compenetrazione in un "sacchetto" che si sgonfia; costo misurato per 20k vertici | L |
| **R4** Avvolgimento | entità `Wrap` (manica chiusa o aperta generata con offset attorno a un `Tube`/`Shell`, pre-stiramento, estremità libere o cucite) e `Sleeve/Pocket` (tubo infilato in una guaina di tessuto: vincolo di scivolamento sulla superficie, economico, senza contatto generale) | R2, R3 | **G18** sfera in pressione avvolta da manica elastica: equilibrio `p_int − p_contatto` coerente con `T = p r/2` della manica, riduzione di volume prevista dalla legge del gas; **G19** tubo in guaina che scivola assialmente senza attrito | M |
| **R5** Elementi 1D e carichi | tiranti/cavi solo-trazione, anelli/aste (rigidi o elastici a flessione), masse puntuali, sospensioni da punti; demo "img 3" (telo elastico appeso con pesi) e "img 4" (anelli in pressione avvolti da manica) | R2, R4 | **G20** catenaria di un cavo; **G21** telo elastico circolare con massa centrale (freccia vs soluzione assialsimmetrica) | M |
| **R6** Pannelli e cartamodello | rete di cuciture disegnata sul 3D (spline proiettate), divisione in pannelli con tessuto e direzione di trama; rimesh conforme alle cuciture; appiattimento in due tempi (bordi → interno, poi ARAP/LSCM come alternativa); mappa di distorsione; export DXF/SVG/PDF 1:1 con margini; **"andata e ritorno"**: simulare dai pannelli piani cuciti e confrontare col bersaglio | R1, R3 (gonfiaggio da piatto) | criteri G6 del piano (cilindro/cono esatti, calotta ≤ 2 % d'area); distanza di Hausdorff bersaglio↔gonfiato riportata | L |
| **R7** Design inverso v0 → v2 | **v0** compensazione iterativa: simula, misura lo scarto per triangolo, correggi la metrica a riposo (economico, funziona anche per teli elastici pre-tesi, famiglia B); **v1** gradiente aggiunto: `∂E/∂X = −λᵀ ∂f/∂X` con `K λ = ∂E/∂x` risolto con CG su prodotti Hessiana·vettore (Warp `Tape` o Hessiane analitiche); **v2** SQP alla Skouras su (x, X) con scivolamento delle cuciture, termini di fabbricazione e connessioni interne | R6 (v0 anche dopo R2) | sfera, orsacchiotto-like (forma pubblica a scelta), forma "img 1" semplificata: errore medio < 2 % del diametro; lunghezze delle cuciture uguali < 0,1 % | XL |
| **R5b** Membrane a bordo libero | `Membrane` generalizzata: contorno fatto di tratti attaccati a curve (anche più di due, anche su anelli diversi), tratti fissati a punti, tratti liberi o con cavo di bordo; fori; generazione della mesh da contorno (triangolazione vincolata); attacco scorrevole lungo un anello | R5 | **G23** bordo libero con cavo in membrana a tensione isotropa σ: arco di cerchio con raggio `R = S/σ` (S = tiro del cavo); **G24** lastra tesa con foro circolare: concentrazione di tensione tangenziale ≈ 2σ sul bordo (soluzione di Kirsch, caso biassiale uguale) | M |
| **R8** Form-finding e fattibilità | stato iniziale dei teli fra elementi come superficie a pre-tensione uniforme (densità di forza / superficie minima) e poi rilassamento con il materiale reale; mappa di fattibilità del bersaglio (zone piane, spigoli vivi, concavità senza connessioni interne) | R2, R5 / R7 | **G22** catenoide fra due anelli (raggio della gola analitico) — è anche il "modulo" delle immagini 4 e 5; superficie di Scherk/Schwarz come prova di topologia con fori (img 6) | M |

**Ordine raccomandato.** R1 → R2 → R3 → R4 → R5 → R5b (famiglia B completa, è la parte che il nucleo oggi
non sa fare affatto) e, appena R1 e R3 ci sono, R6 → R7 in parallelo (famiglia A). R8 alla fine.
**[IPOTESI]** Con un agente per fase, R1–R2 in una sessione ciascuno; R3 è la fase più rischiosa
(stabilità di VBD con contatto e camere sigillate: è il problema dei "modi globali" già visto col gas).

**Effetti su documento e UI.**
- Documento: `Fabric.model ∈ {stvk, tension_field, neo_hookean, mooney_rivlin, ogden}`;
  nuove entità `Seam`, `Panel`, `Wrap`, `Sleeve`, `Cable`, `Rod`, `Joint`, `PointMass`, `Target`; `Membrane` con contorno generico (tratti attaccati / fissi / liberi / con cavo) e fori.
- UI: mappa grinze; strumento "disegna cucitura" sul 3D; vista pattern collegata al cartamodello
  reale; pannello Target con pesi σ per cucitura; vista "fattibilità".
- Contratti: `read()` aggiunge il campo di compressione per faccia e le forze di contatto.

---

## 7. Ipotesi e domande aperte

1. **[IPOTESI]** I numeri di materiale (lycra, PVC) non hanno fonte: in R2 si chiede una scheda tecnica
   o una prova di trazione semplice fatta da Jacopo.
2. **[IPOTESI]** Il modello rilassato del paper presuppone film quasi inestensibili; per la lycra il
   rilassamento serve comunque (le grinze ci sono), ma con energia iperelastica sotto.
3. **[IPOTESI]** Gli anelli delle immagini 4 e 5, il bordo dell'immagine 3 e le aste dell'immagine 6 sono rigidi nelle foto; il
   software li tratterà sia come tubi in pressione sia come aste.
4. Domanda per Jacopo: la priorità fra famiglia A (cartamodelli di volumi) e famiglia B (ibride con
   avvolgimento) — la roadmap propone B prima perché il nucleo non ha nessuno dei suoi ingredienti.
5. Domanda: l'avvolgimento serve **con attrito** (la manica resta dove la metti) o basta lo
   scivolamento libero? Il secondo è molto più economico (`Sleeve`, R4) del contatto generale.
