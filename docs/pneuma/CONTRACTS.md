# Pneuma — contratti condivisi (CONTRACTS)

> **Versione:** `0.1-draft` è il testo di questo file; **`1.0rc1`** è la candidata di A00 (2026-12-12), implementata e testata in `pneuma/contracts_v1.py` con schema generato `docs/pneuma/contracts_v1.schema.json`. Diventa `1.0` quando l'utente approva il gate **G0**.
> **Stato del codice (importante):** il nucleo di simulazione oggi in uso importa il **sottoinsieme** `pneuma/contracts.py` e il modello di documento `pneuma/doc` (`Tube`, `Shell`, `Flap`, `Membrane`), costruiti nella fase 1 prima che A00 fosse completato. `contracts_v1.py` **non è ancora adottato** dal nucleo: come riconciliare i due (adottare, portare o fondere) è la decisione di G0, descritta in `G0-review.md` e `adr/0001-contracts-v1.md`. Finché non è deciso, in caso di divergenza fra codice e testo vale il codice che il nucleo esegue.
> Cambiare un contratto dopo G0 richiede: richiesta in `docs/pneuma/requests/`, bump di versione qui, ADR.

Indice: [C1 Unità e assi](#c1-unità-e-assi) · [C2 Design](#c2-design-schema-semplificato) · [C3 SimModel](#c3-simmodel-array-compilati) · [C4 SolverBackend e PSP](#c4-solverbackend-e-psp) · [C5 EnergyTerm](#c5-energyterm) · [C6 Controlli e telemetria](#c6-controlli-e-telemetria) · [C7 Scene d'oro](#c7-scene-doro) · [C8 Tier](#c8-tier-di-qualità) · [C9 Errori, log, determinismo](#c9-errori-log-determinismo-versioni)

---

## C1 Unità e assi

| Grandezza | Unità | Note |
|---|---|---|
| lunghezza, massa, tempo | m, kg, s | |
| forza, pressione | N, Pa | **gauge** e **assoluta** sempre distinte nei nomi: `p_gauge`, `p_abs`; atmosfera di default 101 325 Pa |
| temperatura, quantità di gas | K, mol | `R = 8.314462618 J/(mol·K)`; massa molare aria `0.0289647 kg/mol` |
| densità areale | kg/m² | tessuti |
| rigidezza di membrana | N/m | `K = E·t` per direzione (ordito, trama, taglio) |
| rigidezza flessionale di cerniera | N | energia `½·k_b·ℓ·θ²` per spigolo di lunghezza `ℓ` (stessa forma di nedo: `edge_ke`); la mappatura da `D = E t³/12(1−ν²)` la deriva A03 |
| angoli | rad | nella UI anche gradi |

**Assi.** Design e Blender: **Z-up**, destrorso. Solver: **Y-up** (nedo ha la gravità cablata su Y e la sua rete non è equivariante alla rotazione). Conversione ai soli confini (`pneuma/frames.py`, A00):

```python
def to_solver(v):   return (v[0],  v[2], -v[1])   # rotazione propria di −90° attorno a X (det = +1)
def from_solver(v): return (v[0], -v[2],  v[1])
```

**Orientamento.** Triangoli CCW visti dall'esterno di una camera ⇒ normale uscente ⇒ `V > 0`. Dtype: array del solver `float32`; documento e rete del gas `float64`; indici `int32`; flag `bool`.

**Tempo.** Passo del solver di default `dt = 1/300 s` (valore con cui è addestrato nedo); un frame a 60 Hz = 5 sotto-passi.

---

## C2 Design (schema semplificato)

> *rc1 (`contracts_v1.py`):* tutte le dataclass sono `frozen`, le sequenze sono `tuple`, le mappe `dict[id → entità]`. Nel JSON compatto la chiave della mappa fornisce l'`id` (può mancare dentro l'oggetto). Tipi aggiunti (Q3): `EdgeRef` (entità + indice + `kind` `outline|ring|generatrix` + sotto-intervallo `t0..t1`), `VertexRef` (entità + coordinate parametriche `u,v`), `EntityRef` = stringa `"ribs/<id>"`, `Transform3D` (posizione + quaternione `w,x,y,z`), `WindSpec`, `Event`, `Gas`, `Issue`.

