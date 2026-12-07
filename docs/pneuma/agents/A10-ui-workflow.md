# A10 — UI Workflow (workspace stile software tessile, strumenti, pipeline)

| Campo | Valore |
|---|---|
| Stato | non iniziato |
| Ondata / taglia | 2–3 / **XL** (5–8 sessioni; v0 su `FakeBackend` in W2, v1 con fisica reale in W3) |
| Dipende da | A09 (sessione, binding, `FakeBackend`); A01 (preset, builder); A11 (mappe) e A08 (pattern) per le parti corrispondenti |
| Sblocca | milestone M2 (UI v1), M4 (editor pattern), manuale (A14) |
| GPU | no |
| Branch | `pneuma/A10-ui` |

## 1. Missione
Progettare e implementare l'**esperienza d'uso**: workspace, pannelli, strumenti modali e "pipeline stepper" ispirati ai software per tessile (CLO3D/Marvelous Designer: finestra 2D↔3D, proprietà fisiche con preset, pin/tack/strengthen, mappe di sforzo) e ai software per membrane tese (form-finding → analisi → cartamodello), traducendoli in Blender.

## 2. Perché conta
È ciò che l'utente vede. Il controllo di **forma** ed **elasticità** richiesto vive qui: le leve di PLAN §2.3 devono essere raggiungibili, comprensibili e live. **Limite onesto**: un agente in container cloud non può valutare l'usabilità con una finestra reale; la validazione UX spetta all'utente (vedi §7 e D4).

## 3. Proprietà dei file
Possiedi `pneuma_blender/{ops/, ui/, workspace/}` e `tests/pneuma/ui/**`. **Non toccare** `bind/`, `runtime/` (A09: richiedi API), `viz/` (A11), `livenodes/` (A12). Stringhe UI in inglese (D5), pronte per `bpy.app.translations`.

## 4. Deliverable
`pneuma_blender/ui/{panels_fabric.py, panels_chambers.py, panels_ribs.py, panels_seams.py, panels_scenario.py, panels_sim.py, stepper.py, presets_menu.py, pattern_view.py}` · `ops/{add_*.py, tools_*.py, sim_ops.py, validate_ops.py}` · `workspace/{layout.py, templates.py}` · `docs/pneuma/ui-spec.md` (specifica visiva con wireframe ASCII).

## 5. Task
- [ ] **A10.0** `ui-spec.md`: wireframe e flusso per i casi U1, U3, U4 prima di scrivere codice; elenco di cosa viene da CLO/membrane (RESEARCH §7) e di cosa è nostro (camere a gas).
- [ ] **A10.1** **Workspace "Pneuma"**: vista 3D (simulazione) + vista 2D dei pannelli + pannelli proprietà; creazione programmatica del workspace/layout con fallback se l'API cambia.
- [ ] **A10.2** **Pipeline stepper** (Design → Inflate → Analyze → Pattern → Export): stato per fase, validazioni (da `Design.validate`, codici E/W-DOC → messaggi e oggetti evidenziati), pulsante "Doctor".
- [ ] **A10.3** **Pannello Tessuto**: preset con ricerca (A01), gruppi Stretch (ordito/trama), Shear, Bending (ordito/trama/bias), Buckling ratio, Damping, Density, Friction, **Stiffness scale live** (C6 `fabric.<n>.stiff`), import/export JSON; unità comode (mm, g/m², kN/m) convertite con `pneuma.doc.units`.
- [ ] **A10.4** **Pannello Camere**: pressione bersaglio / volume, modello di gas, temperatura, pompe, valvole, perdite; elenco + **schema 2D della rete pneumatica** (nodi = camere, archi = valvole) disegnato con `gpu`/`blf` (A11 fornisce le primitive di overlay).
- [ ] **A10.5** Pannelli Coste (spina/raggio da curva, segmenti, tappi), Cuciture/Saldature (da spigoli selezionati, *ease*), Tiranti/Ancoraggi, Scenario (gravità, vento, collider), Simulazione (Run/Pause/Step/Reset, tier, backend, FPS/ms/residuo).
- [ ] **A10.6** **Strumenti modali**: *Drag-in-sim* (trascina un vertice con molla → `Controls`), *Pin/Tack/Strengthen*, *Add airbeam* (disegna curva → costa), *Mirror/Array coste* (archi), *Inflate/Deflate* rapido.
- [ ] **A10.7** **Editor pattern 2D**: **P0** pannelli come oggetti mesh piani in una collezione "Pattern" con layout automatico; **P1** vista 2D dedicata (disegno GPU in Image Editor/area propria) con selezione sincronizzata 2D↔3D, linee di grano, corrispondenza delle cuciture, mappa di distorsione (A08/A11); **P2** vincoli parametrici (stretch). Decisione D4.
- [ ] **A10.8** **Template di avvio** ("New → Balloon / Airbeam tent / Drop-stitch panel / LEI kite starter") usando i builder di A01.
- [ ] **A10.9** Tooltip, hint nella status bar, scorciatoie; nessun testo UI senza descrizione.
- [ ] **A10.10** (opzionale) tentativo di **screenshot della UI**: Blender (binario) sotto `xvfb` con Mesa software; se non scaricabile o non funzionante nel container, scrivilo nel Log — non è un requisito.

