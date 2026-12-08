# Pneuma — piano multi-agente per modellare strutture gonfiabili (coste gonfiabili + tessuto)

> **Stato:** bozza v0.2 (app standalone) da approvare · **Data:** 2026-12-08 · **Branch di integrazione:** `claude/inflatable-structures-modeling-xbbu0f`
> **Nome in codice:** *Pneuma* (provvisorio: pacchetto `pneuma`, app `pneuma_app`, front-end Blender opzionale `pneuma_blender`; si cambia con un find-and-replace)
> **Lingua:** piano in italiano; codice, UI e manuale utente in inglese (come `README.md`) — vedi decisione D5.
>
> **v0.2 (2026-12-08) — risposte dell'utente:** D1 = Linux (Omarchy) + NVIDIA · D2 = progettare e simulare strutture complesse fatte di **più camere d'aria collegate da lembi di tessuto** · D7 = host sbloccati dall'utente · **il software può essere standalone: non serve la compatibilità con Blender in tempo reale.** Cosa cambia: l'app è **standalone e in-process** (A09–A12 ridefiniti), Blender diventa un **front-end opzionale** (A15, onda 5, D9), il caso guida è **U7**, il toolkit UI si sceglie con lo spike **A10.S0** (D8). Invariati: nucleo fisico (A01–A08), contratti, gate di fisica G1–G4, G6.
>
> **v0.3 (2026-12-08) — strutture ibride.** Dopo l'analisi di Skouras et al. 2014 e di sei immagini di riferimento (`research/2026-12-08-skouras-inflatables.md`) entrano due nuovi casi guida: **U8** strutture ibride (elementi in pressione che danno forma + membrane elastiche, avvolgimento, bordi liberi) e **U9** volumi gonfiati liberi a pannelli. Decisioni di Jacopo: **D10** si parte dalla famiglia ibrida (U8, milestone **M2b**), **D11** la manica/guaina scorre liberamente (contatto senza attrito). Roadmap in fasi **F1…F9** in §7.1, scene d'oro **G13…G24** in §8.2, gate **G8**.
>
> **Nota (2026-12-08).** Il codice dell'add-on Live Nodes (`livenodes/`, demo, manuali, `tests/run_tests.py`) è stato rimosso dal repo perché non serve a Pneuma; resta nella cronologia git (commit `c282ac8`). Il ponte Live Nodes (ex A15 parte B, gate G11) è annullato.

---

## 0. Come leggere questo documento

| Chi sei | Leggi |
|---|---|
| Tu (decisioni) | §1 → §2 → §3 → §6 → §9 → §10 |
| Un sub-agent | §0–§5 di questo file + `CONTRACTS.md` + il tuo brief in `agents/` |
| Chi vuole le fonti | `RESEARCH.md` (cosa è verificato, cosa no, link) |

File della cartella `docs/pneuma/`:

