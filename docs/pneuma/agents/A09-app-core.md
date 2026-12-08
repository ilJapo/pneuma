# A09 — App Core (applicazione standalone: sessione, progetto, comandi, backend)

| Campo | Valore |
|---|---|
| Stato | non iniziato |
| Ondata / taglia | 1 / L (3–5 sessioni) |
| Dipende da | A00 (contratti, `FakeBackend`, `frames.py`); A01 per il `Design` completo (all'inizio un sottoinsieme); A05b (CLI/worker) opzionale |
| Sblocca | A10, A11, A12, A15 (front-end Blender, opzionale), demo M0/M1 |
| GPU | no (sceglie il backend in base all'hardware) |
| Branch | `pneuma/A09-app-core` |

> **Nota v0.2.** Nella v0.1 questo brief era "Blender Core". Con l'app standalone (D2, decisione utente) diventa il **cuore dell'applicazione**; la parte specifica di Blender è passata ad **A15** (opzionale).

## 1. Missione
Il livello applicativo **senza interfaccia grafica**: `Session` (ciclo di vita della simulazione), **file di progetto**, **livello di comandi** serializzabile (usato da UI, CLI e test), scelta automatica del backend sulla macchina, undo/redo, esportazione dei risultati. Tutto ciò che la UI (A10) mostra o modifica passa da qui.

## 2. Perché conta
Separare la `Session` dalla UI permette di sviluppare e testare tutto in container cloud (senza finestra), di cambiare toolkit UI senza toccare la logica e di avere gratis CLI, script e (con A15) Blender come altri "client" dello stesso nucleo.

## 3. Proprietà dei file
Possiedi `pneuma_app/{__init__.py, __main__.py, session/, commands/, project/, prefs/, doctor/, export/}` e `tests/pneuma/app/**`. **Non toccare** `pneuma_app/ui/**` (A10), `viz/` (A11), `live/` (A12), `pneuma_blender/` (A15).

## 4. Deliverable
`pneuma_app/session/{session.py, loop.py, frames.py}` · `commands/{schema.py, dispatch.py}` · `project/{format.py, history.py, autosave.py}` · `prefs/` · `doctor/` · `export/{obj.py, gltf.py, csv.py}` · `python -m pneuma_app` (avvia la UI se A10 c'è, altrimenti modalità headless).

## 5. Task
- [ ] **A09.1** `Session`: `load_design(design|path)`, `compile()`, `start/pause/step/reset`, `set_controls(dict)`, `latest() → Frame` (posizioni, strain, tensioni, telemetria di camera), `on_frame(cb)`, `snapshot/restore`; backend scelto da `Tier` e da `doctor`.
- [ ] **A09.2** **Modello di esecuzione**: il ciclo di simulazione non deve bloccare la UI. Misura se un thread in-process basta (Warp rilascia il GIL durante i kernel? **da verificare**); altrimenti usa un processo locale (worker A05b, PSP). Decisione e numeri in ADR. Regola "latest wins" per controlli e frame.
- [ ] **A09.3** **Livello di comandi** (domanda Q10): comandi JSON `{cmd, args}` con schema validato: `load/save`, `apply_patch(Design.diff)`, `set_controls`, `run/pause/reset`, `pick(ray)`, `get_frame`, `get_design`, `undo/redo`. Stessa API per UI (WebSocket o chiamate dirette), CLI e test; ogni comando ha un test.
- [ ] **A09.4** **File di progetto** `.pneuma` (zip: `design.json`, array `.npz`, anteprima, cache dei risultati) con versione dei contratti e `content_hash`; autosave; **undo/redo** su patch del `Design` (A01 `diff/patch`).
- [ ] **A09.5** Ricompilazione **incrementale**: modifica parametrica ⇒ aggiorna le tabelle; geometrica ⇒ `compile_design` (A02) con debounce; la sim riparte dallo stato più vicino possibile.
- [ ] **A09.6** `doctor`: Python, numpy/scipy, Warp, driver/CUDA (`nvidia-smi`), torch/triton, nedo importabile e versione; **selezione automatica**: `nedo-cuda` solo se l'ambiente è compatibile **e** G3 è "go"; altrimenti `vbd-warp-cuda`, poi `vbd-warp-cpu`; messaggi azionabili (`E-APP-xxxx`).
- [ ] **A09.7** Worker opzionale: avvio locale di un worker (A05b) per isolare crash CUDA o per un ambiente Python diverso (nedo pinnato); riconnessione e `worker-lost`.
- [ ] **A09.8** Controlli e scenari: registro dei canali C6; **timeline di eventi** (`Scenario.events`: apri valvola a *t*, avvia pompa, raffica) per sequenze di gonfiaggio (U3/U7).
- [ ] **A09.9** Esportazione: mesh gonfiata in **OBJ/glTF** con attributi (strain, tensione, pressione di camera) per aprirla in Blender o altrove; CSV della telemetria; rapporto JSON.
- [ ] **A09.10** Modalità headless condivisa con la CLI di A05b (`python -m pneuma run …`); stesso `Session`.
- [ ] **A09.11** Demo M0: con `FakeBackend`, `python -m pneuma_app --headless examples/balloon` gonfia una sfera, stampa la telemetria ed esporta OBJ; con A10 la stessa sessione appare nel viewer.

## 6. Interfacce
Consumi `pneuma.doc` (A01), `compile_design` (A02), `SolverBackend` (A05/A06), `FakeBackend` (A00). Produci: `Session`, schema dei comandi, formato di progetto, esportatori. A10/A11/A12/A15 usano **solo** queste API.

## 7. Test di accettazione
| ID | Verifica |
|---|---|
| A09-T1 | `Session` con `FakeBackend`: `start → step → latest → reset` deterministico; `set_controls` concorrente senza perdite ("latest wins") |
| A09-T2 | ogni comando dello schema ha test di validazione (accettato/rifiutato) e di effetto |
| A09-T3 | progetto: salva → carica → `content_hash` identico; autosave ripristina dopo kill; undo/redo di 20 patch ripristina il `Design` esatto |
| A09-T4 | selezione backend con ambienti simulati (mock di `doctor`): CPU, CUDA senza nedo, CUDA con nedo (go/no-go G3) |
| A09-T5 | la UI non si blocca: con un backend fittizio lento (200 ms/passo) `latest()` risponde in < 5 ms |
| A09-T6 | export OBJ/glTF riletti con un parser: vertici/facce/attributi corretti |
| A09-T7 | `python -m pneuma_app --headless` termina con codice 0 sulla demo M0; funziona in container senza display |

## 8. Rischi e punti aperti
- GIL/threading con Warp: se i kernel non rilasciano il GIL la UI scatta ⇒ processo separato (costo: copia frame, già previsto da PSP).
- Schema dei comandi: troppo ampio all'inizio; partire dai comandi che servono a U7 e crescere.
- Versionamento del formato `.pneuma`: migrazioni da subito (`migrate`).

## 9. Prompt di avvio (copia-incolla)
```
Sei il sub-agent **A09 App Core** del progetto Pneuma (strutture gonfiabili, app standalone; repo Blender-real-time-interactive, branch di integrazione claude/inflatable-structures-modeling-xbbu0f).
Leggi, in ordine: docs/pneuma/PLAN.md §0–§5, docs/pneuma/CONTRACTS.md (C1, C2, C4, C6, C9 e Q10), docs/pneuma/agents/A09-app-core.md.
Regole: (1) tocca solo i file di tua proprietà (PLAN §6.3); (2) contract-first: se un contratto non basta scrivi docs/pneuma/requests/A09-to-A00-<slug>.md e prosegui con un adattatore locale; (3) test insieme al codice; (4) commit piccoli "A09: <messaggio>" sul branch pneuma/A09-app-core; (5) nessuna costante fisica o di materiale senza fonte: TODO(source); (6) non fingere risultati; (7) a fine lavoro esegui tools/pneuma/run_all_tests.sh, compila il Log e riassumi deviazioni e numeri misurati.
Primi passi: Session + FakeBackend + comandi minimi (A09.1, A09.3), poi progetto/undo (A09.4), poi doctor e selezione backend (A09.6); la misura del modello di esecuzione (A09.2) appena c'è un backend con costo reale.
```

## 10. Log (da compilare)
| Data | Sessione | Cosa è stato fatto | Numeri misurati | Deviazioni / richieste aperte |
|---|---|---|---|---|
| | | | | |