## 6. Interfacce
Consumi `Session`, `to_design`, `registry` (A09), `pneuma.doc` (A01), mappe (A11), `Pattern` (A08). Produci operatori `pneuma.*` (namespace) e pannelli; nessuna logica fisica. Rispetta la regola: **UI mai bloccata** dal worker.

## 7. Test di accettazione
| ID | Verifica |
|---|---|
| A10-T1 | tutti gli operatori `pneuma.*` eseguibili headless (`bpy.ops` con override di contesto) senza eccezioni su scene di prova (U1 minimale) |
| A10-T2 | ogni `draw()` dei pannelli gira con un `FakeLayout` che registra le chiamate: nessuna eccezione, nessuna proprietà inesistente |
| A10-T3 | pipeline stepper: macchina a stati testata (transizioni valide/non valide, messaggi E/W-DOC mappati) |
| A10-T4 | preset di tessuto: caricamento → modifica → salvataggio JSON round-trip; unità convertite correttamente |
| A10-T5 | **Walkthrough U1** scritto come script di test con `FakeBackend`: crea 3 coste + teli + ancoraggi con soli operatori → `Design.validate() == []` |
| A10-T6 | **Revisione UX umana**: l'utente esegue U1 seguendo il manuale (A14) in < 15 min — *non automatizzabile*; l'esito si annota nel Log |

## 8. Rischi e punti aperti
- **Scope**: l'editor 2D è il pezzo più costoso (rischio 7): a stadi P0→P1→P2; non iniziare P1 prima di M2.
- Compatibilità API UI/workspace di Blender 5.x ([K]: non verificata offline).
- Senza finestra non si valuta l'ergonomia: serve il tuo feedback in M2 (D4).
- Sovrapposizione con A11 (overlay): stabilire presto l'API dei disegni 2D/3D.

## 9. Prompt di avvio (copia-incolla)
```
Sei il sub-agent **A10 UI Workflow** del progetto Pneuma (strutture gonfiabili in Blender; repo Blender-real-time-interactive, branch di integrazione claude/inflatable-structures-modeling-xbbu0f).
Leggi, in ordine: docs/pneuma/PLAN.md §0–§5 (soprattutto §2.3 e §3.4), docs/pneuma/CONTRACTS.md (C2, C6, C9), docs/pneuma/agents/A10-ui-workflow.md, docs/pneuma/RESEARCH.md §7–§8 e il codice UI di riferimento in livenodes/ui/*.py.
Regole: (1) tocca solo i file di tua proprietà (PLAN §6.3); (2) contract-first: se un contratto non basta scrivi docs/pneuma/requests/A10-to-A00-<slug>.md e prosegui con un adattatore locale; (3) test insieme al codice; (4) commit piccoli "A10: <messaggio>" sul branch pneuma/A10-ui; (5) nessuna costante fisica o di materiale senza fonte: TODO(source); (6) non fingere risultati: non dichiarare "UI usabile" senza revisione umana; (7) a fine lavoro esegui tools/pneuma/run_all_tests.sh, compila il Log e riassumi deviazioni e numeri misurati.
Primi passi: A10.0 (ui-spec con wireframe per U1/U3/U4), poi A10.2–A10.4 su FakeBackend (A09 deve avere già la sessione).
```

## 10. Log (da compilare)
| Data | Sessione | Cosa è stato fatto | Numeri misurati | Deviazioni / richieste aperte |
|---|---|---|---|---|
| | | | | |
