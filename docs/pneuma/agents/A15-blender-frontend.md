# A15 — Blender Front-end (opzionale): add-on, binding scena↔Design

| Campo | Valore |
|---|---|
| Stato | non iniziato — **opzionale**: parte solo se D9 lo conferma |
| Ondata / taglia | 5 / L (3–5 sessioni) |
| Dipende da | A09 (Session, progetto), A05b (client PSP, worker), A12 (nomi dei canali), A01 (`Design`); A11 per le mappe |
| Sblocca | uso di Pneuma *dentro* Blender: modellazione con gli strumenti di Blender, render |
| GPU | no |
| Branch | `pneuma/A15-blender` |

> **Origine.** Nella v0.1 del piano questo lavoro era diviso fra A09 (Blender Core) e A12 (Live Nodes Bridge) ed era sul cammino critico. Dalla v0.2 (l'app è **standalone**, D2/D9) è un front-end **opzionale** che riusa il nucleo e la `Session` di A09-app. Le task qui sotto sono quelle originali, rinumerate (`A15.a*` = ex A09). Il ponte Live Nodes (ex parte B) è annullato: l'add-on è stato rimosso dal repo.

## 1. Missione
Un'estensione Blender (`pneuma_blender/`) che usa lo stesso nucleo dell'app: **binding fra oggetti di scena e `Design`**, sessione di simulazione (in-process o via worker PSP), aggiornamento efficiente delle mesh e UI minima. Blender serve per modellare con i suoi strumenti, fare render e animare.

## 2. Perché conta (e perché è opzionale)
Dà accesso a curve, scultura, UV, render e al resto dell'ecosistema Blender. Ha costi propri: Python di Blender (3.13 da 5.1) senza `scipy`/`warp`/`torch` (quindi worker), wheel per piattaforma, overhead di aggiornamento mesh (gate G5), nessun test della UI in container. Per questo non è sul cammino critico.

## 3. Proprietà dei file
`pneuma_blender/**` (incluso `blender_manifest.toml`), `tests/pneuma/blender/**`. Non toccare `pneuma_app/**`: chiedi API ad A09.

## 4. Deliverable
`pneuma_blender/{__init__.py, blender_manifest.toml, prefs/, bind/, runtime/, ui_min/}`, test.

## 5. Task
- [ ] **A15.a1** Manifest dell'estensione (licenza GPL-3.0-or-later, `blender_version_min` — decisione e motivazione in ADR; **permessi** `network` (worker in LAN) e `files` con descrizione). Verifica i nomi/valori dei campi con `docs.blender.org` **se raggiungibile** (host bloccato in pianificazione: [K]).
- [ ] **A15.a2** Modello di proprietà (`bind/props.py`): `PropertyGroup` per Fabric, Chamber, Rib, Panel, Seam, Valve/Pump/Leak, Scenario; salvataggio nel .blend; tipi di oggetto: pannello = mesh piana/curva chiusa, costa = curva con `radius` per punto, valvola/pompa/perdita = empty, ancoraggi = empty/vertex group, collider = oggetto marcato.
- [ ] **A15.a3** `extract.py` (legge `bpy` → dizionario semplice, **unica** parte che importa `bpy`) e `to_design.py` (dizionario → `Design`, **puro Python** e testabile senza Blender); conversione Z-up→Design (nessuna conversione: Design è Z-up; Y-up solo in A02).
- [ ] **A15.a4** `session.py`: ciclo di vita (`start/pause/step/reset/stop`), backend selezionabile (`fake`, `vbd-warp-cpu` in-process, `worker`), **recompilazione incrementale** guidata da `Design.diff` (A01): parametrica → aggiorna tabelle; geometrica → ricompila con debounce.
- [ ] **A15.a5** `apply.py`: scrittura posizioni (+ normali) nelle mesh bersaglio con `foreach_set` su `mesh.vertices`, shape key o attributo; **misura G5** (20k vertici ≤ 4 ms) e se non basta valuta: shape key, attributo con Geometry Nodes, draw handler GPU. Documenta il metodo scelto con numeri.
- [ ] **A15.a6** `worker_proc.py`: avvio del worker (percorso Python configurabile nelle preferenze), `Popen` con pulizia, lettura frame via `client.py` (A05b) in thread; **mai** chiamate `bpy` fuori dal thread principale; il timer applica l'ultimo frame completo.
- [ ] **A15.a7** `registry.py`: `bpy.app.driver_namespace["pneuma_sessions"][name] = session_api` con API duck-typed `set_controls(dict) → None`, `telemetry() → dict`, `names() → list[str]` (usate da A12 senza import fra estensioni). Nomi dei canali = C6.
- [ ] **A15.a8** `doctor.py`: controlla Python/numpy, `warp` importabile (se in-process), worker raggiungibile, CUDA, versione PSP; installazione assistita (pip in cartella utente, con avviso e consenso).
- [ ] **A15.a9** Proprietà animabili per i controlli (C6): `chamber.<n>.target`, `wind.speed`, … come proprietà su un oggetto "Pneuma Controls" (keyframabili, pilotabili da driver).
- [ ] **A15.a10** Gestione di undo/redo, salvataggio/caricamento del .blend, re-registrazione senza perdite (`unregister` pulito, nessun timer orfano), chiusura del worker alla chiusura di Blender.
- [ ] **A15.a11** Demo M0: sfera che si gonfia in Blender con `FakeBackend` e uno slider di pressione (operatori minimi senza UI elaborata; la UI è di A10).
- [ ] **A15.a12** UI **minima** in Blender (non ricreare l'editor di A10): pannello *Pneuma* con Run/Pause/Reset, scelta backend/tier, import/export del progetto (`.pneuma.json` di A01) e pressione per camera. Le mappe (A11) si mostrano con attributo + materiale come in A15.a5/A15.a9.
- [ ] **A15.a13** Export dei risultati verso Blender senza add-on: OBJ/glTF/USD della mesh gonfiata (con attributi di strain/pressione) a partire dall'app, così Blender si usa anche solo per render.

## 6. Interfacce
Consumi `pneuma.doc` (A01), `pneuma.frames`, la `Session`/progetto di A09, il client PSP (A05b) e i nomi di C6. Produci l'estensione.

## 7. Test di accettazione
| ID | Verifica |
|---|---|
| A15-aT1 | `bpy` headless: registra/de-registra l'estensione 3 volte senza errori né timer/handler residui |
| A15-aT2 | scena di prova → `extract` → `to_design` → JSON identico a quello atteso (golden); `to_design` testabile **senza `bpy`** |
| A15-aT3 | demo M0: con `FakeBackend` i vertici della sfera cambiano al variare di `chamber.c0.target`; telemetria letta da `driver_namespace` |
| A15-aT4 | **G5**: `apply` di 20k vertici (posizioni + normali) ≤ 4 ms (misura mediana su 200 frame; registrare CPU) |
| A15-aT5 | uccidere il worker durante la sim: Blender resta reattivo, sessione segnala `worker-lost`, l'ultimo frame resta visibile |
| A15-aT7 | salva/ricarica .blend: proprietà e collegamenti oggetto→entità del Design preservati |

## 8. Rischi e punti aperti
- Differenze di API fra le versioni di Blender (4.2 LTS … 5.x): dichiarare la versione minima e testare con la `bpy` installata (5.3.0 verificata).
- Overhead di scrittura mesh (G5) e ricalcolo normali: potrebbe richiedere strategie alternative.
- GIL/threading: il thread I/O non deve toccare `bpy`.
- Windows: semantica di `multiprocessing.shared_memory`; non verificabile dal container.
- `msgpack` non garantito nel Python di Blender (Q6): usare il codec con fallback di A05b.

## 9. Prompt di avvio (copia-incolla)
```
Sei il sub-agent **A15 Blender Front-end (opzionale)** del progetto Pneuma (strutture gonfiabili, app standalone; repo Blender-real-time-interactive, branch di integrazione claude/inflatable-structures-modeling-xbbu0f).
Leggi, in ordine: docs/pneuma/PLAN.md §0–§5, docs/pneuma/CONTRACTS.md, docs/pneuma/agents/A15-blender-frontend.md, docs/pneuma/RESEARCH.md §8, il brief di A09 (Session).
Regole: (1) tocca solo i file di tua proprietà (PLAN §6.3); (2) contract-first: richieste in docs/pneuma/requests/; (3) test insieme al codice; (4) commit piccoli "A15: <messaggio>" sul branch pneuma/A15-blender; (5) nessuna costante fisica senza fonte; (6) non fingere risultati; (7) a fine lavoro esegui tools/pneuma/run_all_tests.sh, compila il Log e riassumi deviazioni e numeri misurati.
Primi passi: scheletro dell'estensione + registrazione pulita (A15.a1, A15-aT1), poi to_design puro (A15.a3), poi la misura G5 in Blender (A15.a5).
```

## 10. Log (da compilare)
| Data | Sessione | Cosa è stato fatto | Numeri misurati | Deviazioni / richieste aperte |
|---|---|---|---|---|
| | | | | |
