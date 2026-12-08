# Pneuma — ricerca, fonti e stato di verifica

> Raccolta fatta il 2026-12-07. Ogni affermazione porta un'etichetta di affidabilità:
> **[C]** codice letto nel repo `zhojyu/nedo` o in questo repo · **[S]** fonte web (pagina o risultato di ricerca) · **[N]** verificato numericamente nel container · **[M]** misurato nel container (singola esecuzione) · **[K]** conoscenza di base **non** verificata in questa sessione — da controllare prima di usarla come requisito.
> Gli script di verifica sono in `docs/pneuma/research/` (`verify_formulas.py`, `warp_cpu_bench.py`, `env_probe.sh`).

---

## 1. nedo (Neural Deformable Optimizer)

**Fonti:** repo [github.com/zhojyu/nedo](https://github.com/zhojyu/nedo) (letto per intero tranne i kernel di collisione); pagina progetto e paper indicati nel README (`zhoujingyu.com/nedo/`, `zhoujingyu.com/nedo.pdf`) — **non raggiungibili** dal container (proxy 403 "no rule allows this host", DNS non risolto dal tool di fetch).

| Aspetto | Dato | Etichetta |
|---|---|---|
| Autori / licenza | Jingyu Zhou\*, Chenyang Zhou\*, Junjie Cao, Miles Macklin, Anka He Chen · Apache-2.0 | [C] |
| Cosa distribuisce | "implementazione semplificata… esclusi training e history configurabile"; checkpoint `2026-12-05.pt` (456 KB) | [C] |
| Training (da README) | auto-supervisionato, 500 000 passi su 15 capi monostrato + 56 sequenze di moto, 98 min su RTX 4090 | [S] |
| Requisiti | Linux + NVIDIA CUDA 12; Python ≥ 3.12; `environment.yml` fissa Python 3.14.8, torch 2.14.1+cu126, numpy 2.5.3, scipy 1.18.1, warp-lang 1.18.0, trimesh 5.1.1; inferenza fusa in **Triton** | [C] |
| Rete | `LearnedOptimizer(width=96, depth=1)`: 9 feature/vertice → MLP 9→96→96 → un blocco "media sui vicini + MLP 96→384→96" → testa direzione (`tanh`) e testa scala (media globale dei feature → `log_scale` per asse, clampato ≥ −20) | [C] `nedo/nn/network.py` |
| Feature | gradiente grezzo, gradiente precedente, aggiornamento precedente; normalizzati con RMS (picco-scalato) dei vertici liberi; soft-clip `10·tanh(x/10)`; vertici bloccati azzerati | [C] |
| Solver | Eulero all'indietro; `dt = 1/300`; 30 iterazioni/passo; inizializzazione `adaptive` (da VBD); troncamento DAT; CUDA graph; velocità = (candidato − posizioni)/dt | [C] `nedo/solver/solver.py`, `config.yaml` |
| Energia di stiramento | `μ/2 (‖F‖² − 2J) + κ/2 (J−1)²` per triangolo (isotropa), estensione C¹ per `det < 1e-20`; `tri_ke=10 N/m`, `tri_ka=20`, `density=0.2` | [C] `energy/kernels.py`, `config.py` |
| Flessione | cerniera, `½·edge_ke·ℓ·θ²`, `edge_ke=1e-3` | [C] |
| Gravità | `gravity·mass·x[i][1]` — **asse Y cablato** | [C] |
| Cuciture | `gap = (x_i − x_j) − r (x_k − x_j)`, forza lineare; attacchi al corpo con baricentriche + offset locale | [C] `energy/stitch.py`, `scene.py` |
| Volumetrico | Stable Neo-Hookean su tetraedri | [C] `energy/tet.py` |
| Generalizzazione dichiarata | esempi etichettati *unseen stitching energy*, *unseen volumetric elasticity*, travi con rapporto di massa/rigidezza 100:1 | [C] README |
| Pattern di estensione | `StitchEnergy(base, …)` e `TetEnergy(base)` sono **wrapper** che chiamano `base.evaluate/gradient` e aggiungono il proprio contributo ⇒ i nostri termini si aggiungono nello stesso modo, senza toccare la rete | [C] |
| Accoppiamento in Blender | nessuno (script CLI `infer.py`, `render.py`); `resolve_device()` solleva errore senza CUDA | [C] |

**Non so (paper non letto):** funzione di perdita esatta, confronti numerici con VBD/XPBD/Newton, casi di fallimento, comportamento con rigidezze molto più alte di `tri_ke=10`, con vincoli globali (volume/pressione) o con più camere. → compiti espliciti di A06.

**Rischio di licenza:** il checkpoint è addestrato su dati da HOOD, ContourCraft, VTO-Dataset (elencati nel README) — la licenza dei dati potrebbe limitare la ridistribuzione dei pesi. → audit in A06/A14 prima di includerli in un'estensione.

## 2. VBD, AVBD, Newton (baseline classico)

| Tema | Dato | Etichetta |
|---|---|---|
| Vertex Block Descent | Gauss-Seidel per-vertice sulla forma variazionale dell'Eulero implicito; ogni update è un passo di Newton a **3 gradi di libertà**; parallelismo per **colorazione dei vertici** (un ordine di grandezza meno colori della colorazione per elementi); stabilità "incondizionata" dichiarata perché l'energia variazionale non cresce; Hessiane non definite positive e quasi-singolari sono un problema noto | [S] [arXiv:2403.06321](https://arxiv.org/abs/2403.06321), [Roblox](https://about.roblox.com/publications/vertex-block-descent) |
| Inizializzazione adaptive, accelerazione Chebyshev | citati dal piano, ma **non confermati** dai risultati di ricerca; nedo dichiara di aver "incorporato la strategia di inizializzazione adaptive di VBD" | [C] (nedo) / [K] (Chebyshev) |
| AVBD | Giles, Diaz, Yuksel, ACM TOG ago 2025: lagrangiano aumentato per **vincoli duri** + convergenza migliore con **rapporti di rigidezza alti** | [S] [progetto](https://graphics.cs.utah.edu/research/projects/avbd/), [PDF](https://cemyuksel.com/research/papers/Augmented_VBD-SIGGRAPH25.pdf) |
| Newton | motore open-source (NVIDIA, Google DeepMind, Disney Research; progetto Linux Foundation) su Warp/OpenUSD; 1.0 GA annunciato a GTC 2026; `SolverVBD` richiede `particle_color_groups`; nedo adatta da Newton il DAT | [S] [NVIDIA](https://developer.nvidia.com/newton-physics), [API](https://newton-physics.github.io/newton/api/_generated/newton.solvers.SolverVBD.html), [LF](https://www.linuxfoundation.org/press/linux-foundation-announces-contribution-of-newton-by-disney-research-google-deepmind-and-nvidia-to-accelerate-open-robot-learning) |
| Pressione in Newton | i risultati **non** mostrano un parametro di pressione nel solver VBD → assumiamo che non esista | [S] (assenza) |

## 3. Gas e gonfiabili: formule e verifiche

Verificate con `docs/pneuma/research/verify_formulas.py` su una icosfera perturbata (162 vertici, 320 facce):

| Affermazione | Esito | Etichetta |
|---|---|---|
| `V = ⅙ Σ_f x_a·(x_b×x_c)`; `∂V/∂x_i = ⅙ Σ_{f∋i}(x_b×x_c)` | errore vs differenze finite ≈ 4·10⁻¹¹ | [N] |
| `∂²V/∂x_i² = 0` (V affine in ogni vertice) | massimo elemento FD ≈ 3·10⁻¹¹ | [N] |
| Forza del gas isotermo `(p−p_atm)·∂V/∂x_i` con `E = −nRT ln V + p_atm V` | errore vs FD ≈ 1,5·10⁻¹⁰ | [N] |
| Blocco 3×3 diagonale dell'Hessiana del gas `(nRT/V²)·g gᵀ` (rango 1, PSD) | errore vs FD ≈ 1,7·10⁻¹⁰; autovalori `(0, 0, 0,001287)` | [N] |
| Rapporto critico dell'orifizio per aria (γ=1,4): `(2/(γ+1))^{γ/(γ−1)} = 0,5283`; portata strozzata `ṁ = 0,0404·A_eff·p₀/√T₀` (SI) | ricalcolato | [N] |
| Politropico: `E = C·V^{1−γ}/(γ−1)`, `p = C·V^{−γ}` | derivazione analitica | [K] |
| Portata subsonica da orifizio: `ṁ = A_eff p₀ √( 2γ/((γ−1)RT₀) · [r^{2/γ} − r^{(γ+1)/γ}] )`, `r = p_b/p₀` | formula standard | [K] |
| Membrana sottile: sfera `T = p r/2`; cilindro chiuso `T_θ = p r`, `T_x = p r/2` | equilibrio di Laplace | [K] |

**Modelli di camera nel software esistente:**
- *Airbag* (LS-DYNA): metodo a pressione uniforme/volume di controllo (veloce, cinematica di apertura poco affidabile), CPM a particelle (più fisico, tanti parametri, difficoltà con piccoli fori), ibridi; brevetto per più volumi flessibili collegati ([dynamore](https://lsdyna.ansys.com/wp-content/uploads/2025/02/201009_dynamore-express__airbag-modeling.pdf), [NHTSA ESV 09-0363](https://www-nrd.nhtsa.dot.gov/pdf/ESV/Proceedings/21/09-0363.pdf), [US8577656](https://patents.google.com/patent/US8577656), [tesi Chalmers CPG](https://odr.chalmers.se/bitstreams/ac693f8c-9c26-4b15-bb0f-dc9b281b45b9/download)). [S]
- *PBD*: vincolo di pressione su mesh chiusa come uguaglianza sul volume; rigidezza effettiva dipende da passo e iterazioni ([Müller et al. / Flex](https://matthias-research.github.io/pages/publications/flex.pdf), [PBD generalizzato 2025](https://arxiv.org/html/2511.23131v1)). Brevetti PBD citati dai risultati: [US 7,616,204](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/7616204), [US 11,270,041](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/11270041). [S]
- *Pressione da gas ideale per soft body* (modello 2004, T costante, forze per faccia): [arXiv:physics/0407003](https://arxiv.org/pdf/physics/0407003) — autori non verificati [K].
- *PhysX 5 PBD "inflatable"*: vincolo di volume con pressione applicativa; schema USD: `pressure × volume a riposo = volume bersaglio`, solo per mesh chiuse/quasi chiuse; il particle cloth è **deprecato** in 5.4 ([docs 5.1](https://nvidia-omniverse.github.io/PhysX/physx/5.1.0/docs/ParticleSystem.html), [schema USD](https://docs.omniverse.nvidia.com/kit/docs/usdrt/latest/_apidocs/classusdrt_1_1PhysxSchemaPhysxParticleClothAPI.html), [migrazione deformabili](https://docs.omniverse.nvidia.com/kit/docs/omni_physics/110.0/dev_guide/deformables/deformable_migration.html)). [S]

## 4. Travi gonfiabili e tension field

- Comer–Levy: sezione circolare invariata, teoria di Eulero; **momento di collasso** `M_c = P·π·D³/8 = π p r³`; **inizio grinze** `M_w = π p r³ /2`; nel modello a membrana indipendenti dal materiale; le misure danno spesso grinze a momenti **più bassi** della teoria; tessuti e film sottili si comportano in modo diverso (Main et al.) — vedi [Zhu, Seth, Quine](https://www.yorku.ca/gzhu/Paper_copy/Marked%20Proofs.pdf) e [collasso di travi gonfiate che crescono](https://ar5iv.labs.arxiv.org/html/2307.00089). [S]
- Formula della freccia (EI efficace con pressione, taglio): **non verificata** — A03/A13 la derivano dalle fonti (G06). [K]
- *Designing Inflatable Structures* (Skouras, Thomaszewski, Kaufmann, Garg, Bickel, Grinspun, Gross; ACM TOG 33(4), SIGGRAPH 2014): rete di cuciture disegnata sul bersaglio 3D → pannelli piani ottimizzati; **tension field theory** per la simulazione a grana grossa; un palloncino foil in ~8 min di media (offline); sette forme progettate, tre fabbricate in PVC ([Disney Research](https://studios.disneyresearch.com/2014/07/27/designing-inflatable-structures/), [ISTA](https://research-explorer.ista.ac.at/record/2081)). [S]
- Maffei, Luchsinger, Zanelli (Membranes 2011): strumenti per gonfiabili basati su Grasshopper/plug-in; "il form-finding più avanzato richiede competenza FEM e molti studi sviluppano strumenti propri" ([paper](https://congress.cimne.com/membranes2011/proceedings/full/p248.pdf)). [S]

## 5. Catalogo dei metodi fluidi considerati

| Metodo | Tipo | Cosa dà | Costo | Scelta in Pneuma |
|---|---|---|---|---|
| Volume di controllo / pressione uniforme (airbag) | 0D | pressione per camera | O(C) | **default gas** |
| Orifizi compressibili, valvole, pompe, perdite | 0D rete | flussi fra camere | O(C) | **default flussi**; tubi 1D R-L come upgrade |
| CPM / CPG (particelle di gas) | particelle | apertura dinamica realistica | alto + calibrazione | scartato dal default |
| Vincolo di volume PBD (stile PhysX) | vincolo | volume bersaglio | O(F) | solo come confronto |
| Newtoniano/bluff per triangolo | superficie | carichi di vento grossolani | O(F) | **aero P0** |
| VLM / pannelli (Katz–Plotkin) | superficie | portanza di superfici sottili, limitato a basso α | O(S²) | via VSM |
| **Vortex Step Method** (Damiani 2019; Cayon et al. 2023) | linea/superficie portante | carichi su ali LEI con polari 2D (effetti viscosi) | ms | **aero P1** |
| BEM potenziale (Hess–Smith) | superficie | Cp su corpi chiusi, flusso attaccato | O(S²)→GMRES | **aero P2** |
| *Surface-Only Liquids* (Da et al. 2016) | superficie | liquidi con superficie libera (Helmholtz + 2 integrali di bordo) | BEM | possibile solo per camere con acqua (R4) |
| Vortex sheet meshes (Brochu, Keeler, Bridson 2012) | superficie | fumo lineare nel n. di triangoli (FMM) | O(S) | idea per visualizzazione |
| **Walk on Stars / Monte Carlo fluids** (Sawhney et al. 2023; Rioux-Lavoie et al. 2022; Monte Carlo a velocità 2024) | grid-free | PDE con Neumann/Dirichlet miste; proiezione di pressione con *walk-on-boundary* accelerabile con ray tracing GPU | rumoroso, per query | **ricerca R1** |
| LBM / Stable Fluids su griglia grossa | volume | solo visualizzazione | medio | opzionale |

Fonti: [Surface-Only Liquids](https://www.cs.columbia.edu/cg/surfaceliquids) · [Da 2016](https://cs.uwaterloo.ca/~c2batty/papers/Da2016.pdf) · [Brochu 2012](https://www.cs.ubc.ca/~rbridson/docs/brochu-sca2012-vortex_sheet_smoke.pdf) · [Walk on Stars](https://www.cs.cmu.edu/~kmcrane/Projects/WalkOnStars/) · [Velocity-based Monte Carlo Fluids](https://arxiv.org/html/2404.16274v1) · [Monte Carlo Stokes](https://cs.uwaterloo.ca/~thachisu/mcfluid.pdf). [S] — le righe "VLM/pannelli", "BEM" e "Newtoniano" sono conoscenza di base [K].

## 6. Aerodinamica di ali gonfiabili (LEI) — riferimento per U2 e G10

- Cayon et al., *Fast aero-structural model of a leading-edge inflatable kite*, Energies 16(7):3061 (2023, open access): **modello a particelle** (strutturale) + **Vortex Step Method non lineare** con polari 2D da una correlazione derivata da CFD; validato con dati sperimentali; limita i metodi a pannelli a incidenze ben sotto lo stallo; la forma è dominata dalla geometria delle briglie mentre i carichi aerodinamici deformano la membrana ([TU Delft](https://research.tudelft.nl/en/publications/fast-aero-structural-model-of-a-leading-edge-inflatable-kite/), [MDPI](https://mdpi.com/1996-1073/16/7/3061)). [S]
- Implementazione open-source Python del VSM: [awegroup/Vortex-Step-Method](https://github.com/awegroup/Vortex-Step-Method) (licenza MIT osservata sul fork originale `ocayon`; **verificare** il LICENSE del repo `awegroup`); esiste anche un porting Julia. [S]
- SurfPlan è un software di design per kite (export di geometria `.txt` e profili delle centine `.dat`, letti da progetti VSM) — [elenco Kitebuilder](https://kitebuilder.com/wiki/pmwiki.php/Reference/Software.html); funzioni interne non verificate. [S]

## 7. Rassegna UI/UX (software tessile e membrane)

| Fonte | Cosa è documentato | Etichetta |
|---|---|---|
| CLO3D — proprietà fisiche | Stretch Weft/Warp, Shear, Bending Weft/Warp (+ bias dalla 5.1), Buckling Ratio/Stiffness, Internal Damping, Density, Friction; lo shear alto ⇒ pieghe (cotone/denim), basso ⇒ elastico (seta/jersey) — [stretch/shear](https://support.clo3d.com/hc/en-us/articles/115000483087-Adjust-Stretch-Weft-Warp-Shear), [bending](https://support.clo3d.com/hc/en-us/articles/115000483187-Adjust-Bending-Weft-Warp) | [S] |
| Marvelous Designer / Style3D | stessa tassonomia di parametri — [MD](https://support.marvelousdesigner.com/hc/en-us/articles/47358303451289-8-Physical-Properties), [Style3D](https://help.style3d.com/studio/en/c74f/3365/ce60/664f) | [S] |
| CLO "Pressure" | proprietà per pattern, positiva = sul retro, negativa = sul fronte; tipico: esterno +, interno − uguale; tutorial: partire da +20; minimo ±1 troppo gonfio per imbottiture leggere; nessun flusso d'aria laminare fra strati — [guida](https://support.clo3d.com/hc/en-us/articles/115012381348-Pressure) | [S] |
| CLO Fit Maps | **Stress** (kPa, rosso = 100), **Strain** (% di allungamento, 100 % blu → 120 % rosso; modalità *Global* o *Fabric* relativa al limite del tessuto), **Fit** (tightness), **Pressure** sul manichino — [guida](https://support.clo3d.com/hc/en-us/articles/360000436368-Garment-Fit-Maps) | [S] |
| Finestra 2D pattern ↔ 3D sincronizzate, strumenti pin/tack/strengthen | flusso tipico dei software di capi | [K] |
| Membrane tese: pipeline | form-finding → analisi non lineare → patterning (**cutting pattern**) → appiattimento + **compensazione** (ordito/trama, linee di bordo); Dlubal: orientamento libero ordito/trama, valori di compensazione — [RF-CUTTING PATTERN](https://dlubal.com/en/products/older-products/rfem-add-on-modules/tensile-membrane-structures/rf-cutting-pattern); Rhino+Kangaroo (sistema a particelle-molle) — [tesi TU Delft](https://repository.tudelft.nl/file/File_0bca1016-e1b9-4b95-a429-3e222ebb771f); [framework computazionale](https://repositorio.usp.br/directbitstream/a1810bd6-7649-408e-abfa-7e4a6b9aa732/A_computational_framework_for_the_design_of_tensile_structures.pdf) | [S] |
| Software commerciale per tende ad aste gonfiabili / airbeam | **non trovato** nelle ricerche | [S] (assenza) |

## 8. Piattaforma Blender (rilevante solo per A15, il front-end opzionale)

| Fatto | Etichetta |
|---|---|
| Blender 5.1 (17 mar 2026) incorpora **Python 3.13**; il repo dichiara test su Blender 5.3 e `bpy==5.3.0` si installa e importa nel container — [note 5.1](https://developer.blender.org/docs/release_notes/5.1/python_api/), [DigitalProduction](https://digitalproduction.com/2026/03/19/blender-5-1-is-here/) | [S][N] |
| Estensioni: i wheel vanno inclusi **non modificati** da PyPI, per piattaforma (`windows-x64`, `windows-arm64`, `macos-x64`, `macos-arm64`, `linux-x64`) — [manuale wheel](https://docs.blender.org/manual/en/5.1/advanced/extensions/python_wheels.html). Torch/Triton non sono pratici come wheel ⇒ worker esterno | [S] |
| `gpu.compute.dispatch(shader, x, y, z)` esiste; esempio ufficiale con `GPUShaderCreateInfo`, `compute_source`, `local_group_size` e **image store** — [gpu.compute 5.2](https://docs.blender.org/api/5.2/gpu.compute.html), [esempio gpu.11.py](https://sources.debian.org/src/blender/5.0.1%2Bdfsg-1/doc/python_api/examples/gpu.11.py). Buffer di storage da Python: **non documentati** nei risultati | [S] |
| Live Nodes: 30 file Python, ~7,6k righe, 89 nodi, motore a `bpy.app.timers`, override dei parametri per nome di canale, installer pip in `bpy.utils.user_resource('SCRIPTS', path="modules")`, manifest `blender_version_min = "4.2.0"`, licenza GPL-3.0-or-later; suite `tests/run_tests.py` | [C] |
| Test headless di Live Nodes nel container: **51/51 in 29 s**, dopo l'installazione di `libegl1 libgl1 …` (senza `libEGL.so.1` il processo abortisce) | [M] |
| Warp 1.20.0: CPU "x86_64", driver CUDA assente; **i kernel non si compilano da stringa/stdin** (`exec` non supportato) | [M] |

## 9. Licenze e brevetti (non è consulenza legale)

- Add-on: GPL-3.0-or-later (come Live Nodes). Compatibili: Apache-2.0 (nedo, Warp, Newton), MIT (VSM), BSD (numpy/scipy). **Evitare** `triangle` (licenza non commerciale). [K]
- Checkpoint nedo: licenza dei dati di training da verificare (§1).
- Brevetti PBD su vincoli di pressione (US 7,616,204; US 11,270,041): il piano usa **energia fisica del gas**, non il vincolo PBD; revisione legale prima della release. Scadenza non verificata. [K]
- Non copiare asset/UI di CLO/Marvelous: prendiamo solo il *flusso di lavoro* (idee non protette), con nomi e icone nostri.

## 10. Misure fatte (container: 4 vCPU, 15 GB, Python 3.13.18, numpy 2.5.3, pytest 9.1.1, senza GPU)

| Misura | Risultato |
|---|---|
| `pip install warp-lang scipy` / `bpy==5.3.0` | entrambi OK (pochi secondi) |
| Suite Live Nodes | 51/51 in 29 s |
| Gradiente membrana su Warp-CPU, scatter / gather (50×50 → 150×150 vertici) | 0,10→0,89 ms / 0,32→3,0 ms; JIT iniziale ≈ 1,9 s |

## 11. Cosa **non** ho potuto verificare

1. Paper e video di nedo (training, benchmark, fallimenti) — host bloccato.
2. Dettagli di VBD oltre ai risultati di ricerca (inizializzazione adaptive, Chebyshev); articolo arXiv non apribile dal tool di fetch.
3. API Python `GPUStorageBuf` e buffer di storage per compute in Blender.
4. Licenza del repo `awegroup/Vortex-Step-Method`; stato di scadenza dei brevetti PBD.
5. Rigidezze tipiche dei teli tecnici (servono schede tecniche): ogni numero di materiale nei preset deve avere fonte.
6. `C_D` di lastra piana e Cp di riferimento (valori da manuale), formula della freccia di una trave gonfiabile.
7. Specifiche interne di SurfPlan, comportamento esatto della finestra 2D/3D di CLO.

Per sbloccare 1–3 basta aggiungere `zhoujingyu.com`, `arxiv.org`, `docs.blender.org` all'allowlist dell'ambiente (decisione D7 in `PLAN.md`).
