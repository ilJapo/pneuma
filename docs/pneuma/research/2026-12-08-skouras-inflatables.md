# Skouras et al., *Designing Inflatable Structures* — insight, gap e roadmap per Pneuma

> Data: 2026-12-08 · Stato: **v2 — decisioni D10/D11 di Jacopo incluse, roadmap riportata in PLAN.md §7.1** · Base: branch di integrazione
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

## 3. Le sei immagini: cosa richiedono

| Img | Cosa si vede | Classe | Cosa serve al software |
|---|---|---|---|
| 1 | Scultura cellulare: nodi sferici e tubi che si diramano, genus alto, finestre trasparenti, molte cuciture visibili | **Volume gonfiato libero**, a pannelli | camera da mesh qualsiasi (c'è già), **cuciture/pannelli sul 3D**, materiali diversi per pannello (opaco/trasparente), **cartamodello** e design inverso. **[IPOTESI]** una sola camera o poche camere comunicanti. |
| 2 | Forma organica a lobi, pieghe profonde fra i lobi, grinze fini visibili | **Volume gonfiato libero** con concavità | design inverso con **connessioni interne/tiranti** per le gole fra i lobi, **modello rilassato** per le grinze, **auto-contatto** (i lobi si toccano). |
| 3 | Telo elastico appeso per punti, bordo rigido sagomato, decine di "gocce" pendenti con pesi | **Ibrido**: bordo che dà forma + membrana elastica caricata a gravità | **materiale iperelastico a grandi deformazioni** (stretch > 100 %), carichi puntuali/masse, sospensioni da punti, bordo-telaio. **[IPOTESI]** il bordo potrebbe essere un tubo gonfiato o un profilo rigido imbottito: va previsto in entrambi i modi. |
| 4 | Anelli/cerchi orizzontali avvolti da una manica di tessuto elastico che forma superfici a sella fra un anello e l'altro | **Ibrido**: elementi che danno forma + membrana avvolgente | **avvolgimento** (membrana chiusa attorno a un elemento, senza cuciture, che scivola), **contatto membrana–elemento con attrito**, pre-tensione, **form-finding** delle superfici a sella. Caso richiesto: **elemento in pressione completamente avvolto da membrana elastica**. **[IPOTESI]** nell'immagine gli anelli sembrano rigidi (alluminio); nel nostro caso possono essere tubi in pressione, che la membrana schiaccia un po'. |

| 5 | Anelli/archi incrociati (rigidi o in pressione) che si toccano, con membrana elastica tesa fra loro e verso punti a terra; bordi liberi a cuspide, superfici a sella | **Ibrido**: telaio di anelli + membrana pre-tesa | membrana attaccata a **più di due curve** e a punti, **bordi liberi** (eventualmente con cavo di bordo/orlo), form-finding a pre-tensione, contatto/giunto fra anelli che si incrociano, attacco **scorrevole** lungo l'anello. **[IPOTESI]** il telaio è un tubo rigido sottile; da noi può essere un tubo in pressione, che allora si flette sotto il tiro della membrana. |
| 6 | Superficie elastica di tipo "superficie minima" con molti fori, tesa fra punti e aste sottili | **Ibrido**: membrana pre-tesa sospesa per punti | membrana con **topologia qualsiasi (fori)**, **bordi liberi dei fori**, punti di tiro con cavi, form-finding. Nota fisica: un foro con bordo libero non può stare in equilibrio con tensione isotropa uniforme (sul bordo la tensione normale deve annullarsi), quindi attorno ai fori la tensione diventa anisotropa e la forma del foro dipende dal materiale: un modello "bolla di sapone" puro non basta, serve il materiale elastico vero (F2) o un orlo con cavo. **[IPOTESI]** i fori potrebbero avere un orlo rinforzato. |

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
  gomma): è il ponte fra il paper del 2014 e la famiglia B. → fasi F2, F9.