Documento **puro Python**, serializzabile in JSON (+ array in `.npz`), senza riferimenti a Blender. Identificatori stringa stabili. Tutti i campi hanno unità SI (C1).

```python
@dataclass(frozen=True)
class Fabric:
    id: str; name: str
    kind: Literal["woven", "film", "elastomer"]
    k_warp: float; k_weft: float; k_shear: float        # N/m
    bend_warp: float; bend_weft: float; bend_bias: float  # N (cerniera)
    buckling_ratio: float = 1.0       # moltiplicatore di rigidezza in compressione (stile CLO); <1 ⇒ tension-field
    max_strain: float | None = None   # limitatore morbido, es. 0.03
    toe_strain: float = 0.0           # regione "crimp" (rigidezza ridotta)
    density: float = 0.2              # kg/m²
    thickness: float = 0.0005         # m (visualizzazione/ingombro)
    damping: float = 0.0; friction: float = 0.6
    gas_tight: bool = True
    source: str = "TODO(source)"      # scheda tecnica/citazione: vietato "TODO" nei preset di release

@dataclass
class Panel:                          # pannello piano di tessuto (pattern 2D)
    id: str; fabric_id: str
    outline: list[tuple[float, float]]     # poligono (i Bézier sono campionati da A09/A10)
    holes: list[list[tuple[float, float]]] = ()
    grain_angle: float = 0.0               # direzione di ordito nel piano del pannello
    placement: Transform3D                 # posa 3D iniziale del pannello (Z-up)
    layer: int = 0                         # per strati sovrapposti/saldature
    mesh_hint: float | None = None         # lunghezza di spigolo desiderata

@dataclass
class Rib:                                 # costa/tubo gonfiabile
    id: str; fabric_id: str; chamber_id: str
    spine: list[tuple[float, float, float]]   # polilinea/curva campionata (Z-up)
    radius: list[float]                       # r(s) per punto della spina
    caps: Literal["flat", "dome", "none"] = "dome"
    segments: int | None = None               # segmenti per anello (default dal tier)
    grain: Literal["axial", "hoop", "bias45"] = "axial"   # Q4: verso dell'ordito sul tubo

@dataclass
class Seam:                                # cucitura fra due bordi
    id: str; a: EdgeRef; b: EdgeRef
    kind: Literal["sew", "weld", "zip"] = "sew"
    ease: float = 0.0                      # differenza di lunghezza intenzionale
    stiffness: float | None = None         # N/m, None = rigida
    slip: bool = False                     # cucitura scorrevole (tiranti drop-stitch)

@dataclass
class Weld: id: str; a: EdgeRef; b: EdgeRef; width: float = 0.0; chambers: tuple[str, ...] = ()   # Q2: saldatura fra due strati, confine di camera

@dataclass
class Chamber:
    id: str; name: str
    gas: Gas                               # n_mol | p_gauge_init, T_K, model: "isothermal"|"polytropic", gamma
    members: list[EntityRef]               # pannelli/coste/saldature che la racchiudono (A02 verifica che sia chiusa)

@dataclass
class Pump:   id: str; chamber_id: str;  flow: float | None; p_max: float | None; curve: list[tuple[float,float]] | None
@dataclass
class Valve:  id: str; a: str; b: str;   a_eff: float; kind: Literal["open","check","relief"]; p_crack: float = 0.0
@dataclass
class Leak:   id: str; chamber_id: str;  a_eff: float
@dataclass
class Tether: id: str; a: VertexRef; b: VertexRef; rest_length: float; k: float; tension_only: bool = True
@dataclass
class Anchor: id: str; ref: VertexRef | EdgeRef; target: Vec3 | BodyRef; stiffness: float | None = None
@dataclass
class Collider: id: str; shape: Literal["plane","sphere","box","mesh"]; params: dict; friction: float = 0.6
@dataclass
class Scenario: gravity: Vec3 = (0, 0, -9.81); atmosphere: float = 101325.0; wind: WindSpec | None = None; events: list[Event] = ()

@dataclass
class Design:
    version: str; units: Literal["SI"] = "SI"
    fabrics: dict[str, Fabric]; panels: dict[str, Panel]; ribs: dict[str, Rib]
    seams: dict[str, Seam]; welds: dict[str, Weld]; chambers: dict[str, Chamber]
    pumps: ...; valves: ...; leaks: ...; tethers: ...; anchors: ...; colliders: ...
    scenario: Scenario
    def validate(self) -> list[Issue]: ...      # codici E-DOC-xxxx, W-DOC-xxxx
    def to_json(self) -> str: ...; @staticmethod def from_json(s): ...
    def content_hash(self) -> str: ...          # per cache e per capire cosa ricompilare
```

