# A11 — Visualization (mappe di sforzo/pressione, overlay, legende — indipendenti dal toolkit)

| Campo | Valore |
|---|---|
| Stato | non iniziato |
| Ondata / taglia | 2–3 / M (2–3 sessioni; v0 su `FakeBackend`, v1 con sforzi reali) |
| Dipende da | A09 (`Session`, `on_frame`); A03 (`element_stress`) e A08 (distorsione) per i dati reali; A10 per il rendering finale |
| Sblocca | A10 (mappe, overlay, schema pneumatico), manuale (A14) |
| GPU | no |
| Branch | `pneuma/A11-viz` |

> **Nota v0.2.** Nella v0.1 questo brief era legato a `gpu`/`blf` di Blender. Ora produce **dati di visualizzazione neutri** (campi scalari, tabelle di colore, primitive di overlay); il toolkit scelto da A10 li disegna. Il codice Blender-specifico (attributi, materiali, draw handler) è in A15.

## 1. Missione
Rendere **leggibile** ciò che la simulazione sa: mappe **Strain (%)** e **Tensione (N/m o kPa)** con scala *globale* o *relativa al tessuto* (come le Fit Maps di CLO), **pressione** per camera, **indicatore di grinza**, **distorsione di appiattimento**, curvatura; overlay (frecce di forza/vento, tiranti, ancoraggi, cuciture, lembi) e legende con unità; **schema 2D della rete pneumatica**.

## 2. Perché conta
Le mappe sono lo strumento di decisione ("quale lembo è troppo teso? quale camera collassa?"), centrale per U7. Riferimento d'uso: Fit Maps di CLO (`RESEARCH.md §7`).

## 3. Proprietà dei file
`pneuma_app/viz/**` e `tests/pneuma/viz/**`. **Non toccare** `ui/` (A10: consuma i tuoi dati) né `session/` (A09: aggancia con `on_frame`). `numpy`-only: niente dipendenze grafiche.

## 4. Deliverable
`pneuma_app/viz/{colormaps.py, fields.py, scales.py, legend.py, overlays.py, netgraph.py, wrinkle.py}` · `docs/pneuma/viz-notes.md`.

## 5. Task
- [ ] **A11.1** `colormaps.py`: tabelle 256×3 uint8, sequenziali e divergenti, percettivamente uniformi e adatte al daltonismo, **definite in codice** (viridis è CC0 [K: verificare la licenza dei dati prima di copiare tabelle]); test di monotonia della luminanza e degli estremi.
- [ ] **A11.2** `fields.py`: da `ReadBuffers` a **un campo scalare** per faccia/vertice (`strain`, `tension_max`, `tension_min`, `wrinkle`, `distortion`, `chamber_pressure`) con unità e intervallo; media faccia→vertice corretta; modalità scala *Global* (min/max fissi) e *Fabric* (relativa a `max_strain` del tessuto).
- [ ] **A11.3** `legend.py`: tacche "belle" (`nice_ticks`), etichette con unità, titolo.
- [ ] **A11.4** `overlays.py`: primitive neutre in coordinate mondo — linee, frecce (forze aero, vento, reazioni di ancoraggio), punti, etichette (`p`, `V` per camera) — per tiranti, ancoraggi, cuciture e **lembi** (U7).
- [ ] **A11.5** `netgraph.py`: layout 2D della rete pneumatica (nodi = camere, archi = valvole/pompe/perdite) con valori live e colore per pressione relativa al bersaglio.
- [ ] **A11.6** `wrinkle.py`: indicatore 0–1 da `buckling_ratio` e segno delle deformazioni principali (`element_stress` di A03): qualitativo.
- [ ] **A11.7** Dati da A08: mappa di distorsione del pattern 2D e proiettata sul 3D.
- [ ] **A11.8** (opzionale, R7) linee di corrente su campo potenziale/analitico, solo visualizzazione.
- [ ] **A11.9** Costo: aggiornare tutti i campi per un frame di 20k facce ≤ 1 ms (solo NumPy); niente allocazioni per frame.

## 6. Interfacce
Consumi `ReadBuffers`/`Frame` (A09), `AeroResult` (A07), distorsione (A08). Produci `VizFrame` (campi, LUT, overlay, legenda) che A10 disegna; API stabile: `viz.build(frame, config) → VizFrame`.

## 7. Test di accettazione
| ID | Verifica |
|---|---|
| A11-T1 | colormap: estremi corretti, luminanza monotona (sequenziali), simmetria (divergenti); `lookup(values, lo, hi)` vettorizzata |
| A11-T2 | campi da dati sintetici = valori attesi; media faccia→vertice corretta (mesh di prova) |
| A11-T3 | scala *Global* vs *Fabric*: stesso dato, intervalli attesi |
| A11-T4 | `nice_ticks` e unità corrette per ogni mappa |
| A11-T5 | overlay: numero e coordinate delle primitive per una scena di prova con 2 lembi, 3 tiranti, 2 ancoraggi |
| A11-T6 | costo di `viz.build` ≤ 1 ms per 20k facce (soglia di avviso, mediana su 200 frame) |
| A11-T7 | **Revisione visiva umana** su U7/U4 (non automatizzabile in headless): esito nel Log |

## 8. Rischi e punti aperti
- Il modello tension-field a bassa risoluzione non cattura grinze fini: indicatore qualitativo.
- La resa dipende dal toolkit di A10 (S0): mantenere `VizFrame` semplice e serializzabile (JSON/binario) per web o nativo.

## 9. Prompt di avvio (copia-incolla)
```
Sei il sub-agent **A11 Visualization** del progetto Pneuma (strutture gonfiabili, app standalone; repo Blender-real-time-interactive, branch di integrazione claude/inflatable-structures-modeling-xbbu0f).
Leggi, in ordine: docs/pneuma/PLAN.md §0–§5, docs/pneuma/CONTRACTS.md (C4, C6, C9), docs/pneuma/agents/A11-visualization.md e docs/pneuma/RESEARCH.md §7.
Regole: (1) tocca solo i file di tua proprietà (PLAN §6.3); (2) contract-first: se un contratto non basta scrivi docs/pneuma/requests/A11-to-A00-<slug>.md e prosegui con un adattatore locale; (3) test insieme al codice; (4) commit piccoli "A11: <messaggio>" sul branch pneuma/A11-viz; (5) nessuna costante fisica o di materiale senza fonte: TODO(source); (6) non fingere risultati: la resa visiva si valida solo con una finestra o uno screenshot reale; (7) a fine lavoro esegui tools/pneuma/run_all_tests.sh, compila il Log e riassumi deviazioni e numeri misurati.
Primi passi: colormaps + campi + scale su dati sintetici (A11.1–A11.3), poi overlay e schema pneumatico.
```

## 10. Log (da compilare)
| Data | Sessione | Cosa è stato fatto | Numeri misurati | Deviazioni / richieste aperte |
|---|---|---|---|---|
| | | | | |