- Panetta et al., *Computational Inverse Design of Surface-based Inflatables*, SIGGRAPH 2021
  ([EPFL](https://infoscience.epfl.ch/record/288145)) — due fogli saldati lungo curve; ottimizzazione
  delle linee di saldatura per una superficie bersaglio. Utile per pannelli "a cuscino" e drop-stitch (U4).
- Cutting pattern di strutture a membrana sostenute da telai e pneumatiche
  ([arXiv 1712.04598](https://arxiv.org/pdf/1712.04598)) — compensazione del cartamodello per membrane
  pre-tese: è il caso delle immagini 4–6. → fase F7.
- Strutture pneumatiche ibride (tesi TU Wien, Kirsten 2015,
  [PDF](https://repositum.tuwien.at/bitstream/20.500.12708/4941/2/Kirsten%20Clive%20Edward%20-%202015%20-%20Pneumatic%20hybrid%20structure%20a%20prototypical%20quick...pdf)) — tubi in pressione + membrana. → fasi F4–F5.
- Contatto: **[IPOTESI da verificare]** VBD (Chen et al., 2024) include già collisioni con penalità e
  un limite di passo per evitare penetrazioni; per il tier *reference* si può valutare un approccio a
  barriera (IPC per codimensionali). Da confrontare con DAT già citato per nedo.

---

## 6. Roadmap (riportata in PLAN.md §7.1)

**Decisioni di Jacopo (2026-12-08):** **D10** si parte dalla **famiglia B** (strutture ibride);
**D11** la manica/guaina **scivola liberamente** (niente attrito). Conseguenza: per la famiglia B
basta un contatto **unilaterale senza attrito** fra membrane e corpi designati (F3), molto più
economico del contatto generale; l'auto-contatto con attrito passa alla famiglia A (F8).

Sigle: le fasi si chiamano **F1…F9** (le sigle `R1…R7` del piano sono già usate per i filoni di
ricerca); le nuove scene d'oro continuano la numerazione del piano da **G13**.

Principi: (1) prima la fisica che serve alla famiglia B; (2) ogni fase ha una **scena d'oro** con
risultato analitico; (3) la simulazione può essere lenta: si spende in correttezza.

### Famiglia B — strutture ibride (milestone **M2b**)

| Fase | Contenuto | Dipende da | Scena d'oro / accettazione | Agenti | Taglia **[IPOTESI]** |
|---|---|---|---|---|---|
| **F1** Tension field | energia rilassata a stiramenti principali (slack/wrinkled/taut, raccordo C¹) con Hessiana PSD per VBD; mappa "grinze" (direzione e intensità della compressione) in `read()` e nella UI; `buckling_ratio` resta come opzione legacy | — | **G05** (già nel piano) col nuovo modello; **G13** cuscino quadrato (2 pannelli piani cuciti): spessore al centro e accorciamento dei lati contro letteratura; gradiente vs differenze finite | A03, A11 | M |
| **F2** Iperelastico | membrana incomprimibile Neo-Hookean, Mooney–Rivlin, Ogden; opzione ortotropa per maglia; preset "lycra/spandex" con `TODO(source)`; rilassamento tension field anche qui | F1 (struttura dei kernel) | **G14** palloncino sferico Neo-Hookean: curva pressione–stiramento analitica `p ∝ λ⁻¹ − λ⁻⁷` e **massimo a λ = 7^{1/6} ≈ 1,383** (camera in controllo di volume per superare il punto limite) | A03, A01 | M |
| **F3** Contatto senza attrito | contatto **unilaterale** membrana ↔ corpi designati (camere, tubi, anelli) con BVH Warp (`wp.Mesh`), spessore/offset, nessun attrito (D11); nello stesso grafo CUDA; stabilità con camere sigillate | — | **G15** sfera in pressione avvolta da manica elastica: pressione di contatto `p_c = 2T_m/R` (T_m tensione della manica) e volume coerente con la legge del gas; nessuna compenetrazione; costo misurato a 20k vertici | A05a | M–L |
| **F4** Avvolgimento | entità `Wrap` (manica chiusa o aperta generata con offset attorno a un `Tube`/`Shell`, pre-stiramento, estremità libere o cucite; usa F3) e `Sleeve` (tubo infilato in una guaina: vincolo bilaterale di scivolamento sulla superficie del tubo, senza contatto generale) | F2, F3 | **G16** tubo in guaina: forza assiale residua ≈ 0 (scivolamento libero) e tensione circonferenziale della guaina coerente con il diametro del tubo | A01, A02 | M |
| **F5** Elementi 1D e carichi | cavi/tiranti solo-trazione, anelli/aste (rigidi o elastici a flessione), giunti fra anelli che si incrociano, masse puntuali, sospensioni da punti | F2 | **G17** catenaria di un cavo; **G18** telo circolare pre-teso con carico centrale su disco r₀: freccia al bordo del disco `F/(2πT)·ln(R/r₀)` (piccoli spostamenti) | A03, A01, A02 | M |
| **F6** Membrane a bordo libero | `Membrane` generalizzata: contorno fatto di tratti attaccati a curve (anche più di due, su anelli diversi), tratti fissati a punti, tratti liberi o con cavo di bordo; fori; mesh da contorno (triangolazione vincolata); attacco scorrevole lungo un anello | F5 | **G19** bordo con cavo in membrana a tensione isotropa σ: arco di cerchio di raggio `R = S/σ` (S = tiro del cavo); **G20** telo teso con foro circolare: tensione tangenziale ≈ 2σ sul bordo (Kirsch, biassiale uguale) | A01, A02 | M |
| **F7** Form-finding e cartamodello elastico | stato iniziale dei teli fra elementi come superficie a pre-tensione uniforme (densità di forza / superficie minima), poi rilassamento col materiale reale; **compensazione** del cartamodello per teli elastici (il taglio è più piccolo della forma finale); appiattimento ed export dei teli | F2, F6 | **G21** catenoide fra due anelli coassiali (gola da `h = 2r₀·acosh(R/r₀)`); **G22** superficie di Scherk `z = ln(cos y / cos x)` (errore di quota); demo delle immagini 3–6 | A03, A05a, A08 | M–L |

**Ordine:** F1 → F2 → (F3 in parallelo) → F4 → F5 → F6 → F7. F3 è la fase più rischiosa
(stabilità di VBD con contatto e camere sigillate: è il problema dei "modi globali" già visto col gas).

### Famiglia A — volumi gonfiati a pannelli (dentro **M4**)

| Fase | Contenuto | Dipende da | Scena d'oro / accettazione | Agenti | Taglia **[IPOTESI]** |
|---|---|---|---|---|---|
| **F8** Pannelli, cartamodello, auto-contatto | rete di cuciture disegnata sul 3D (spline proiettate), divisione in pannelli con tessuto e direzione di trama per pannello; rimesh conforme alle cuciture; appiattimento in due tempi (bordi → interno; ARAP/LSCM come alternativa); mappa di distorsione; export DXF/SVG/PDF 1:1 con margini; **auto-contatto generale con attrito** (lobi che si toccano, gonfiaggio da piatto); **"andata e ritorno"**: simulare dai pannelli piani cuciti e confrontare col bersaglio | F1, F3 | **G12** (già nel piano); **G23** sacchetto che si sgonfia senza compenetrazioni; distanza di Hausdorff bersaglio↔gonfiato riportata | A02, A05a, A08, A10 | L |
| **F9** Design inverso | **v0** compensazione iterativa (simula, misura lo scarto per triangolo, correggi la metrica a riposo); **v1** gradiente aggiunto `∂E/∂X = −λᵀ ∂f/∂X` con `K λ = ∂E/∂x` risolto con CG su prodotti Hessiana·vettore; **v2** SQP alla Skouras su (x, X) con scivolamento delle cuciture, termini di fabbricazione e connessioni interne; mappa di fattibilità del bersaglio | F8 | **G24** sfera e due forme libere (una ispirata all'immagine 1, semplificata): errore medio < 2 % del diametro; lunghezze delle cuciture uguali < 0,1 % | A08 | XL |

**Effetti su documento e UI.**
- Documento: `Fabric.model ∈ {stvk, tension_field, neo_hookean, mooney_rivlin, ogden}`;
  nuove entità `Wrap`, `Sleeve`, `Cable`, `Rod`, `Joint`, `PointMass` (famiglia B) e `Seam`, `Panel`,
  `Target` (famiglia A); `Membrane` con contorno generico (tratti attaccati / fissi / liberi / con
  cavo) e fori.
- UI: mappa grinze; strumenti "avvolgi", "guaina", "cavo", "bordo libero"; vista del cartamodello
  compensato; poi (A) "disegna cucitura" sul 3D e pannello Target con pesi σ.
- Contratti: `read()` aggiunge il campo di compressione per faccia e le forze di contatto.

---

## 7. Ipotesi e domande aperte

1. **[IPOTESI]** I numeri di materiale (lycra, PVC) non hanno fonte: in F2 serve una scheda tecnica
   o una prova di trazione semplice.
2. **[IPOTESI]** Il modello rilassato del paper presuppone film quasi inestensibili; per la lycra il
   rilassamento serve comunque (le grinze ci sono), ma con energia iperelastica sotto.
3. **[IPOTESI]** Gli anelli delle immagini 4 e 5, il bordo dell'immagine 3 e le aste dell'immagine 6
   sono rigidi nelle foto; il software li tratterà sia come tubi in pressione sia come aste.
4. ~~Priorità A o B~~ → **D10: famiglia B prima.**
5. ~~Manica con attrito o scorrevole~~ → **D11: scorre liberamente.** Se in futuro servisse
   l'attrito, si aggiunge al contatto di F8.
6. **[IPOTESI]** Taglie delle fasi stimate a occhio, come quelle del piano.