Esempio minimo (palloncino sferico gonfiato da una pompa a pressione limitata):

```json
{"version":"0.1","units":"SI",
 "fabrics":{"nylon":{"kind":"film","k_warp":2.0e4,"k_weft":2.0e4,"k_shear":2.0e3,"density":0.08,"source":"TODO(source)"}},
 "ribs":{"balloon":{"fabric_id":"nylon","chamber_id":"c0","spine":[[0,0,0],[0,0,0.001]],"radius":[0.25,0.25],"caps":"dome"}},
 "chambers":{"c0":{"gas":{"p_gauge_init":0.0,"T_K":293.15,"model":"isothermal"},"members":["ribs/balloon"]}},
 "pumps":{"p0":{"chamber_id":"c0","flow":0.002,"p_max":3000.0}}}
```
*(Il palloncino sferico vero è un `Panel` a "gore" o una `Rib` con spina minima: A01/A02 decidono la forma canonica; il JSON serve solo a mostrare lo stile.)*

---

## C3 SimModel (array compilati)

Prodotto da A02 (`compile_design(design, tier) → (SimModel, ModelMap)`), consumato da A03–A08. Struttura per array (SoA), serializzabile in `.npz` con un `manifest.json` (stesso spirito di `garment.npz` di nedo: così A06 può alimentare nedo senza conversioni costose).

| Campo | Shape / dtype | Significato |
|---|---|---|
| `x0`, `v0` | `(N,3)` f32 | posizioni/velocità iniziali **già in Y-up** |
| `face_rest2d` | `(F,3,2)` f32 | coordinate di riposo dei tre angoli di ogni faccia nel piano del suo pannello (**Q1**: sostituisce `rest2d` per vertice; i vertici delle cuciture conformi sono fusi) |
| `face_panel` | `(F,)` i32 | componente (pannello/tubo) della faccia, indice in `component_names` (**Q1**: sostituisce `panel_id`) |
| `mass` | `(N,)` f32 | massa concentrata |
| `pinned` | `(N,)` bool | vertici bloccati (le pose arrivano da `Controls`) |
| `faces` | `(F,3)` i32 | triangoli CCW |
| `face_fabric` | `(F,)` i32 | indice nella tabella `fabrics` |
| `face_grain` | `(F,2)` f32 | direzione di ordito nel riferimento locale della faccia (unitaria) |
| `face_dminv` | `(F,2,2)` f32 | inverso della matrice dei lati a riposo, nel riferimento locale |
| `face_area0` | `(F,)` f32 | area a riposo |
| `hinge_idx`, `hinge_w`, `hinge_rest` | `(H,4)` i32, `(H,)`, `(H,)` f32 | (opposto1, opposto2, bordo_a, bordo_b), peso, angolo a riposo |
| `stitch_idx`, `stitch_r`, `stitch_k` | `(S,3)` i32, `(S,)`, `(S,)` f32 | vertice `i` vincolato al punto `j + r·(k−j)` del bordo `(j,k)` (cuciture non conformi, come nedo) |
| `tether_idx`, `tether_l0`, `tether_k`, `tether_to` | `(T,2)`, `(T,)`, `(T,)`, `(T,)` bool | cavi/tiranti, `tether_to` = solo trazione |
| `ch_face`, `ch_id`, `ch_sign` | `(M,)`, `(M,)`, `(M,)` i8 | **incidenza camera–faccia con segno**: `V_c = Σ sign·V_f` (un setto fra due camere compare due volte con segni opposti) |
| `chambers` | tabella `(C,·)` | `n_mol`, `T_K`, `gamma`, `model`, `p_atm`, nomi |
| `ports` | tabella | pompe, valvole, perdite (da C2) con indici di camera |
| `fabrics` | tabella `(K,·)` | parametri C2 già in unità solver |
| `colliders` | tabella | piani/sfere/box/mesh |
| `vert_row_ptr`, `vert_face`, `vert_hinge`, `vert_stitch` | CSR i32 | adiacenza per l'update per-vertice (VBD) |
| `color` | `(N,)` i32 | colorazione dei vertici (≤ 8 colori tipici; nessun vertice adiacente con lo stesso colore) |
| `graph_nbr`, `graph_ptr` | CSR i32 | grafo di mesh con self-loop (formato di `MeshGraph.build` di nedo) |

