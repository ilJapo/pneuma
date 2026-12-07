# A11 — Visualization (mappe di sforzo/pressione, overlay, legende)

| Campo | Valore |
|---|---|
| Stato | non iniziato |
| Ondata / taglia | 2–3 / M (2–3 sessioni; v0 su `FakeBackend`, v1 con sforzi reali) |
| Dipende da | A09 (sessione, hook `on_frame`); A03 (`element_stress`) e A08 (distorsione) per i dati reali |
| Sblocca | A10 (overlay e schema pneumatico), manuale (A14) |
| GPU | no (usa il `gpu` module di Blender) |
| Branch | `pneuma/A11-viz` |

## 1. Missione
Rendere **leggibile** ciò che la simulazione sa: mappe **Strain (%)** e **Stress/Tension (N/m o kPa)** con scala *globale* o *relativa al tessuto* (come nelle Fit Maps di CLO), **Pressione** per camera, **indicatore di grinza** (compressione nel modello tension-field), **distorsione di appiattimento**, curvatura; overlay 3D (frecce di forza/vento, tiranti, ancoraggi, cuciture) e legenda con unità.

## 2. Perché conta
Le mappe sono lo strumento di decisione dell'utente ("dove il tessuto è troppo teso? la costa collassa?"). Le Fit Maps di CLO (Stress in kPa, Strain in %, Fit, Pressure) sono il riferimento d'uso, `RESEARCH.md §7`.

## 3. Proprietà dei file
Possiedi `pneuma_blender/viz/**` e `tests/pneuma/viz/**`. **Non toccare** `ui/ops` (A10) né `runtime` (A09): agganciati con `session.on_frame(cb)`.

## 4. Deliverable
`pneuma_blender/viz/{colormaps.py, legend.py, attributes.py, overlays.py, handlers.py, materials.py, netgraph.py}` · `docs/pneuma/viz-notes.md`.

## 5. Task
- [ ] **A11.1** `colormaps.py`: mappe percettivamente uniformi e adatte al daltonismo, definite **in codice** (es. viridis è CC0 [K: verificare la licenza dei dati prima di copiare tabelle]; in alternativa mappe sequenziali/divergenti costruite da punti noti); test di monotonia della luminanza e degli estremi.
- [ ] **A11.2** `attributes.py`: scrittura di **un solo attributo float** per faccia/punto (`pneuma_strain`, `pneuma_tension`, `pneuma_wrinkle`, `pneuma_distortion`, `pneuma_pressure`) con `foreach_set`; la colorazione avviene nel **materiale/Geometry Nodes** (rampa di colori GPU), non per-vertice in Python → costo CPU minimo.
- [ ] **A11.3** `materials.py`: materiale di anteprima con nodo `Attribute` + rampa; modalità scala *Global* (min/max fissi, stile CLO) e *Fabric* (relativa a `max_strain` del tessuto); legenda con unità.
- [ ] **A11.4** `legend.py` e `overlays.py` con `gpu` + `blf`: legenda, etichette di camera (`p`, `V`), frecce di forza aero (da `aero.*`), vento, linee dei tiranti, ancoraggi, evidenza delle cuciture; **schema 2D della rete pneumatica** (`netgraph.py`) con nodi/archi e valori live.
- [ ] **A11.5** `handlers.py`: registrazione/rimozione sicura dei draw handler; sospensione quando la sessione è ferma o la vista non è visibile.
- [ ] **A11.6** Indicatore di **grinza** da `buckling_ratio`/segno delle deformazioni principali (A03 `element_stress`): mappa 0–1 e marcatori.
- [ ] **A11.7** Dati da A08: mappa di distorsione sul pattern 2D e sul 3D.
- [ ] **A11.8** (opzionale, R7) **tracciati del flusso**: linee di corrente su campo potenziale/analitico attorno alla struttura, solo visualizzazione.

## 6. Interfacce
Consumi `ReadBuffers` (`face_strain`, `face_tension`, `chambers`) via `session.on_frame`, `AeroResult` (A07) per le frecce, mappe di distorsione (A08). Produci funzioni di disegno e attributi; API stabile per A10 (`viz.show(map_id)`, `viz.set_scale(mode, lo, hi)`).

## 7. Test di accettazione
| ID | Verifica |
|---|---|
| A11-T1 | colormap: estremi corretti, luminanza monotona (sequenziali), simmetria (divergenti); funzione `lookup(values, lo, hi)` vettorizzata testata |
| A11-T2 | con `FakeBackend`/dati sintetici l'attributo scritto coincide con i valori attesi (per faccia/punto) e la media faccia→vertice è corretta |
| A11-T3 | costo di aggiornamento dell'attributo ≤ 1 ms per 20k facce (soglia di avviso, mediana su 200 frame) |
| A11-T4 | handler: registrazione/rimozione ripetute senza residui; nessuna eccezione con sessione assente |
| A11-T5 | legenda: tacche "belle" (`nice_ticks`) e unità corrette per ogni mappa (test unitario del solo calcolo) |
| A11-T6 | **Revisione visiva umana** delle mappe su U1/U4 (non automatizzabile in headless): esito nel Log |

## 8. Rischi e punti aperti
- API `gpu`/`blf`/materiali cambiano fra versioni; il disegno non si può verificare visivamente in headless (A11-T6 è umano).
- Rampe di colori nei materiali dipendono dal motore di render (Eevee/Workbench): testare l'anteprima in Workbench.
- Il modello tension-field a bassa risoluzione non cattura grinze fini: l'indicatore è qualitativo.

## 9. Prompt di avvio (copia-incolla)
```
Sei il sub-agent **A11 Visualization** del progetto Pneuma (strutture gonfiabili in Blender; repo Blender-real-time-interactive, branch di integrazione claude/inflatable-structures-modeling-xbbu0f).
Leggi, in ordine: docs/pneuma/PLAN.md §0–§5, docs/pneuma/CONTRACTS.md (C4, C6, C9), docs/pneuma/agents/A11-visualization.md e docs/pneuma/RESEARCH.md §7–§8.
Regole: (1) tocca solo i file di tua proprietà (PLAN §6.3); (2) contract-first: se un contratto non basta scrivi docs/pneuma/requests/A11-to-A00-<slug>.md e prosegui con un adattatore locale; (3) test insieme al codice; (4) commit piccoli "A11: <messaggio>" sul branch pneuma/A11-viz; (5) nessuna costante fisica o di materiale senza fonte: TODO(source); (6) non fingere risultati: la resa visiva si valida solo con una finestra reale; (7) a fine lavoro esegui tools/pneuma/run_all_tests.sh, compila il Log e riassumi deviazioni e numeri misurati.
Primi passi: colormaps + attributo singolo + materiale (A11.1–A11.3) su dati sintetici, poi overlay e schema pneumatico.
```

## 10. Log (da compilare)
| Data | Sessione | Cosa è stato fatto | Numeri misurati | Deviazioni / richieste aperte |
|---|---|---|---|---|
| | | | | |
