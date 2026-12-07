# A12 — Live Nodes Bridge (nodi che pilotano e leggono la simulazione)

| Campo | Valore |
|---|---|
| Stato | non iniziato |
| Ondata / taglia | 3 / M (2–3 sessioni) |
| Dipende da | A09 (`registry.py`: `driver_namespace["pneuma_sessions"]`, API duck-typed); A04 (nomi dei canali pneumatici, C6) |
| Sblocca | caso U6 (performance live), **G11**, demo M3 |
| GPU | no |
| Branch | `pneuma/A12-livenodes` |

## 1. Missione
Collegare la simulazione a **Live Nodes** (add-on esistente del repo, motore a timer, ~89 nodi, famiglie CHOP/TOP/DAT): nodi che inviano **controlli** (pressione, pompe, valvole, perdite, vento, rigidezza) e leggono **telemetria** (pressioni, volumi, forze aero, FPS) come canali CHOP, così MIDI/OSC/audio/LFO possono "suonare" la struttura.

## 2. Perché conta
È l'implementazione concreta di "controllo live di forma ed elasticità" (U6). L'accoppiamento deve restare **lasco**: nessun import fra le due estensioni, solo l'API duck-typed nel `driver_namespace` di Blender.

## 3. Proprietà dei file
**Unico agente autorizzato a modificare `livenodes/`.** Possiedi: `livenodes/nodes/pneuma.py` (nuovo) e `tests/pneuma/livenodes_bridge.py`. Modifiche minime ammesse al resto di Live Nodes (solo quelle necessarie): in `livenodes/__init__.py` **un import** e **una voce in `NODE_MODULES`** (è il meccanismo esistente: i moduli di nodi sono elencati esplicitamente); rigenerare `docs/NODES.md` con `tools/gen_node_reference.py`; eventuale voce in `livenodes/examples.py` (lista `EXAMPLES` + operatori di caricamento: leggi prima come sono costruiti). **Non ricostruire** `dist/livenodes.zip` (artefatto binario versionato) senza chiedere. Tutto il resto di `livenodes/` e `tests/run_tests.py` restano intatti.

## 4. Deliverable
`livenodes/nodes/pneuma.py` con `classes = (…)` (convenzione del repo) · 2 righe in `livenodes/__init__.py` · `tests/pneuma/livenodes_bridge.py` (runner headless nello stile di `tests/run_tests.py`: `@test`, `new_tree/node/link/cook/out`) · esempi di grafo · aggiornamento di `docs/NODES.md`.

## 5. Task
- [ ] **A12.0** **Leggi il codice esistente** prima di scrivere: `livenodes/core/{tree,engine,data}.py` (classe base `LNNode`, `ln_init`, `add_out('CHOP')`, `cook(ctx, inp)`, `ctx.p/state/dt`, contenitore CHOP), `livenodes/nodes/chop_gen.py` (esempio `LN_LfoCHOP`), `chop_out.py` e `chop_io.py` (nodi che scrivono su proprietà Blender), `livenodes/__init__.py` (registrazione).
- [ ] **A12.1** Nodo **`Pneuma Session CHOP`** (`LN_PneumaSessionCHOP`): sceglie la sessione (nome dal registro), `Run/Pause`, trigger `Reset`, `Quality`; **emette la telemetria** (C6: `chamber.<n>.p/V/n/T/mdot`, `sim.fps/ms/residual/maxstrain`, `aero.*`) come canali.
- [ ] **A12.2** **`Pneuma Controls CHOP`**: invia al solver tutti i canali in ingresso il cui nome è un controllo C6 (`chamber.<n>.target`, `chamber.<n>.pump`, `valve.<n>.open`, `leak.<n>.open`, `wind.*`, `gravity.scale`, `fabric.<n>.stiff`, `quality`), con prefisso opzionale e mappatura scala/offset/clamp per canale; passa i canali in uscita (utile per monitor).
- [ ] **A12.3** Nodi ergonomici: **`Pneuma Chamber`** (pressione bersaglio/pompa di una camera), **`Pneuma Valve`**, **`Pneuma Leak`**, **`Pneuma Wind`** (velocità, direzione, raffica, turbolenza, con LFO/rumore interni opzionali), **`Pneuma Fabric Stiffness`**; ognuno traduce parametri e canali in nomi C6 verso `set_controls`.
- [ ] **A12.4** Robustezza: sessione assente/spenta ⇒ il nodo mostra un avviso e **non** solleva eccezioni; rilevamento di nomi non validi (avviso con suggerimento); nessun `import pneuma*` (solo `bpy.app.driver_namespace`).
- [ ] **A12.5** Latenza e **G11**: misura "CHOP → `set_controls` → telemetria" con una sessione fittizia nel `driver_namespace` e con `FakeBackend` reale (A09): il valore deve essere visibile nel cook successivo (≤ 1 frame di ritardo di *propagazione*; la dinamica fisica della pressione è un altro tempo).
- [ ] **A12.6** Esempi di grafo: *manopola MIDI → pressione di camera* (sorgente simulata con `Constant/LFO CHOP` nei test, dispositivo reale solo a mano), *inviluppo audio → raffiche di vento*, *LFO lento → pompa ("respiro")*.
- [ ] **A12.7** Documenta i nodi con lo stile di `docs/NODES.md` (rigenera con lo script) e una breve sezione in `docs/pneuma/` per l'utente.