`ModelMap`: per ogni vertice/faccia → `(entity_id, u, v)` per picking, mappe di colore, export e per rimappare l'edit incrementale (`recompile_incremental(prev, patch)`).

Invarianti verificati da A02 (`SimModel.check()`): camere **chiuse** (somma dei bordi orientati nulla, `V_c > 0`), nessuna faccia degenere (`area0 > 1e-12`), residuo di cucitura a riposo `< 1e-6 m`, colorazione valida, indici in range.

---

## C4 SolverBackend e PSP

```python
class SolverBackend(Protocol):
    name: str
    def capabilities(self) -> Caps: ...       # device, max_vertices, supporta: self_collision, aero, hessian, graph_capture…
    def load(self, model: SimModel, cfg: SolverConfig) -> None: ...
    def reset(self, snapshot: StateSnapshot | None = None) -> None: ...
    def snapshot(self) -> StateSnapshot: ...                # Q11 (nuovo in rc1): serve a Session.snapshot/restore
    def set_controls(self, c: Controls) -> None: ...        # thread-safe, "latest wins" per chiave (Q5)
    def step(self, dt: float, substeps: int = 1) -> StepStats: ...   # dt = intervallo totale, diviso in `substeps` (Q9)
    def read(self, out: ReadBuffers) -> None: ...           # copia nei buffer forniti (zero-alloc)
    def solve_equilibrium(self, tol: float, max_iters: int) -> StepStats: ...   # modalità quasi-statica (design/pattern)
    def close(self) -> None: ...

@dataclass
class SolverConfig: tier: Tier; dt: float = 1/300; seed: int = 0; device: str = "auto"; backend: str = "vbd-warp"
@dataclass
class StepStats:   sim_time: float; wall_ms: float; iterations: int; residual: float; max_strain: float; volume_error: dict[str, float]
@dataclass
class ReadBuffers: positions: np.ndarray  # (N,3) f32 Y-up
                   velocities: np.ndarray | None; face_strain: np.ndarray | None   # (F,) f32, ≥1 = allungamento
                   face_tension: np.ndarray | None                                  # (F,2) N/m principali
                   chambers: np.ndarray | None                                      # (C,K) f64: p_gauge, V, n, T, mdot, …
```

**Conformance suite** (`pneuma/testing/conformance.py`, A00/A13): ogni backend (fake, vbd-warp, nedo) deve passare gli stessi test: carica/reset deterministico, `step` ripetibile con stesso seed, `read` senza allocazioni, `set_controls` concorrente, camere chiuse mantengono `pV = nRT` entro tolleranza dopo un passo con `Controls` nulli.

### PSP — Pneuma Solver Protocol (v0)

> **Ruolo (v0.2):** l'app standalone usa backend **in-process** (`SolverBackend` diretto). Il PSP serve per un worker isolato/remoto e per il front-end Blender (A15): resta nei contratti ma non è sul cammino critico di M1–M2.

