# A09 — Blender Core (estensione, binding scena↔Design, loop di simulazione, worker)

| Campo | Valore |
|---|---|
| Stato | non iniziato |
| Ondata / taglia | 1 / L (3–5 sessioni) |
| Dipende da | A00 (contratti, `FakeBackend`, `frames.py`); A01 per il `Design` completo (all'inizio un sottoinsieme); A05b (`client.py`) per il worker reale |
| Sblocca | A10, A11, A12, gate **G5**, demo M0/M1 |
| GPU | no |
| Branch | `pneuma/A09-blender-core` |

## 1. Missione
L'estensione Blender `pneuma_blender/`: manifest, registrazione, **binding fra oggetti di scena e `Design`**, **sessione di simulazione** (loop a timer, scrittura efficiente delle posizioni nelle mesh), gestione del **worker** fuori processo, preferenze e diagnostica ("doctor"), e il **rendezvous con Live Nodes**.

## 2. Perché conta
È il confine fra il nucleo puro e Blender. Se l'aggiornamento della mesh costa troppo (gate **G5**: ≤ 4 ms per 20k vertici) o la sessione blocca la UI, tutto il resto sembra lento a prescindere dalla fisica.

## 3. Proprietà dei file
Possiedi `pneuma_blender/{__init__.py, prefs/, bind/, runtime/}`, `pneuma_blender/blender_manifest.toml`, `tests/pneuma/blender/**` (test del core). **Non toccare** `ops/ui/workspace` (A10), `viz/` (A11), `livenodes/` (A12).
Riferimenti nel repo: `livenodes/__init__.py` (registrazione, keymap), `livenodes/core/engine.py` (timer e loop), `livenodes/core/deps.py` (installazione pip in cartella utente), `livenodes/blender_manifest.toml` (permessi: `network`, `files`, …), `tests/run_tests.py` (stile dei test headless con `bpy`).

## 4. Deliverable
`pneuma_blender/` con: `__init__.py` (`bl_info` + `register/unregister`), `blender_manifest.toml`, `prefs/`, `bind/{extract.py, to_design.py, props.py, link.py}`, `runtime/{session.py, apply.py, worker_proc.py, registry.py, doctor.py}`; `tests/pneuma/blender/*`.

## 5. Task
- [ ] **A09.1** Manifest dell'estensione (licenza GPL-3.0-or-later, `blender_version_min` coerente con il resto del repo — decisione e motivazione in ADR; **permessi** `network` (worker in LAN) e `files` con descrizione, come in `livenodes/blender_manifest.toml`). Verifica i nomi/valori dei campi con `docs.blender.org` **se raggiungibile** (host bloccato in pianificazione: [K]).
- [ ] **A09.2** Modello di proprietà (`bind/props.py`): `PropertyGroup` per Fabric, Chamber, Rib, Panel, Seam, Valve/Pump/Leak, Scenario; salvataggio nel .blend; tipi di oggetto: pannello = mesh piana/curva chiusa, costa = curva con `radius` per punto, valvola/pompa/perdita = empty, ancoraggi = empty/vertex group, collider = oggetto marcato.
- [ ] **A09.3** `extract.py` (legge `bpy` → dizionario semplice, **unica** parte che importa `bpy`) e `to_design.py` (dizionario → `Design`, **puro Python** e testabile senza Blender); conversione Z-up→Design (nessuna conversione: Design è Z-up; Y-up solo in A02).
- [ ] **A09.4** `session.py`: ciclo di vita (`start/pause/step/reset/stop`), backend selezionabile (`fake`, `vbd-warp-cpu` in-process, `worker`), **recompilazione incrementale** guidata da `Design.diff` (A01): parametrica → aggiorna tabelle; geometrica → ricompila con debounce.
- [ ] **A09.5** `apply.py`: scrittura posizioni (+ normali) nelle mesh bersaglio con `foreach_set` su `mesh.vertices`, shape key o attributo; **misura G5** (20k vertici ≤ 4 ms) e se non basta valuta: shape key, attributo con Geometry Nodes, draw handler GPU. Documenta il metodo scelto con numeri.
- [ ] **A09.6** `worker_proc.py`: avvio del worker (percorso Python configurabile nelle preferenze), `Popen` con pulizia, lettura frame via `client.py` (A05b) in thread; **mai** chiamate `bpy` fuori dal thread principale; il timer applica l'ultimo frame completo.
- [ ] **A09.7** `registry.py`: `bpy.app.driver_namespace["pneuma_sessions"][name] = session_api` con API duck-typed `set_controls(dict) → None`, `telemetry() → dict`, `names() → list[str]` (usate da A12 senza import fra estensioni). Nomi dei canali = C6.
- [ ] **A09.8** `doctor.py`: controlla Python/numpy, `warp` importabile (se in-process), worker raggiungibile, CUDA, versione PSP; installazione assistita con lo stesso schema di `livenodes/core/deps.py` (pip in cartella utente, con avviso e consenso).
- [ ] **A09.9** Proprietà animabili per i controlli (C6): `chamber.<n>.target`, `wind.speed`, … come proprietà su un oggetto "Pneuma Controls" (keyframabili, pilotabili da driver e da Live Nodes).
- [ ] **A09.10** Gestione di undo/redo, salvataggio/caricamento del .blend, re-registrazione senza perdite (`unregister` pulito, nessun timer orfano), chiusura del worker alla chiusura di Blender.
- [ ] **A09.11** Demo M0: sfera che si gonfia in Blender con `FakeBackend` e uno slider di pressione (operatori minimi senza UI elaborata; la UI è di A10).

## 6. Interfacce
Consumi `pneuma.doc` (A01), `pneuma.frames`, `SolverBackend`/`client` (A05), `FakeBackend` (A00). Produci: `Session` + API duck-typed per A12; hook `session.on_frame(cb)` per A11 (viz); `bind.to_design()` per A10.

## 7. Test di accettazione
| ID | Verifica |
|---|---|
| A09-T1 | `bpy` headless: registra/de-registra l'estensione 3 volte senza errori né timer/handler residui |
| A09-T2 | scena di prova → `extract` → `to_design` → JSON identico a quello atteso (golden); `to_design` testabile **senza `bpy`** |
| A09-T3 | demo M0: con `FakeBackend` i vertici della sfera cambiano al variare di `chamber.c0.target`; telemetria letta da `driver_namespace` |
| A09-T4 | **G5**: `apply` di 20k vertici (posizioni + normali) ≤ 4 ms (misura mediana su 200 frame; registrare CPU) |
| A09-T5 | uccidere il worker durante la sim: Blender resta reattivo, sessione segnala `worker-lost`, l'ultimo frame resta visibile |
| A09-T6 | la suite `python tests/run_tests.py` di Live Nodes resta 51/51 con entrambe le estensioni registrate |
| A09-T7 | salva/ricarica .blend: proprietà e collegamenti oggetto→entità del Design preservati |

## 8. Rischi e punti aperti
- Differenze di API fra le versioni di Blender (4.2 LTS … 5.x): dichiarare la versione minima e testare con la `bpy` installata (5.3.0 verificata).
- Overhead di scrittura mesh (G5) e ricalcolo normali: potrebbe richiedere strategie alternative.
- GIL/threading: il thread I/O non deve toccare `bpy`.
- Windows: semantica di `multiprocessing.shared_memory`; non verificabile dal container.
- `msgpack` non garantito nel Python di Blender (Q6): usare il codec con fallback di A05b.

## 9. Prompt di avvio (copia-incolla)
```
Sei il sub-agent **A09 Blender Core** del progetto Pneuma (strutture gonfiabili in Blender; repo Blender-real-time-interactive, branch di integrazione claude/inflatable-structures-modeling-xbbu0f).
Leggi, in ordine: docs/pneuma/PLAN.md §0–§5, docs/pneuma/CONTRACTS.md (C1, C2, C4, C6, C9), docs/pneuma/agents/A09-blender-core.md, docs/pneuma/RESEARCH.md §8, e il codice di riferimento in livenodes/__init__.py, livenodes/core/engine.py, livenodes/core/deps.py e tests/run_tests.py.
Regole: (1) tocca solo i file di tua proprietà (PLAN §6.3); (2) contract-first: se un contratto non basta scrivi docs/pneuma/requests/A09-to-A00-<slug>.md e prosegui con un adattatore locale; (3) test insieme al codice; (4) commit piccoli "A09: <messaggio>" sul branch pneuma/A09-blender-core; (5) nessuna costante fisica o di materiale senza fonte: TODO(source); (6) non fingere risultati; (7) a fine lavoro esegui tools/pneuma/run_all_tests.sh, compila il Log e riassumi deviazioni e numeri misurati.
Primi passi: scheletro dell'estensione + registrazione pulita (A09.1, A09-T1), poi to_design puro (A09.3), poi session con FakeBackend e la misura G5 (A09.4–A09.5).
```

## 10. Log (da compilare)
| Data | Sessione | Cosa è stato fatto | Numeri misurati | Deviazioni / richieste aperte |
|---|---|---|---|---|
| | | | | |
