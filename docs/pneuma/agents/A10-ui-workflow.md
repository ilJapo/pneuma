# A10 — UI Workflow (interfaccia standalone stile software tessile)

| Campo | Valore |
|---|---|
| Stato | non iniziato |
| Ondata / taglia | 2–3 / **XL** (5–8 sessioni; **S0** = spike del toolkit all'inizio; v0 su `FakeBackend` in W2, v1 con fisica reale in W3) |
| Dipende da | A09 (`Session`, comandi), A01 (preset, builder); A11 (mappe e overlay), A08 (pattern) per le parti corrispondenti |
| Sblocca | milestone M2 (UI v1, caso U7), M4 (editor pattern), manuale (A14) |
| GPU | no (la vista usa la GPU locale) |
| Branch | `pneuma/A10-ui` |

> **Nota v0.2.** Non c'è più Blender come host: la UI è dell'app. Il toolkit **non è deciso**: lo decide lo spike S0 con misure (decisione D8). Raccomandazione di partenza: **UI web locale** (server Python FastAPI/WebSocket + three.js come moduli ES vendorizzati, senza bundler), perché (1) l'editor 2D dei pannelli e i pannelli proprietà sono semplici in SVG/DOM, (2) un agente in container può **provarla con Playwright e screenshot** (Chromium è preinstallato nei container cloud): è l'unico modo realistico per validare la UI senza finestra, (3) GPU remota gratis. Alternative da confrontare: **Polyscope** (viewer rapido con mappe scalari e ImGui, debole nell'authoring), **Qt/PySide6** (LGPL; buon editing 2D, test offscreen più scomodi).

## 1. Missione
Progettare e implementare l'esperienza d'uso, ispirata a CLO3D/Marvelous Designer (finestra 2D↔3D, proprietà fisiche con preset, pin/strengthen, mappe di sforzo) e ai software per membrane tese (form-finding → analisi → cartamodello), con al centro il caso guida **U7: più camere gonfiabili collegate da lembi di tessuto**. Le leve di forma ed elasticità di PLAN §2.3 devono essere raggiungibili e *live*.

## 2. Perché conta
È ciò che l'utente vede e il più grande rischio di scope nuovo della v0.2 (selezione, gizmo, editor 2D da zero: rischio 13). Per questo: **design-as-code prima** (progetti da script/JSON già utili con la UI minima), UI sottile sopra i comandi di A09.

## 3. Proprietà dei file
`pneuma_app/ui/**` (frontend e server di UI), `tests/pneuma/ui/**`, `docs/pneuma/ui-spec.md`, `docs/pneuma/adr/0002-ui-toolkit.md`. **Non toccare** `session/`, `commands/` (A09: richiedi API), `viz/` (A11), `live/` (A12). Stringhe UI in inglese (D5), pronte per i18n.

## 4. Deliverable
ADR del toolkit con misure · `ui-spec.md` (wireframe ASCII per U7/U1/U4) · app UI (viewer 3D + pannelli + editor 2D di base) · test UI.

## 5. Task
- [ ] **A10.S0 Spike del toolkit (1 sessione, per primo).** Stesso prototipo nei candidati: mesh da **20k vertici** aggiornata a 60 fps mentre `FakeBackend` gira; picking di un vertice/faccia; slider che invia `set_controls`; bozza di editor 2D (disegna un poligono, trascina un punto); test automatico con screenshot. Misure: fps e latenza, righe di codice, installazione su Linux (`pip` soltanto?), licenza compatibile con GPL-3.0-or-later, testabilità in container. Esito: `adr/0002-ui-toolkit.md` con scelta (se non c'è un chiaro vincitore: web).
- [ ] **A10.0** `ui-spec.md`: wireframe e flusso per **U7** (camere + lembi), U1 e U4; cosa viene da CLO/membrane (`RESEARCH.md §7`) e cosa è nostro (camere a gas).
- [ ] **A10.1** Layout: vista 3D + vista 2D dei pannelli + pannelli proprietà + barra di stato (fps, ms, residuo).
- [ ] **A10.2** **Pipeline stepper** (Design → Inflate → Analyze → Pattern → Export) con validazioni (`Design.validate`, codici E/W-DOC → messaggi e oggetti evidenziati) e pulsante "Doctor" (A09).
- [ ] **A10.3** **Pannello Tessuto**: preset con ricerca (A01), gruppi Stretch/Shear/Bending/Buckling/Damping/Density/Friction, **Stiffness scale live** (`fabric.<n>.stiff`), unità comode.
- [ ] **A10.4** **Pannello Camere e rete pneumatica (cuore di D2)**: grafo editabile di camere (nodi) e valvole/pompe/perdite (archi), pressione bersaglio, modello di gas, temperatura; valori live dalla telemetria.
- [ ] **A10.5** **Lembi di tessuto fra camere**: strumento per creare un pannello-lembo agganciato a due bordi (di coste/camere diverse) con *ease*, grano e tensione iniziale; elenco dei lembi con la loro tensione (A11).
- [ ] **A10.6** Pannelli Coste (spina, raggio, tappi, segmenti), Cuciture/Saldature, Tiranti/Ancoraggi, Scenario (gravità, vento, collider), Simulazione (Run/Pause/Step/Reset, tier, backend).
- [ ] **A10.7** Strumenti: *Drag-in-sim* (molla sul vertice → `Controls`), *Pin/Strengthen*, *Add airbeam* (disegna spina), *Mirror/Array* di coste, *Inflate/Deflate*.
- [ ] **A10.8** **Pattern**: **P0** pannelli da script/JSON con layout automatico; **P1** editor 2D di base (poligoni, corrispondenza delle cuciture, linee di grano, mappa di distorsione da A08/A11) con selezione sincronizzata 2D↔3D; **P2** vincoli parametrici (stretch). Decisione D4.
- [ ] **A10.9** Template ("New → Balloon / Multi-chamber arch / Drop-stitch panel / LEI kite starter") con i builder di A01; tooltip e scorciatoie.
- [ ] **A10.10** Harness di test UI: avvio headless, azioni via comandi, **screenshot di riferimento** per le schermate principali.

## 6. Interfacce
Consumi `Session` e comandi (A09), dati di visualizzazione (A11), `Pattern` (A08). Produci la UI; nessuna logica fisica. Regola: la UI non blocca mai il ciclo di simulazione né viceversa.

## 7. Test di accettazione
| ID | Verifica |
|---|---|
| A10-T1 | S0: ADR con misure per ≥ 2 candidati; il prototipo scelto regge 60 fps su 20k vertici sulla macchina di prova (numero e hardware nel Log) |
| A10-T2 | ogni azione della UI produce il comando atteso e un `Design` valido (test a livello di comandi, senza grafica) |
| A10-T3 | pipeline stepper: macchina a stati testata (transizioni valide/non valide, messaggi E/W-DOC mappati) |
| A10-T4 | preset di tessuto: carica → modifica → salva round-trip; unità convertite correttamente |
| A10-T5 | **Walkthrough U7 automatico**: 3 camere + 2 lembi creati solo via UI/comandi → `Design.validate() == []` e screenshot prodotto |
| A10-T6 | screenshot di regressione delle schermate principali (tolleranza dichiarata) |
| A10-T7 | **Revisione UX umana** (tua): U7 completato seguendo il manuale in < 15 min — non automatizzabile; esito nel Log |

## 8. Rischi e punti aperti
- **Scope** (rischio 13): editor 2D e authoring 3D da zero; a stadi, mai P1 prima di M2.
- Due stack (Python + JS) se web: niente bundler, test con Playwright, dipendenze vendorizzate; verificare la licenza di ogni libreria.
- Prestazioni dello streaming vertici (20k × 3 × 4 B ≈ 240 kB/frame ≈ 14 MB/s a 60 fps in locale: **calcolo, non misura**): lo misura S0.
- L'ergonomia vera si valuta solo con te (A10-T7).

## 9. Prompt di avvio (copia-incolla)
```
Sei il sub-agent **A10 UI Workflow** del progetto Pneuma (strutture gonfiabili, app standalone; repo Blender-real-time-interactive, branch di integrazione claude/inflatable-structures-modeling-xbbu0f).
Leggi, in ordine: docs/pneuma/PLAN.md §0–§5 (soprattutto §2.3 e §3.4), docs/pneuma/CONTRACTS.md (C2, C6, C9, Q10), docs/pneuma/agents/A10-ui-workflow.md, docs/pneuma/RESEARCH.md §7 e il brief di A09 (Session e comandi).
Regole: (1) tocca solo i file di tua proprietà (PLAN §6.3); (2) contract-first: se un contratto non basta scrivi docs/pneuma/requests/A10-to-A00-<slug>.md e prosegui con un adattatore locale; (3) test insieme al codice; (4) commit piccoli "A10: <messaggio>" sul branch pneuma/A10-ui; (5) nessuna costante fisica o di materiale senza fonte: TODO(source); (6) non fingere risultati: non dichiarare "UI usabile" senza revisione umana; (7) a fine lavoro esegui tools/pneuma/run_all_tests.sh, compila il Log e riassumi deviazioni e numeri misurati.
Primi passi: A10.S0 (spike del toolkit con misure, ADR 0002), poi A10.0 (ui-spec per U7), poi A10.2–A10.5 su FakeBackend.
```

## 10. Log (da compilare)
| Data | Sessione | Cosa è stato fatto | Numeri misurati | Deviazioni / richieste aperte |
|---|---|---|---|---|
| 2026-12-08 | prototipo v0 | scheletro UI web (`pneuma_app/ui/`): pianta + cartamodello P0, vista 3D, pannelli Fabric/Chamber/Flap, rete pneumatica, slider live, stepper; `ui-spec.md`; bozza ADR 0002 | 25 test pytest; walkthrough U7 col mouse OK; sim finta ~60 Hz su ~4,8k vertici | H1 adattatore locale al posto di A09; H2 entità `flaps` (richiesta A10-to-A00-flap-entity); S0 non completato (un solo candidato); A10-T7 in attesa dell'utente |