- **Controllo:** socket locale (`127.0.0.1`, Unix socket o named pipe) o TCP LAN, messaggi con prefisso di lunghezza; codec **msgpack** se disponibile, altrimenti **JSON** (Q6; il layout della shared memory resta binario). Messaggi: `hello{psp, contracts, caps}`, `load{model_ref, cfg}`, `controls{…}` (solo l'ultimo conta), `run{fps}` / `pause`, `reset{snapshot?}`, `quit`, `frame{seq, stats}`, `error{code, text}`.
- **Dati:** `multiprocessing.shared_memory` (locale) — in remoto i frame viaggiano come blob compressi (delta + quantizzazione opzionale).
- **Layout dello stato condiviso** (seqlock a doppio buffer): header 64 B = `magic 'PNSM'`, `version u16`, `flags u16`, `N u32`, `F u32`, `C u32`, `frame u64`, `t_sim f64`, `seq u64` (pari = stabile), `ms_step f32`, `residual f32`; poi due buffer `positions f32[N·3] | velocities f32[N·3]? | face_strain f32[F]? | face_tension f32[F·2]? | chambers f64[C·K]`. Il writer scrive il buffer inattivo e poi incrementa `seq` due volte; il reader rilegge se `seq` cambia durante la copia.
- **Regole:** il lettore non blocca mai il writer; se il worker muore Blender mostra l'ultimo frame e segnala `worker-lost`; handshake rifiuta versioni PSP incompatibili.

---

## C5 EnergyTerm

```python
class EnergyTerm(Protocol):
    name: str
    def bind(self, model: SimModel, device: str) -> None: ...
    def value(self, x) -> float: ...                       # energia totale del termine
    def grad_scatter(self, x, grad) -> None: ...           # grad += ∂E/∂x  (forma "scatter": nedo, L-BFGS, analisi)
    def vertex_terms(self, x, out_g, out_H) -> None: ...   # forma "gather" per VBD: per vertice g(3) e H(3×3) già proiettata PSD
    def element_stress(self, x, out_strain, out_tension) -> None: ...   # opzionale, per le mappe (A11)
```

Test obbligatori per ogni termine (helper in `pneuma/testing/assertions.py`, A13): **gradiente a differenze finite** centrali (err. rel. ≤ 1e-3 in f32, ≤ 1e-6 in f64); **blocco Hessiano 3×3 semidefinito positivo**; **invarianza rigida** (traslazione/rotazione cambiano `value` < 1e-6 relativo); **coerenza** `grad_scatter` ≡ somma di `vertex_terms.g`.

Proprietà utile già verificata (A04): per il gas isotermo `H_ii = (nRT/V²)·g_i g_iᵀ` con `g_i = ∂V/∂x_i`, perché `V` è affine in ogni vertice.

---

## C6 Controlli e telemetria

Nomi puntati, minuscoli, senza spazi: usabili come ingressi OSC/MIDI diretti (A12), come controlli della UI (A10) e, con A15, come proprietà keyframabili in Blender. Valori float; i booleani sono 0/1; i trigger sono fronti 0→1.

| Controllo (→ solver) | Unità | Note |
|---|---|---|
| `chamber.<name>.target` | Pa (gauge) | pressione bersaglio con regolatore PID della pompa |
| `chamber.<name>.pump` | 0–1 | portata relativa della pompa |
| `valve.<name>.open` | 0–1 | scala di `a_eff` |
| `leak.<name>.open` | 0–1 | |
| `wind.speed` `wind.dir` `wind.gust` `wind.turb` | m/s, deg, 0–1, 0–1 | direzione in gradi attorno a Z (Design) |
| `gravity.scale` | × | |
| `fabric.<name>.stiff` | × | scala di rigidezza **live** (trucco "efficienza non precisione") |
| `quality` | 0/1/2 | Draft / Interactive / Reference |
| `sim.run` `sim.reset` | 0/1, trigger | |

| Telemetria (← solver) | Unità |
|---|---|
| `chamber.<name>.p` `.V` `.n` `.T` `.mdot` | Pa gauge, m³, mol, K, kg/s |
| `sim.fps` `sim.ms` `sim.residual` `sim.maxstrain` | |
| `aero.fx` `aero.fy` `aero.fz` `aero.drag` `aero.lift` | N |

---

## C7 Scene d'oro

Registro in `pneuma/testing/golden.py` (A13), una funzione per scena:

```python
@dataclass(frozen=True)
class GoldenScene:
    id: str                                  # "G01"
    build: Callable[[Tier], Design]
    run: Callable[[SolverBackend, Design, Tier], dict[str, float]]   # metriche misurate
    expected: dict[str, Expectation]         # metrica → (valore | callable, tolleranza per tier)
```
Le scene G01–G12 e le tolleranze sono in `PLAN.md §8.2`. Ogni scena ha una variante "Draft" (mesh grossa) e una "Reference". I risultati si scrivono in `build/golden_report.json` e A13 genera la tabella confrontabile fra backend.

---

## C8 Tier di qualità

```python
@dataclass(frozen=True)
class Tier:
    name: Literal["draft", "interactive", "reference"]
    target_fps: float; max_vertices: int
    substeps: int; iterations: int; tol: float | None
    ring_segments: int; edge_length_scale: float
    optimizer: Literal["vbd", "vbd-cheby", "nedo", "vbd+newton"]
    aero: Literal["off", "newtonian", "vsm", "bem"]
    gas: Literal["isothermal", "polytropic", "polytropic+pipes"]
    self_collision: bool
```
Valori di partenza in `PLAN.md §4.6`; A13 li ricalibra con le misure e li pubblica in `docs/pneuma/adr/`.

---

## C9 Errori, log, determinismo, versioni

- Eccezioni derivate da `PneumaError(code: str)`; codici `E-<MOD>-<nnnn>` (errori), `W-<MOD>-<nnnn>` (avvisi) con messaggio **azionabile** (cosa/dove/come correggere). Nessun `print`: `logging.getLogger("pneuma.<modulo>")`.
- Determinismo: ogni funzione stocastica riceve `seed`; a parità di `Design`, `Tier`, `seed` e backend CPU il risultato è riproducibile bit-a-bit (CUDA: entro tolleranza dichiarata).
- Versioni: `pneuma.__version__`, `contracts.VERSION`, `PSP_VERSION`; i file `.npz`/JSON portano `contracts` e `content_hash`.
- Dipendenze: nucleo = `numpy` (+ `scipy` opzionale, `warp-lang` per i kernel); **vietate** librerie con licenza non commerciale/restrittiva (es. `triangle`). Add-on GPL-3.0-or-later; i terzi devono essere compatibili (Apache-2.0, MIT, BSD).

---

## Decisioni di A00 sulle domande aperte (rc1, in attesa di G0)

Proposte implementate in `pneuma/contracts_v1.py`; motivazioni e conseguenze per ogni agente in `adr/0001-contracts-v1.md`. Il nucleo di fase 1 non le applica ancora (vedi l'intestazione). Colonna "Dove": nel codice di `contracts_v1`.

| ID | Decisione | Dove |
|---|---|---|
| Q1 | Vertici fusi sulle cuciture/saldature conformi; le coordinate di riposo sono **per faccia**: `face_rest2d (F,3,2)` + `face_panel (F,)`; si mantiene `face_dminv`; l'*ease* sta nei lati di riposo | `SimModel` |
| Q2 | `Weld(id, a: EdgeRef, b: EdgeRef, width=0.0, chambers=())` | `Weld` |
| Q3 | Tipi definiti con esempio JSON nei test; `EntityRef` = `"<kind>/<id>"` (kind `panels|ribs|welds`); `BodyRef` = id stringa | `contracts_v1.py`, `tests/pneuma/test_contracts.py` |
| Q4 | `Rib.grain: "axial" \| "hoop" \| "bias45" = "axial"` | `Rib` |
| Q5 | `Controls(values, pin_targets, body_transforms)`; **"latest wins" per chiave** (`merged_with`); pose dei corpi come `Transform3D` (non `Mat4`: più compatto e non ambiguo) | `Controls` |
| Q6 | PSP: JSON con prefisso di lunghezza di default, msgpack se importabile; shared memory binaria; **nessun import di msgpack nel nucleo** | `PSP_VERSION`; codec in A05b |
| Q7 | `compile_design` gira **in-process nell'app**; con worker/A15 gira nel worker; `contracts/frames/doc` restano numpy-only (verificato da test) | `test_import_hygiene.py` |
| Q8 | Camere piatte: serve un vuoto iniziale ≥ 1 % del lato minimo e `V0 > 1e-9 m³`, altrimenti `E-MESH-0401`; `hinge_rest` pre-formato di default, opzione "piatto" | codice di errore registrato; logica in A02 |
| Q9 | `step(dt, substeps)`: `dt` è l'intervallo **totale**; colonne `CHAMBER_COLUMNS = (p_gauge, V, n, T, mdot)`; `mdot` = flusso netto medio dell'ultimo passo (0 dopo load/reset) | `CHAMBER_COLUMNS`, `check_step_time_semantics` |
| Q10 | Comandi `{cmd, args}` con schema validato: `load save apply_patch set_controls run pause reset pick get_frame get_design undo redo`; `apply_patch` = sottoinsieme di RFC 6902 (`add/replace/remove`) sul JSON del `Design` | `COMMANDS`, `validate_command` |
| Q11 *(nuova)* | `SolverBackend.snapshot() → StateSnapshot`: senza, `reset(snapshot)` non ha da dove prenderlo | `SolverBackend` |