## 6. Interfacce
Consumi l'API duck-typed `set_controls(dict)`, `telemetry() → dict`, `names() → list[str]` (A09, `registry.py`) e i nomi di C6. Produci nodi Live Nodes. Cambi di C6 ⇒ richiesta ad A00 e aggiornamento di entrambi i lati.

## 7. Test di accettazione
| ID | Verifica |
|---|---|
| A12-T1 | `python tests/run_tests.py` continua **51/51**; il nuovo runner `tests/pneuma/livenodes_bridge.py` passa interamente |
| A12-T2 | `every_node_cooks_unconnected`-style: tutti i nodi Pneuma cuociono senza sessione e senza errori (avviso, nessuna eccezione) |
| A12-T3 | **G11**: canale `chamber.c0.target` → `set_controls` ricevuto entro il cook successivo; telemetria `chamber.c0.p` letta come canale CHOP |
| A12-T4 | mappatura scala/offset/clamp corretta; nomi non validi segnalati |
| A12-T5 | costo per frame dei nodi Pneuma (10 nodi) < 0,5 ms (soglia di avviso; il suo budget viene dal limite di 16 ms del motore) |
| A12-T6 | `docs/NODES.md` rigenerato e coerente con le classi registrate |

## 8. Rischi e punti aperti
- `bpy.app.driver_namespace` può non sopravvivere a ricaricamenti di script/file [K: non verificato]: A09 ri-registra le sessioni all'avvio; i nodi non devono presumere persistenza.
- Cambiare la lista `NODE_MODULES` tocca il file più sensibile di Live Nodes: diff minimo e test completo.
- Deriva fra i nomi di C6 e i nodi: tabella unica condivisa (`CHANNELS` in un modulo di A09 letto da A12 *solo via* `names()`).

## 9. Prompt di avvio (copia-incolla)
```
Sei il sub-agent **A12 Live Nodes Bridge** del progetto Pneuma (strutture gonfiabili in Blender; repo Blender-real-time-interactive, branch di integrazione claude/inflatable-structures-modeling-xbbu0f).
Leggi, in ordine: docs/pneuma/PLAN.md §0–§5 (soprattutto §4.8), docs/pneuma/CONTRACTS.md (C6, C9), docs/pneuma/agents/A12-livenodes-bridge.md, docs/MANUAL.md e docs/NODES.md di Live Nodes, e il codice indicato in A12.0.
Regole: (1) tocca solo i file di tua proprietà (PLAN §6.3) — sei l'unico che può modificare livenodes/, ma solo come descritto nel brief; (2) contract-first: se un contratto non basta scrivi docs/pneuma/requests/A12-to-A00-<slug>.md; (3) test insieme al codice; (4) commit piccoli "A12: <messaggio>" sul branch pneuma/A12-livenodes; (5) nessuna costante fisica senza fonte; (6) non fingere risultati; (7) a fine lavoro esegui tools/pneuma/run_all_tests.sh e python tests/run_tests.py, compila il Log e riassumi deviazioni e numeri misurati.
Primi passi: A12.0 (lettura), poi un solo nodo (Pneuma Session CHOP) con il suo test headless, poi gli altri.
```

## 10. Log (da compilare)
| Data | Sessione | Cosa è stato fatto | Numeri misurati | Deviazioni / richieste aperte |
|---|---|---|---|---|
| | | | | |