- `PLAN.md` — questo file: visione, architettura, ondate di lavoro, gate, rischi.
- `CONTRACTS.md` — contratti condivisi tra agenti (unità, assi, array del modello, API del solver, nomi dei canali).
- `RESEARCH.md` — ricerca con fonti, formule verificate numericamente, elenco di ciò che **non** ho potuto verificare.
- `agents/A00…A15-*.md` — un brief autosufficiente per ogni sub-agent; `agents/R-research-tracks.md` — filoni di ricerca opzionali.
- `research/` — script usati in pianificazione e riutilizzabili dagli agenti (`verify_formulas.py`, `warp_cpu_bench.py`, `env_probe.sh`).
- `adr/` e `requests/` — decisioni architetturali e richieste di cambio contratto (all'inizio vuote).

**Convenzione delle sigle:** agenti `A00…A15` · gate `G0…G7` (una cifra) · scene d'oro `G01…G24` (due cifre) · decisioni per te `D1…D11` · domande aperte sui contratti `Q1…Q10` (in fondo a `CONTRACTS.md`) · filoni di ricerca `R1…R7` · fasi di forma `F1…F9` (§7.1) · casi d'uso `U1…U9` · milestone `M0…M5` (+ `M2b`).

---

## 1. Risposta breve: sono in grado di crearlo?

**Sì, ma come programma a fasi** (stima grezza: ≈ 40–65 sessioni-agente in totale, ≈ 10–15 in serie sul cammino critico fino a M2), non come un'unica consegna. Punti chiave emersi dalla ricerca:

1. **`nedo` non è un algoritmo di fluidodinamica.** È il *Neural Deformable Optimizer* (Zhou, Zhou, Cao, Macklin, Chen; Apache-2.0): una piccola rete a grafo (width 96, depth 1) che, dato il **gradiente** del potenziale incrementale di un passo di Eulero implicito, propone l'aggiornamento di ogni vertice. Risolve la parte *strutturale* (tessuto, cuciture, contatti). Funziona **solo su Linux + GPU NVIDIA (CUDA 12)** e il repo pubblico è una versione "semplificata" **senza codice di training**.
2. **La rete vede solo il gradiente**, non la forma dell'energia (il README lo mostra con cuciture e volumetrico "unseen"). Quindi possiamo aggiungere energie nuove — pressione del gas, tessuto ortotropo, vento — *sommando i loro gradienti*, con lo stesso schema a "wrapper" già usato da `StitchEnergy`/`TetEnergy`. Questo è il modo in cui "combiniamo" nedo con la fluidodinamica.
3. **La fluidodinamica la scelgo tutta "di frontiera" in entrambi i sensi** (all'avanguardia *e* boundary-only): nessuna griglia d'aria. Gas interno = camere concentrate + rete di orifizi; vento = modelli sulla sola superficie (Newtoniano → Vortex Step Method → pannelli/BEM → Monte Carlo grid-free come ricerca). Dettagli in §4.7.
4. **Differenziatore di mercato:** CLO3D/Marvelous Designer hanno un parametro *Pressure* per pattern (carico normale, non un volume di gas); PhysX usa un vincolo di volume target; il software per membrane tese è a stadi (form-finding → analisi → cartamodello); Skouras et al. (2014) è offline. Non ho trovato un CAD commerciale per tende ad aste gonfiabili. Pneuma unisce **gas fisico a camere + coste + tessuto + UI da software tessile + tempo reale**.
5. **Rischi reali** (non cosmetici): rigidità dei teli tecnici molto maggiore di quella dei tessuti d'addestramento di nedo; i *modi globali* (pressione, travi rigide) convergono lentamente con solver locali; nedo è solo NVIDIA; il paper non era raggiungibile dalla sandbox. Per questo c'è un **baseline classico (VBD in Warp, anche CPU)** e un **gate di decisione su nedo (G3)**.
6. **Cosa non posso fare da qui:** provare nedo (il container non ha GPU), giudicare l'usabilità dell'interfaccia senza una finestra, calibrare su tessuti/pressioni reali. Il piano lo assegna a te o a una macchina con GPU (A06, §10).

**Già verificato nel container di pianificazione** (4 vCPU, 15 GB, Python 3.13, senza GPU): `bpy 5.3.0` e `warp-lang 1.20` si installano; un kernel di gradiente di membrana su Warp-CPU costa ≈ 0,9 ms per 22,5k vertici (scatter) e ≈ 3 ms (gather). Quindi i sub-agent possono sviluppare e testare in container cloud tutto tranne nedo.

---

## 2. Il prodotto

### 2.1 In una riga
Un'applicazione **standalone** (Python + Warp/CUDA; Blender è solo un front-end opzionale, A15) che permette di **progettare, gonfiare e simulare** (interattivo, non necessariamente in tempo reale) strutture fatte di **più camere/coste gonfiabili collegate da lembi di tessuto teso**, controllando **forma** ed **elasticità**, con un flusso di lavoro e un'interfaccia ispirati ai software per tessile (pattern 2D ↔ 3D, preset di tessuto, mappe di tensione). Il controllo dal vivo (OSC/MIDI) è opzionale.

### 2.2 Casi d'uso guida (servono da test d'integrazione)

| ID | Caso | Che cosa esercita |
|---|---|---|
| **U7** | **Struttura complessa a più camere collegate da lembi di tessuto** (**caso guida**, D2): reti di camere, lembi fra camere, gonfiaggio sequenziale | reti pneumatiche, lembi cuciti a coste diverse, forma ed elasticità, mappa di tensione dei lembi |
| U1 | Tenda ad archi: 3–6 coste gonfiabili + teli + tiranti | coste, cuciture, ancoraggi, camere con valvola, mappa di tensione |
| U2 | Ala/aquilone LEI (tubo d'attacco + puntoni + canopy) in vento | aero VSM, deformazione sotto carico, validazione su letteratura |
| U3 | Arco/porta gonfiabile da evento (gonfiaggio sequenziale) | rete pneumatica (pompa→valvole→camere), gonfiaggio da pieghe |
| U4 | Materasso/pannello drop-stitch (due strati + tiranti interni) | saldature, tether interni, camere piatte |
| U5 | Scultura/costume gonfiabile su avatar animato | collisioni, attacchi al corpo, pressione |
| U6 | Performance live: pressione e vento pilotati da MIDI/OSC (priorità bassa, D2) | A12 (OSC/MIDI diretti), latenza |
| **U8** | **Struttura ibrida** (D10, prossima priorità): tubi/anelli in pressione o rigidi che danno forma + membrane elastiche (lycra) tese fra loro e a punti, con bordi liberi, fori, pesi; incluso un elemento in pressione **completamente avvolto** da una manica elastica che scorre libera (D11) | materiale iperelastico, tension field, contatto senza attrito, `Wrap`/`Sleeve`, cavi e masse, form-finding, cartamodello compensato (F1–F7) |
| U9 | Volume gonfiato libero a pannelli (sculture cellulari, forme a lobi) | cuciture sul 3D, pannelli, auto-contatto, design inverso forma → cartamodello (F8–F9) |

### 2.3 Controllo di forma ed elasticità

| Leva | Parametri | Effetto fisico | Dove si controlla |
|---|---|---|---|
| **Forma** | pressione/volume target per camera | carico normale ∝ ∂V/∂x | pannello Camere, controllo `chamber.<n>.target` (UI, OSC/MIDI) |
| | spina, raggio r(s), sezione delle coste | geometria del tubo | strumento Airbeam (spina con raggio per punto) / JSON |
| | contorno dei pannelli, direzione ordito/trama, "ease" delle cuciture | lunghezze a riposo → forma gonfiata | editor pattern 2D |
| | tiranti, ancoraggi, pin, collider | vincoli geometrici | strumenti 3D |
| | forma bersaglio (fitting) | ottimizzazione di pressioni/pattern (A08) | pannello "Target" |
| **Elasticità** | rigidezza ordito/trama/taglio (N/m), limite di allungamento | membrana ortotropa + limitatore | pannello Tessuto (preset) |
| | flessione ordito/trama/bias, "buckling" | pieghe/grinze | pannello Tessuto |
| | pre-tensione e ease | stato di riposo | pannello Tessuto/Cuciture |
| | comprimibilità del gas (isotermo ↔ adiabatico), temperatura | rigidezza della camera | pannello Camere |
| | smorzamento, attrito | dinamica | pannello Tessuto |
| | **scala di rigidezza live** (×) | trucco per tempo reale ("efficienza non precisione") | slider Qualità/Elasticità |

### 2.4 Non-obiettivi
Niente certificazione strutturale, niente CFD accurata (RANS/LES), niente garanzia di tolleranze di fabbricazione, niente multi-utente, niente mobile. Il target è **progettazione interattiva e look/forma credibili**, con precisione "ingegneristica di massima" dove le formule chiuse lo permettono (§8.2).

### 2.5 Metriche di successo
(1) Test analitici G01–G12 entro tolleranza (§8.2). (2) Budget di prestazioni dei tier Draft/Interactive (§4.6) misurato, non assunto. (3) Un utente nuovo completa U1 (tenda a 3 coste) in < 15 min con il manuale. (4) Un pattern appiattito di un cilindro/cono si esporta in scala 1:1 con errore di lunghezza < 0,1 %. (5) Una manopola MIDI cambia la pressione di una camera con latenza percepita < 100 ms.

---

## 3. Ricerca: cosa abbiamo imparato (sintesi — fonti in `RESEARCH.md`)

### 3.1 nedo (letto il codice; il paper non era raggiungibile)
- **Interfaccia fondamentale:** `Energy.gradient(candidate, inertial, current, …) → (N,3)`; la rete riceve per vertice 9 canali (gradiente, gradiente precedente, aggiornamento precedente; normalizzati con RMS dei vertici liberi e soft-clip `10·tanh(x/10)`), fa **un** passaggio di media sui vicini del grafo di mesh, e produce direzione (`tanh`) × passo per-asse (`exp(log_scale)`), con il passo regolato da un controllore globale sulla media dei feature (pooling).
- **Solver:** Eulero all'indietro, `dt = 1/300`, 30 iterazioni/passo, inizializzazione "adaptive" presa da VBD, **DAT** (Divide-and-Truncate, da Newton) per collisioni senza penetrazioni, grafi CUDA, inferenza fusa in 4 kernel Triton (solo `width=96, depth=1`).
- **Energie presenti:** inerzia, stiramento isotropo (`μ/2(‖F‖²−2J)+κ/2(J−1)²`), flessione a cerniera, gravità (**asse Y cablato**: `gravity*mass*x[i][1]`), contatto corpo/stoffa con attrito, **cuciture punto-su-bordo** (`i = j + r(k−j)`, pannelli non conformi) e attacchi al corpo, Neo-Hookean volumetrico su tetraedri.
- **Addestramento:** checkpoint 456 KB, auto-supervisionato, 500k passi su 15 capi + 56 sequenze di moto, 98 min su RTX 4090 (dal README). Il codice di training **non è pubblicato**.
- **Requisiti:** Linux + NVIDIA CUDA 12; `environment.yml` fissa Python 3.14.8, torch 2.14.1+cu126, numpy 2.5.3, scipy 1.18.1, warp-lang 1.18.0, trimesh 5.1.1. Nessun supporto macOS/Windows/AMD.
- **Implicazioni:** (a) va in un **processo worker separato** (§4.4); (b) serve un **baseline classico** che giri ovunque; (c) la rigidità dei nostri teli (`K ≈ E·t` dell'ordine di 10⁵ N/m o più, da verificare su schede tecniche) è molto sopra `tri_ke = 10 N/m` dei default → **test della "scala di rigidezza" (A06)**; (d) licenza Apache-2.0 compatibile con un add-on GPL-3.0-or-later, ma **va verificata la licenza dei dataset di training** prima di ridistribuire il checkpoint.

### 3.2 Fisica dei gonfiabili (formule già verificate, vedi `RESEARCH.md §3`)
- Volume di una camera chiusa `V = ⅙ Σ_f x_a·(x_b×x_c)`; `∂V/∂x_i = ⅙ Σ_{f∋i}(x_b×x_c)` e **`∂²V/∂x_i² = 0`** (V è affine in ogni singolo vertice) — controllato con differenze finite (errore ~10⁻¹¹).
- Gas isotermo: `E_gas(V) = −nRT ln V + p_atm·V`; forza sul vertice `(p−p_atm)·∂V/∂x_i`; blocco 3×3 diagonale dell'Hessiana = `(nRT/V²)·g gᵀ` (rango 1, **semidefinito positivo**) ⇒ compatibile con un update VBD per-vertice. Politropico: `E = C V^{1−γ}/(γ−1)`.
- Tensioni di membrana sottile: sfera `T = p r/2`; cilindro chiuso `T_θ = p r`, `T_x = p r/2`.
- Trave gonfiabile (Comer–Levy): momento di grinza `M_w = π p r³/2`, collasso `M_c = π p r³`; nel modello a membrana non dipendono dal materiale.
- Flusso compressibile da orifizio (aria, γ=1,4): rapporto critico `0,5283`; portata strozzata `ṁ = 0,0404·A_eff·p₀/√T₀` (SI).

### 3.3 Fluidodinamica "di frontiera": scelta
Ho interpretato "di frontiera" sia come *all'avanguardia* sia come *di contorno (boundary)*. Il piano evita **ogni griglia volumetrica d'aria**:
- **Gas interno:** modello a volume di controllo (come l'"uniform pressure method" degli airbag, esteso a più camere collegate) + rete di orifizi compressibili/valvole/pompe/perdite. Costo O(camere).
- **Vento:** (P0) forze Newtoniane per triangolo + campo di vento con raffiche; (P1) **Vortex Step Method** per superfici portanti sottili (usato dal gruppo TU Delft per aquiloni LEI accoppiato a un modello a particelle); (P2) pannelli/BEM a potenziale per corpi chiusi; (P3, ricerca) **Monte Carlo grid-free** (Walk on Stars, Monte Carlo fluids a velocità) con query di raggi su BVH Warp.
- **Visualizzazione del flusso:** traccianti su campo potenziale; LBM/Stable Fluids solo come opzione di visualizzazione.

### 3.4 UI: cosa prendiamo dai software tessili/membrane (dettaglio in `RESEARCH.md §7`)

| Fonte | Idea | Adattamento in Pneuma |
|---|---|---|
| CLO3D / Marvelous Designer | finestra 2D pattern ↔ 3D sincronizzate; editor "Physical Property" (stretch weft/warp, shear, bending weft/warp/bias, buckling ratio/stiffness, damping, density, friction) con preset; `Simulate`; pin/tack/strengthen; mappe **Stress (kPa)**, **Strain (%)** con scala Globale o relativa al tessuto, **Fit**, **Pressure** | pannello Tessuto con preset; editor pattern 2D; strumenti di trascinamento in sim; mappe in overlay |
| CLO "Pressure" | per-pattern, ±1 minimo, nessun gas né flusso | noi: camere a gas vero con volume, flusso e valvole |
| Software per membrane tese (Easy/Forten, Dlubal RFEM cutting pattern, Rhino+Kangaroo) | pipeline a stadi: form-finding → analisi → **cartamodello + compensazione ordito/trama/bordi** | "pipeline stepper": Design → Gonfia → Analizza → Pattern → Esporta |
| Skouras et al., SIGGRAPH 2014 | disegni la rete di cuciture sul 3D, il sistema ottimizza i pannelli piani (tension field theory) | A08: seam sketching + pattern inverso |
| Kite design (SurfPlan) + TU Delft VSM | pianta + profili delle centine + diametri di tubo/puntoni; export dei profili | editor profili/sezioni delle coste, anteprima aero |
| Pepakura / unfold | taglio degli spigoli + mappa di distorsione | strumento "Flatten" con mappa di distorsione |
| Grasshopper/Kangaroo | grafo parametrico + slider live | design-as-code (script/JSON) + slider nella UI |

### 3.5 Skouras et al. 2014 e strutture ibride (dettaglio in `research/2026-12-08-skouras-inflatables.md`)
- **Tension field a stiramenti principali** (slack / wrinkled / taut, convesso, C¹): sostituisce `buckling_ratio`, che agisce per asse ordito/trama e non vede le grinze in diagonale. Nel paper 3k elementi col modello rilassato bastano dove il Neo-Hookean pieno ne chiede 59k (4,5 s contro oltre 2 h).
- Il campo di compressione scartato dà **posizione e direzione delle grinze**: nuova mappa nella UI.
- **Design inverso** = ottimizzazione congiunta di forma 3D e pannelli piani sotto vincolo di equilibrio (SQP), con distanza dal bersaglio "a scivolamento", cuciture disegnate sul 3D con peso, vincoli di fabbricazione, connessioni interne.
- Il paper **non gestisce il contatto**: per U8 (avvolgimento, membrane fra anelli) serve altro (F3–F4).

---

## 4. Architettura

### 4.1 Principi
1. **Nucleo puro Python/NumPy/Warp senza `bpy`** (`pneuma/`): testabile ovunque, usabile da CLI e dal worker.
2. **Contract-first:** i contratti (`CONTRACTS.md`) si congelano in A00; tutti i moduli parlano per array e dataclass, mai per oggetti Blender.
3. **Un'energia, molti ottimizzatori:** ogni termine fisico espone valore + gradiente (+ blocco 3×3 per VBD); VBD e nedo sono intercambiabili sullo stesso gradiente.
4. **Boundary-only:** il fluido vive sulla superficie della struttura o in camere 0D.
5. **Tre tier di qualità** (Draft/Interactive/Reference) invece di un solo compromesso.
6. **In-process di default, out-of-process quando serve** (crash CUDA, ambiente Python pinnato di nedo, GPU remota).
7. **FakeBackend** (A00): UI e bridge si sviluppano in parallelo alla fisica.
8. **Nucleo senza UI e senza Blender:** `pneuma/` non importa `bpy` né toolkit grafici. `pneuma.contracts`, `pneuma.frames` e `pneuma.doc` restano **numpy-only** per poter girare anche nel Python stock di Blender (A15, opzionale); il resto usa `scipy`/`warp`/`torch` nell'ambiente dell'app. `Design → SimModel` (A02) gira in-process nell'app (Q7).
9. **Design-as-code prima della UI:** ogni progetto è un `Design` (JSON/script) e la UI è un client dei comandi di `Session` (A09), come CLI, test e A15.

### 4.2 Componenti

```
┌────────────────── pneuma_app (un processo locale: Linux + NVIDIA, o solo CPU) ──────────────────┐
│ UI (A10) + viste (A11) ◄── frame: posizioni, mappe, telemetria ──┐   progetto `.pneuma` (A09)   │
│   editor 2D · vista 3D · pannelli · rete pneumatica · mappe      │   Design (A01) + risultati   │
│        │ comandi JSON                                            │                              │
│        ▼                                                         │                              │
│ Session (A09): Design ─A02 compile→ SimModel → SolverBackend  ───┘   (in-process di default)    │
│  per frame: 1. Aero (A07) → f_aero [solo superficie]   2. Gas (A04) → rete di camere [0D]       │
│             3. Struttura (backward Euler, K iter): VBD (A05) | nedo (A06)  ← stesso gradiente   │
│             4. p_c = nRT/V(x'), strain/tensioni per faccia, telemetria                          │
│ Live (A12): OSC/MIDI → controlli C6        CLI headless (A05b): python -m pneuma run …          │
└───────────────┬──────────────────────────────────────────────────────┬──────────────────────────┘
   PSP (opzionale): memoria condivisa/socket                          export OBJ/glTF/USD
┌───────────────▼──────────────┐                     ┌─────────────────▼────────────────────────────┐
│ Worker isolato o remoto (GPU)│                     │ Front-end Blender OPZIONALE (A15): binding   │
│ stesso codice, altro processo│                     │ scena↔Design, render, animazione             │
└──────────────────────────────┘                     └──────────────────────────────────────────────┘
```
Energia minimizzata per passo: `E = E_inerzia + E_membrana(A03) + E_flessione + E_cuciture + E_tether + Σ_c E_gas(V_c(x)) + p_atm·V − f_aero·x + E_contatto`.

### 4.3 Pipeline per frame (60 Hz → 2–5 sotto-passi)
`controlli (latest-wins) → aero → rete gas → [sotto-passi: predizione adaptive → K iterazioni → troncamento collisioni] → pressioni/telemetria → frame pubblicato (memoria condivisa se il backend è in un altro processo) → la UI legge l'ultimo frame completo`. Se il backend è più lento, la UI mostra l'ultimo frame (non si blocca mai).

### 4.4 Backend, processi e ambienti

| Backend | Dove gira | Quando |
|---|---|---|
| `fake` | in-process | sviluppo UI, demo senza fisica |
| `vbd-warp-cpu` | in-process | **fallback universale** (CI, container, macchine senza GPU); Draft fino a ~3k vertici (misurato: gradiente 22,5k vertici ≈ 0,9–3 ms/valutazione) |
| `vbd-warp-cuda` | in-process (default) o worker | NVIDIA, tier Interactive |
| `nedo-cuda` | in-process **se** l'ambiente dell'app è quello di nedo (Python/torch/triton pinnati, CUDA 12, Linux); altrimenti worker | la tua macchina Linux+NVIDIA (D1); GPU remota via LAN se serve |
| `blender-gpu-compute` (R6, ricerca) | solo A15 | da valutare: `gpu.compute.dispatch` esiste, i buffer di storage da Python **non sono documentati** |

Essendo l'app standalone, torch/Warp/triton vivono nello stesso ambiente Python dell'app: **nessun vincolo di wheel di Blender**. Il **worker** (PSP, A05b) resta per tre motivi: isolare i crash CUDA, usare l'ambiente pinnato di nedo se è diverso da quello dell'app, GPU remota; e per A15 (il Python di Blender 5.1+ è 3.13, senza scipy/warp/torch). `doctor` (A09) sceglie il backend.

### 4.5 Layout del repo

```
pneuma/                  nucleo senza UI (A00–A08)        tests/pneuma/        test (A13 + ogni agente)
  doc/ mesh/ energy/ gas/ solver/ (+solver/nedo/) service/ aero/ design/ testing/
pneuma_app/              applicazione standalone (A09 core · A10 ui · A11 viz · A12 live)
  session/ commands/ project/ prefs/ doctor/ export/ ui/ viz/ live/
pneuma_blender/          front-end Blender OPZIONALE (A15) — fuori dal cammino critico
third_party/nedo/        copia vendorizzata Apache-2.0 + NOTICE + PATCHES.md (A06)
docs/pneuma/             questo piano, ADR, manuale (A14)
tools/pneuma/            bootstrap_env.sh, run_all_tests.sh, build_extension.py (A15), bench/
```

### 4.6 Tier di qualità (obiettivi **da validare**, non risultati)

| | Draft | Interactive | Reference |
|---|---|---|---|
| FPS | ≥ 60 | ≥ 30 | offline |
| Vertici (budget) | ≤ 5k | ≤ 20k | ≥ 100k |
| Sotto-passi/frame × iterazioni | 2 × 4–8 | 5 × 10–30 | fino a residuo < tol |
| Ottimizzatore | VBD+Chebyshev o nedo | VBD o nedo | VBD + polish Newton-PCG |
| Aero | Newtoniano | Newtoniano / VSM | VSM / BEM |
| Gas | isotermo | politropico | politropico + tubi 1D |
| Segmenti per anello (coste) | 8 | 12–16 | ≥ 24 |

### 4.7 Come si combinano nedo e gli algoritmi di fluido

| Fenomeno | Default | Upgrade | Costo | Note |
|---|---|---|---|---|
| Deformazione tessuto/coste | VBD (Warp) | nedo; AVBD per vincoli duri | O(N)/iter | stesso gradiente |
| Pressione interna | energia gas per camera, `V(x)` per divergenza | vincolo di volume PBD (stile PhysX) come confronto | O(F)+O(C) | blocco diagonale PSD |
| Flusso fra camere | orifizi compressibili, valvole, pompe, perdite | tubi 1D R-L | O(C) | controlli C6 (UI, OSC/MIDI) |
| Vento | Newtoniano per triangolo + raffiche | VSM → BEM → Monte Carlo (R1) | O(F) / O(S²) | aggiornamento ogni k frame |
| Contatti/auto-collisione | collider analitici | DAT (da nedo), penalty a hash | — | gonfiaggio da pieghe (U3) |
| Visualizzazione flusso | traccianti su potenziale | LBM grossolana | opz. | non influenza la struttura |

### 4.8 Controllo live
L'app riceve **OSC/MIDI direttamente** (A12, `pneuma_app/live/`): messaggi → controlli C6 (`chamber.<n>.target`, `wind.speed`, `fabric.<n>.stiff`…), telemetria in uscita via OSC. Con A15 gli stessi controlli diventano proprietà keyframabili in Blender.

---

## 5. Contratti condivisi (sintesi)

| ID | Contratto | In una riga |
|---|---|---|
| C1 | Unità e assi | SI; solver **Y-up** (come nedo), Design **Z-up** (come Blender e la maggior parte dei CAD): conversione `(x,y,z)→(x,z,−y)` solo ai confini |
| C2 | Design (schema) | Fabric, Panel, Seam/Weld, Rib, Chamber, Port/Valve/Pump/Leak, Tether, Anchor, Collider, Scenario |
| C3 | SimModel | array float32/int32 (SoA): rest2d, x0, facce, ordito per faccia, cuciture `(i,j,k)+r`, incidenza camera–faccia con segno, colori VBD |
| C4 | SolverBackend + PSP | `load/reset/set_controls/step/read/close` + protocollo shared-memory/socket versionato (PSP, trasporto opzionale) |
| C5 | EnergyTerm | `value`, `grad_scatter`, `vertex_terms(g,H3x3)` + test a differenze finite obbligatorio |
| C6 | Controlli/telemetria | nomi puntati usabili come canali CHOP (`chamber.<n>.target`, `wind.speed`, …) |
| C7 | Scene d'oro | registro G01–G12 con soluzioni analitiche e tolleranze per tier |
| C8 | Tier di qualità | tabella di configurazione (§4.6) come dataclass |

Testo completo e firme in `CONTRACTS.md`.

---

## 6. Sub-agent

### 6.1 Roster

| ID | Nome | Missione in una riga | Ondata | Taglia | Dipende da | GPU |
|---|---|---|---|---|---|---|
| A00 | Foundation | contratti congelati, scheletro, CI, bootstrap, FakeBackend | 0 | S | — | no |
| A01 | Design Doc | modello dati del progetto, schema, preset tessuti con fonti | 1 | M | A00 | no |
| A02 | Mesh & Compile | pannelli/coste/camere → `SimModel` (cuciture, colorazione) | 1 | L | A00 | no |
| A03 | Energies | membrana ortotropa, flessione, tether, cuciture (Warp+NumPy) | 1 | L | A00 | no |
| A04 | Gas & Chambers | volume/pressione, rete camere-valvole-pompe | 1 | M | A00 | no |
| A05 | Solver & Service | VBD Warp CPU/CUDA, collider, worker + PSP, CLI | 2 | XL | A02 A03 A04 | opz. |
| A06 | NEDO Backend | adattatore, benchmark, **gate G3**, (fine-tuning) | 1 (spike) → 3 | L | A05 (spike: nessuna) | **sì** |
| A07 | Aero | vento e Newtoniano (W2); VSM e BEM dopo M2 (D2) | 2–3 | L | A00 (API A05) | opz. |
| A08 | Patterning & Inverse | appiattimento, compensazione, export DXF/SVG/PDF, design inverso | 3 | L | A02 A03 A05 | no |
| A09 | App Core | app standalone: `Session`, comandi, file di progetto, selezione backend, export | 1 | L | A00 | no |
| A10 | UI Workflow | UI stile software tessile (2D↔3D, camere + lembi, mappe); **S0**: spike del toolkit (D8) | 2–3 | XL | A09 (Fake) | no |
| A11 | Visualization | mappe strain/tensione/pressione, overlay, legende (dati neutri per la UI) | 2–3 | M | A09 | no |
| A12 | Live Control | OSC/MIDI diretti → controlli C6, timeline, telemetria in uscita (priorità bassa) | 3 | S | A09 A04 | no |
| A13 | QA · CI · Bench | scene d'oro, benchmark, CI, runbook | 1→continuo | M | A00 | no |
| A14 | Docs & Demos | manuale, esempi, preset, script video | 4 | M | tutti | no |
| A15 | Blender Front-end (opzionale) | add-on Blender, binding scena↔Design (D9) | 5 | L | A09 A05b A12 | no |

Taglie: **S** ≈ 1 sessione, **M** 2–3, **L** 3–5, **XL** 5–8 sessioni-agente (stime grezze).

A05 è XL: conviene eseguirlo come due sessioni parallele, **A05a** (`pneuma/solver/**`) e **A05b** (`pneuma/service/**`), già separate dalla proprietà dei file. A10 inizia con lo spike **S0** del toolkit (decisione D8), poi v0 (su `FakeBackend`, ondata 2) e v1 (con la fisica reale, ondata 3).

### 6.2 Dipendenze e ondate

```
W0:  A00 ─────────────────────────────────────────────────────────────┐ (G0)
W1:  A01  A02  A03  A04  A09  A13        A06-spike(S1, su GPU) ──────┤
       └────┴────┴────┘     │                                          │
W2:        A05 ◄────────────┘  A07 (su API A05)   A10-S0 poi A10-v0, A11-v0 (su FakeBackend)
W3:  A06 (G3) · A08 · A12 · A10-v1 · A11-v1
W4:  A14 · integrazione · filoni R
W5:  A15 (front-end Blender: opzionale, solo se D9)
```
Cammino critico: **A00 → (A02, A03, A04) → A05 → A10 → demo M2 (caso U7)**. A09/A10/A11/A12 non aspettano la fisica grazie al `FakeBackend`.

### 6.3 Proprietà dei file (evita conflitti di merge)

| Percorso | Proprietario | Note |
|---|---|---|
| `pneuma/{__init__,contracts,frames,errors}.py`, `pneuma/solver/fake.py`, scheletro di `pneuma/testing/conformance.py`, `docs/pneuma/{CONTRACTS.md,adr/**}`, `tools/pneuma/{bootstrap_env.sh,run_all_tests.sh,build_extension.py}`, `.github/workflows/pneuma.yml`, `pyproject.toml` (radice) | A00 | modifiche ai contratti solo via richiesta (§11); il repo non ha CI esistente: la crea A00 |
| `pneuma/doc/**` | A01 | |
| `pneuma/mesh/**` | A02 | |
| `pneuma/energy/**` | A03 | |
| `pneuma/gas/**` | A04 | |
| `pneuma/solver/**` (tranne `nedo/`, `fake.py`), `pneuma/service/**` | A05 | `fake.py`: A00 |
| `pneuma/solver/nedo/**`, `third_party/nedo/**`, `tools/pneuma/make_nedo_env.sh`, `docs/pneuma/research/nedo_*.md` | A06 | |
| `pneuma/aero/**` | A07 | |
| `pneuma/design/**` | A08 | |
| `pneuma_app/{__init__,__main__}.py`, `pneuma_app/{session,commands,project,prefs,doctor,export}/**`, `tests/pneuma/app/**` | A09 | |
| `pneuma_app/ui/**`, `tests/pneuma/ui/**`, `docs/pneuma/adr/0002-ui-toolkit.md` | A10 | |
| `pneuma_app/viz/**`, `tests/pneuma/viz/**` | A11 | |
| `pneuma_app/live/**`, `tests/pneuma/live/**` | A12 | |
| `pneuma_blender/**` (incl. `blender_manifest.toml`), `tests/pneuma/blender/**` | A15 | |
| `pneuma/testing/**` (tranne lo scheletro di `conformance.py`: A00), `tests/pneuma/golden/**`, `tools/pneuma/bench/**`, `docs/pneuma/{GOLDEN.md,GPU_RUNBOOK.md,reports/**,reviews/**}` | A13 | ogni agente scrive i *propri* test in `tests/pneuma/<modulo>/` |
| `docs/pneuma/{MANUAL*.md,CHANGELOG.md,RELEASE_CHECKLIST.md,LICENSES.md}`, `NOTICE`, `examples/pneuma/**`, `tools/pneuma/check_docs.py` | A14 | unica eccezione: una sezione in `README.md` di radice, a fine lavoro e con il tuo ok |
| `docs/pneuma/{doc-model,energy-derivations,gas-derivations,aero-notes,patterning-notes,ui-spec,viz-notes}.md` | agente del modulo | note tecniche di modulo |
| `pneuma/research/R<n>/**`, `docs/pneuma/research/R<n>-*.md` | agente R<n> | filoni di ricerca: mai nel nucleo |

---

## 7. Milestone e gate

| Milestone | Demo | Agenti | Gate in uscita |
|---|---|---|---|
| **M0** Contratti & scheletro | `run_all_tests.sh` verde su container pulito; FakeBackend gonfia una sfera (demo headless di A09 + export OBJ) | A00 A09(v0) | **G0** revisione umana dei contratti |
| **M1** *Palloncino* | sfera/cilindro che si gonfia con slider di pressione; Laplace/Boyle verificati | A01 A02 A03 A04 A05(v0) A09 A13 | **G1** G01–G03 entro tolleranza · **G2** budget prestazioni CPU/GPU misurato |
| **M2** *Camere + lembi* | struttura multi-camera (U7): 3 camere collegate da lembi di tessuto, valvole, ancoraggi, mappa di tensione dei lembi, UI v1 | + A10(v1) A11(v1) | **G5** aggiornamento della vista, 20k vertici ≤ 4 ms |
| **M2b** *Ibride* (D10) | U8: anelli/tubi in pressione con membrana elastica tesa fra loro e a punti; tubo in pressione avvolto da manica elastica scorrevole; telo appeso con pesi; mappa grinze | fasi F1–F7 (§7.1): A03 A05a A01 A02 A08 (+A10/A11) | **G8** scene G13–G22 entro tolleranza |
| **M3** *Vento, nedo, live* | nedo benchmarkato sulla tua GPU; vento su struttura/aquilone; manopola OSC/MIDI → pressione (bassa priorità) | A06 A07 A12 | **G3** nedo go/no-go · **G4** utilità di VSM |
| **M4** *Dal modello al cartamodello* | pattern 1:1 in DXF/SVG/PDF con compensazione; fitting su forma bersaglio | A08 (+A10/A11) | **G6** qualità del patterning |
| **M5** Release | manuale, esempi, audit licenze, pacchetto installabile dell'app (+ estensione `.zip` solo se A15) | A13 A14 | **G7** release readiness |

**Criteri dei gate** (tutti da rivalutare con dati):

| Gate | Criterio "go" | Se fallisce |
|---|---|---|
| G1 | G01 sfera (Laplace ±2 %), G02 cilindro (T_θ/T_x = 2 ± 5 %), G03 Boyle (±2 %) — tolleranze del tier Interactive (§8.2) | rivedere discretizzazione gas / convenzione di segno |
| G2 | VBD-Warp: ≥ 30 FPS su ≤ 3k vertici in CPU 4 core; ≥ 60 FPS su 20k vertici su GPU consumer | ridurre budget mesh; Chebyshev, inizializzazione multi-risoluzione |
| G3 | su inflation-suite: energia residua ≤ 50 % del baseline a iterazioni uguali, stabile fino a rapporto di rigidezza ≥ 10³, tempo/passo ≤ baseline | nedo solo come tier Draft, o rimosso dal default |
| G4 | G09–G10 entro tolleranza, costo ≤ 2 ms/frame a 5k pannelli equivalenti | restare su aero P0 |
| G5 | caricamento in GPU di posizioni + normali di una mesh da 20k vertici nella vista ≤ 4 ms (in A15: `foreach_set` in Blender) | buffer persistenti / aggiornamento parziale / budget ridotto |
| G6 | cilindro/cono esatti; calotta sferica con tagli: errore d'area ≤ 2 % dopo compensazione | migliorare scelta tagli / ARAP |
| G8 | G05 col modello tension field; G13–G22 (§8.2) entro tolleranza; demo U8 (avvolgimento + membrana fra anelli) stabile in tier Interactive | rivedere F3 (contatto) o ridurre a `Sleeve` bilaterale |
| G7 | test verdi, manuale, `NOTICE`/licenze verificate, nessun TODO(source) aperto nei preset | — |

---

### 7.1 Roadmap delle forme (v0.3; dettaglio, ipotesi e taglie in `research/2026-12-08-skouras-inflatables.md` §6)

| Fase | Contenuto | Scene d'oro | Agenti |
|---|---|---|---|
| **F1** Tension field | energia rilassata a stiramenti principali, Hessiana PSD, mappa grinze | G05, G13 | A03 A11 |
| **F2** Iperelastico | membrana incomprimibile Neo-Hookean / Mooney–Rivlin / Ogden, ortotropa opzionale, preset lycra `TODO(source)` | G14 | A03 A01 |
| **F3** Contatto senza attrito | unilaterale membrana ↔ corpi designati (BVH Warp, offset), nel grafo CUDA (D11) | G15 | A05a |
| **F4** Avvolgimento | `Wrap` (manica attorno a `Tube`/`Shell`, pre-stiramento) e `Sleeve` (guaina scorrevole bilaterale) | G16 | A01 A02 |
| **F5** Elementi 1D e carichi | cavi solo-trazione, anelli/aste, giunti, masse puntuali, sospensioni | G17, G18 | A03 A01 A02 |
| **F6** Membrane a bordo libero | contorno con tratti su N curve / punti / liberi / con cavo; fori; attacco scorrevole su anello | G19, G20 | A01 A02 |
| **F7** Form-finding e cartamodello elastico | pre-tensione uniforme → rilassamento col materiale reale; compensazione e export dei teli elastici | G21, G22 | A03 A05a A08 |
| **F8** Pannelli e auto-contatto (U9) | cuciture sul 3D, pannelli, appiattimento, export, auto-contatto con attrito, "andata e ritorno" | G12, G23 | A02 A05a A08 A10 |
| **F9** Design inverso (U9) | v0 compensazione iterativa → v1 aggiunto → v2 SQP alla Skouras; mappa di fattibilità | G24 | A08 |

Ordine: **F1 → F2 (F3 in parallelo) → F4 → F5 → F6 → F7** (M2b), poi F8 → F9 dentro M4. Rischio principale: F3 (stabilità di VBD con contatto e camere sigillate).

---

## 8. Test, benchmark e ambiente per gli agenti

### 8.1 Piramide
Unit (gradienti a differenze finite, leggi del gas, invarianti di mesh) → scenari (≤ 60 s, CPU) → app headless (comandi di `Session`; screenshot con Playwright se la UI è web) e, per A15, Blender headless (`bpy`) → GPU (`@pytest.mark.gpu`: nedo, parità CUDA/CPU) → prestazioni (soglie "warning", non fallimento, su CPU CI) → regressione visiva (screenshot a seed fisso).

### 8.2 Scene d'oro (C7; tolleranze per tier Interactive / Reference)

| ID | Scena | Riferimento | Tol. |
|---|---|---|---|
| G01 | Sfera gonfiata (membrana lineare) | Laplace `p = 2T/R`; `R` dalla legge costitutiva scelta (derivata e documentata da A03) | 2 % / 0,5 % |
| G02 | Cilindro con fondi chiusi | `T_θ/T_x = 2`; `T_θ = p r` | 5 % / 1 % |
| G03 | Camera sigillata compressa da una piastra | isotermo `pV = nRT`; politropico `pV^γ = cost` | 2 % / 0,5 % |
| G04 | Svuotamento serbatoio e equalizzazione fra 2 camere | portata strozzata/subsonica da orifizio; tempo di equalizzazione | 5 % / 2 % |
| G05 | Trave gonfiabile a sbalzo, carico di punta | grinza a `P_w = π p r³/(2L)`, collasso `M = π p r³` | 20–25 % / 10 % |
| G06 | Irrigidimento con la pressione | freccia monotona decrescente con p; confronto con trave Eulero-Bernoulli + taglio (formula da derivare dalle fonti, A03/A13) | 15 % |
| G07 | Lastra piana normale al vento | `C_D` ≈ 2,0 (lastra infinita) … ≈ 1,2 (quadrata/disco) — valori da manuale, da verificare | banda |
| G08 | Sfera in flusso potenziale | `C_p(θ) = 1 − (9/4) sin²θ` | 2 % / 1 % |
| G09 | Ala sottile (VSM/VLM) | pendenza di portanza di Prandtl `2π·AR/(AR+2)` | 5 % |
| G10 | Aquilone LEI | confronto con Cayon et al. (Energies 2023) — dati da digitalizzare | banda del paper |
| G11 | *(annullato: era il bridge Live Nodes, rimosso dal repo)* | — | — |
| G12 | Patterning | cilindro/cono sviluppabili: errore di lunghezza < 0,1 %; export DXF con quadrato di controllo da 10 cm | — |
| G13 | Cuscino quadrato (2 pannelli piani cuciti), F1 | spessore al centro e accorciamento dei lati contro letteratura (fonte da fissare in F1) | da fissare |
| G14 | Palloncino sferico Neo-Hookean, F2 | `p ∝ λ⁻¹ − λ⁻⁷`, massimo a `λ = 7^{1/6} ≈ 1,383` | 2 % |
| G15 | Sfera in pressione avvolta da manica elastica, F3 | pressione di contatto `p_c = 2T_m/R`; volume dalla legge del gas; nessuna compenetrazione | 5 % |
| G16 | Tubo in guaina scorrevole, F4 | forza assiale residua ≈ 0; tensione circonferenziale coerente col diametro | 5 % |
| G17 | Cavo sospeso, F5 | catenaria | 1 % |
| G18 | Telo circolare pre-teso con carico su disco r₀, F5 | freccia `F/(2πT)·ln(R/r₀)` (piccoli spostamenti) | 5 % |
| G19 | Bordo libero con cavo, F6 | arco di raggio `R = S/σ` | 3 % |
| G20 | Telo teso con foro circolare, F6 | tensione tangenziale ≈ 2σ sul bordo (Kirsch) | 10 % |
| G21 | Catenoide fra due anelli, F7 | gola da `h = 2r₀·acosh(R/r₀)` | 2 % |
| G22 | Superficie di Scherk, F7 | `z = ln(cos y / cos x)` | 2 % |
| G23 | Sacchetto che si sgonfia, F8 | nessuna compenetrazione | — |
| G24 | Design inverso, F9 | errore medio < 2 % del diametro; lunghezze delle cuciture uguali < 0,1 % | — |

### 8.3 Ambiente cloud verificato (copiabile in `tools/pneuma/bootstrap_env.sh`)

```bash
apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq \
  libegl1 libgl1 libopengl0 libxkbcommon0 libxi6 libxxf86vm1 libxfixes3 libxrender1 libsm6 libgomp1 \
  mesa-vulkan-drivers libvulkan1
python3 -m venv --system-site-packages .venv && . .venv/bin/activate
pip install warp-lang scipy                     # verificato: Warp 1.20.0 (CPU); `bpy==5.3.0` solo per A15 (verificato: OK)
```
Note verificate: i kernel Warp **devono stare in un file `.py`** (non `exec`/stdin); primo lancio con JIT ≈ 1,9 s, cache in `~/.cache/warp`; il container non ha `nvidia-smi` → i test `@gpu` vanno eseguiti sulla tua macchina o su un runner con GPU. Il repo **non ha CI** (`.github/` assente): la crea A00; il workflow non è stato eseguito su GitHub in pianificazione.

### 8.4 Misure preliminari (da rifare in A13, singola esecuzione, container 4 vCPU)

| Mesh | Vertici / triangoli | gradiente "scatter" | "gather" (stile VBD, senza Hessiane) |
|---|---|---|---|
| 50×50 | 2.5k / 4.8k | 0,10 ms | 0,32 ms |
| 100×100 | 10k / 19.6k | 0,38 ms | 1,29 ms |
| 150×150 | 22.5k / 44.4k | 0,89 ms | 3,03 ms |

Lettura prudente: con blocchi 3×3 e più termini un'iterazione VBD costerà qualche volta di più; la CPU è realistica per il tier Draft a pochi migliaia di vertici, la GPU è necessaria per Interactive.

---

## 9. Rischi e mitigazioni

| # | Rischio | Prob. | Impatto | Mitigazione |
|---|---|---|---|---|
| 1 | nedo non regge teli rigidi / carichi di pressione (modi globali) | alta | alto | baseline VBD sempre disponibile; **G3**; scala di rigidezza live; (R3) fine-tuning; inizializzazione multi-risoluzione |
| 2 | Teli tecnici quasi inestensibili → convergenza lenta di ogni solver locale | alta | alto | limitatore di deformazione con rigidezza moderata, AVBD/Chebyshev, "scala di rigidezza", polish Newton-PCG nel tier Reference |
| 3 | nedo solo Linux+NVIDIA; ambiente pinnato (Py 3.14, torch 2.14) | certa | medio | ambiente dedicato in-process o worker, remoto via LAN, fallback CPU/CUDA con Warp |
| 4 | Codice di training non pubblicato / paper non letto | alta | medio | A06 legge il paper (host da sbloccare), reimplementa il training solo se G3 lo giustifica |
| 5 | Licenza dei dataset del checkpoint | media | medio | audit prima di ridistribuire i pesi; distribuire il checkpoint come download opzionale |
| 6 | Overhead di aggiornamento della vista (UI web/nativa; in A15 mesh di Blender) | media | medio | **G5**; buffer persistenti, trasmissione binaria, aggiornamenti parziali |
| 7 | Editor 2D dei pattern troppo grande | alta | medio | a stadi: P0 progetto da script/JSON + pannelli, P1 editor 2D di base (poligoni, cuciture), P2 vincoli parametrici |
| 8 | Robustezza del meshing (cuciture, giunzioni di coste) | media | alto | fuzz test in A13, regole di giunzione esplicite in A02, niente librerie con licenza restrittiva (`triangle`) |
| 9 | Grinze a bassa risoluzione non catturate | alta | basso | modello tension-field + indicatore di grinza (A11); "efficienza, non precisione" |
| 10 | Brevetti su vincoli di pressione PBD (es. US 7,616,204) | bassa | medio | usiamo energia fisica del gas, non il vincolo PBD; revisione legale prima della release (non è consulenza legale) |
| 11 | Accoppiamento aero esplicito instabile | media | medio | filtro di rilassamento, smorzamento aero linearizzato nel solve, aggiornamento ogni k frame |
| 12 | Scope creep | alta | alto | M2 è l'MVP; filoni R fuori dal cammino critico; gate espliciti |
| 13 | UI standalone da zero (selezione, gizmo, editor 2D) costa più dell'appoggiarsi a Blender | alta | alto | design-as-code prima (P0), UI sottile sui comandi di `Session`, spike **A10.S0** con misure, A15 come via di fuga |
| 14 | UI web: due stack (Python + JS), packaging, prestazioni dello streaming | media | medio | moduli ES senza bundler, librerie vendorizzate e con licenza verificata, test con Playwright, misura in S0 |

---

## 10. Decisioni aperte per te

| ID | Domanda | Raccomandazione | Impatto |
|---|---|---|---|
| D1 | Che macchina usi? | **Risposta: Linux (Omarchy) + NVIDIA** → nedo gira in locale | nedo centrale; test `@gpu` sulla tua macchina |
| D2 | Priorità dei casi d'uso | **Risposta: progettare e simulare strutture complesse a più camere collegate da lembi di tessuto** → caso guida U7, poi U1/U3/U4; U2/U6 dopo | A02/A04/A10 in primo piano; A07/A12 rinviati |
| D3 | Obiettivo primario: tempo reale/animazione **o** fabbricazione (cartamodelli)? | entrambi, ma M4 dopo M3 | priorità di A08 |
| D4 | Editor pattern 2D: prima progetto da script/JSON + pannelli (P0), poi editor 2D di base (P1)? | P0 poi P1 | rischio UI |
| D5 | Lingua di UI/manuale: EN (coerente col repo) o IT? | EN, i18n IT più avanti | A14 |
| D6 | Nome del progetto | "Pneuma" provvisorio | rename meccanico |
| D7 | Sbloccare `zhoujingyu.com`, `arxiv.org`, `docs.blender.org` per verificare paper e API | **Risposta: sì, li sblocchi tu** (la sessione sul tuo computer non ha il proxy del container) | verifica di §3.1 |
| D8 | Toolkit della UI standalone: web locale (FastAPI/WebSocket + three.js), Polyscope, Qt? | web, **confermato o ribaltato dallo spike A10.S0** con misure (fps su 20k vertici, picking, editor 2D, testabilità, installazione) | A10, A11 |
| D9 | Serve il front-end Blender (A15) e quando? | rinviato a dopo M3; solo se ti servono render, animazione o modellazione con gli strumenti di Blender | A15 |
| D10 | Prima le strutture ibride (U8) o i volumi a pannelli (U9)? | **Risposta (2026-12-08): ibride prima** | M2b prima di M4; F1–F7 prima di F8–F9 |
| D11 | La manica/guaina attorno a un elemento in pressione tiene per attrito o scorre? | **Risposta (2026-12-08): scorre liberamente** | F3 senza attrito (più economico); attrito eventualmente in F8 |

---

## 11. Regole di coordinamento

**Come lanciare i sub-agent.** Sessioni separate (una per agente) oppure il tool `Agent` con `isolation: "worktree"`. Ogni agente lavora su un branch `pneuma/<ID>-<slug>` e apre una PR verso il branch di integrazione `claude/inflatable-structures-modeling-xbbu0f`. Nessun merge su `main` senza tua approvazione.

**Preambolo comune (da incollare in testa a ogni prompt di avvio):**
> Sei il sub-agent **<ID> <nome>** del progetto Pneuma. Leggi, in ordine: `docs/pneuma/PLAN.md` §0–§5, `docs/pneuma/CONTRACTS.md`, `docs/pneuma/agents/<ID>-*.md`. Regole: (1) tocca solo i file di tua proprietà (PLAN §6.3); (2) contract-first: se un contratto non basta scrivi `docs/pneuma/requests/<ID>-to-A00-<slug>.md` e prosegui con un adattatore locale; (3) test insieme al codice, mai dopo; (4) commit piccoli `<ID>: <messaggio>`; (5) nessuna costante fisica o di materiale senza fonte: usa `TODO(source)`; (6) non fingere risultati: se un test non passa, riportalo; (7) a fine lavoro esegui `tools/pneuma/run_all_tests.sh`, compila il **Log** in fondo al tuo brief e riassumi deviazioni e numeri misurati.

**Definition of Done (ogni agente):** test di accettazione del brief verdi; nessuna regressione in `tools/pneuma/run_all_tests.sh`; contratti rispettati (o richiesta di cambio aperta); Log compilato; nessun `TODO(source)` residuo se l'agente produce dati pubblici (preset).

**Richieste di cambio contratto:** file in `docs/pneuma/requests/`; A00 (o tu) decide entro la sessione successiva; il contratto cambia solo con bump di versione in `CONTRACTS.md` e voce di ADR.

**Revisione incrociata:** A13 rivede i test di ogni agente; A05 rivede le energie di A03/A04 (gradienti); A09 rivede i punti di contatto con `Session` e i comandi di A10/A11/A12 (e di A15, se attivato).

---

## 12. Prossimi passi immediati

0. **(v0.3)** Fase 1 del nucleo e UI collegata sono già nel branch di integrazione. Prossimo: **F1** (tension field) e **F2** (iperelastico) in A03, con **F3** (contatto senza attrito, A05a) in parallelo; poi F4–F7 verso M2b (§7.1).
1. Tu: D1, D2 e D7 sono già risposte (v0.2); restano D3–D6 (raccomandazioni valide di default), **D8** (si decide con lo spike A10.S0) e **D9**; i brief sono in `agents/`.
2. Lancia **A00** (S); a G0 approvato lancia in parallelo **A01 A02 A03 A04 A09 A13**; **A10.S0** (spike del toolkit) parte appena A09 ha la `Session` minima.
3. In parallelo, sulla tua macchina Linux+NVIDIA: **A06 spike S1** (riprodurre gli esempi del README di nedo e misurare tempi) — non dipende da nessuno.
4. Dopo M1 (palloncino), decidi se proseguire con la rigidezza reale dei tessuti (G2) prima di investire in UI (A10 v1).

> *Glossario rapido:* costa = tubo gonfiabile strutturale (airbeam); ordito/trama = warp/weft; cartamodello = pattern 2D; camera = volume d'aria sigillato; tier = livello di qualità; PSP = Pneuma Solver Protocol; VBD = Vertex Block Descent; VSM = Vortex Step Method; DAT = Divide-and-Truncate.
