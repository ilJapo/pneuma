# A02 — Mesh & Compile (pannelli, coste, camere → `SimModel`)

| Campo | Valore |
|---|---|
| Stato | non iniziato |
| Ondata / taglia | 1 / L (3–5 sessioni) |
| Dipende da | A00 (contratti 1.0); A01 per i `Design` reali (all'inizio usa `Design` costruiti a mano) |
| Sblocca | A03, A04 (fixture), A05, A08, A13 |
| GPU | no |
| Branch | `pneuma/A02-compile` |

## 1. Missione
`compile_design(design, tier) → (SimModel, ModelMap)`: genera le mesh di pannelli e coste, le unisce con cuciture/saldature, costruisce le **camere chiuse** con incidenza faccia–camera con segno, calcola grano, stato di riposo, cerniere, masse, adiacenze (CSR), grafo per nedo e **colorazione dei vertici** per VBD. Più `SimModel.check()` e I/O `.npz`.

## 2. Perché conta
È il punto più fragile del sistema: se il modello compilato non è chiuso, orientato e ben condizionato, ogni solver darà risultati sbagliati *in silenzio*. I fuzz test (con A13) sono parte del compito, non un extra.

## 3. Proprietà dei file
Possiedi `pneuma/mesh/**` e `tests/pneuma/mesh/**`. **Non toccare** `contracts.py`. Policy dipendenze: `numpy` obbligatorio; `scipy` ammesso **come acceleratore opzionale** (es. `scipy.spatial.Delaunay`, `cKDTree`) con fallback NumPy; vietata `triangle` (licenza). Poiché `scipy` non è nel Python di Blender, la compilazione gira nel worker/ambiente con dipendenze (vedi Q7).

## 4. Deliverable
`pneuma/mesh/{panel.py, tube.py, seams.py, chambers.py, rest.py, graph.py, coloring.py, compile.py, simmodel.py, modelmap.py, quality.py, io.py}` + fixture e fuzz test.

## 5. Task
- [ ] **A02.1** `SimModel` e `ModelMap` (da C3) con `check()`: camere chiuse e orientate (`V_c > 0`), nessuna faccia con `area0 ≤ 1e-12`, indici in range, colorazione valida, residuo di cucitura a riposo < 1e-6 m, `n`/massa finiti.
- [ ] **A02.2** **Meshing di pannelli**: poligono (con buchi) → triangoli con lunghezza di spigolo `mesh_hint` (o dal tier). Algoritmo suggerito: ricampiona il bordo → punti interni su griglia esagonale con jitter minimo → Delaunay (`scipy` o Bowyer–Watson NumPy) → scarta i triangoli esterni (test baricentro) → *edge recovery* dei segmenti di bordo mancanti inserendo punti medi → rilassamento Laplaciano leggero. Metriche in `quality.py` (angolo minimo, rapporto d'aspetto); soglia di avviso `W-MESH-0101` se angolo minimo < 15°.
- [ ] **A02.3** **Meshing di coste** (`Rib`): anelli lungo la spina con trasporto parallelo dei sistemi di riferimento, raggio `r(s)`, `segments` dal tier; tappi `flat`/`dome` (calotta emisferica suddivisa); gestione di spine con curvatura forte (errore se `r·κ > 0,8`: `E-MESH-0201`). Griglia di riposo: sviluppo esatto di cilindro/cono; per raggio variabile, sviluppo per fasce con errore d'area dichiarato.
- [ ] **A02.4** **Giunzioni**: v1 supporta (a) estremità libera con tappo; (b) giunzione testa-a-testa di due coste con stesso raggio (anello condiviso, setto opzionale se camere diverse); (c) *T/Y junction patch* (stretch). Tutto il resto → `E-MESH-0301` con messaggio azionabile. Vedi rischio 8 in PLAN §9.
- [ ] **A02.5** **Cuciture e saldature** (`seams.py`): per chiusura del gas le saldature e le cuciture di bordo di camera sono **conformi** (vertici condivisi dopo ricampionamento identico dei due bordi; l'*ease* diventa differenza fra i lati a riposo `face_dminv`, non fra posizioni); per cuciture non conformi/scorrevoli usa **stitch punto-su-bordo** `(i,j,k,r)` come nedo. Documenta la scelta e le conseguenze (**Q1 deciso in A00**: i vertici si fondono e le coordinate di riposo sono per faccia, `face_rest2d (F,3,2)` + `face_panel (F,)`; vedi `adr/0001-contracts-v1.md`).
- [ ] **A02.5b** **Lembi fra camere (U7)**: un pannello-lembo si cuce a una *linea generatrice* di due coste diverse (angolo θ lungo la spina). Serve un `EdgeRef` per linee su `Rib` (domanda Q3). Il lembo non delimita camere ⇒ può usare stitch non conformi; verifica che la tensione trasmessa fra le coste sia ben condizionata.
- [ ] **A02.6** **Camere** (`chambers.py`): `ch_face/ch_id/ch_sign`; test di chiusura = ogni spigolo orientato compare con il suo opposto nell'insieme (tenendo conto dei vertici fusi); volume di riferimento `V0` con origine al baricentro (evita cancellazioni in float32); **camere piatte** (cuscino a due strati) iniziano con un gap minimo (≥ 1 % del lato minimo, `V0 > 1e-9 m³`) altrimenti `E-MESH-0401`; `n_mol = p_abs·V0/(R·T)`.
- [ ] **A02.7** Stato di riposo: `face_rest2d` e `face_dminv` dai pannelli (spazio pattern); `face_grain` da `grain_angle` (pannelli) e da asse/fascia (coste: ordito assiale di default, vedi Q4); cerniere `hinge_*` con `hinge_rest` = angolo a `x0` (pre-formato, default) oppure 0 (piatto, opzione).
- [ ] **A02.8** Masse concentrate (densità areale × area/3 + masse puntuali), `pinned`, ancoraggi → pin o tether verso bersagli fissi, colliders, tether.
- [ ] **A02.9** Adiacenza CSR per update per-vertice (`vert_row_ptr, vert_face, vert_hinge, vert_stitch`), grafo con self-loop (`graph_nbr, graph_ptr`) compatibile col formato di `MeshGraph.build` di nedo (leggi `nedo/nn/network.py`/`nedo/model.py`; **non** dipendere da nedo).
- [ ] **A02.10** **Colorazione** DSATUR: due vertici legati da qualunque elemento (faccia, cerniera — compresi i due vertici opposti —, stitch, tether) hanno colori diversi; riporta il numero di colori (atteso ≲ 12).
- [ ] **A02.11** Conversione al riferimento solver (Y-up) tramite `pneuma.frames` solo qui; `gravity` del `Scenario` convertita.
- [ ] **A02.12** `recompile_incremental(prev, patch)`: modifiche *parametriche* (A01) aggiornano le tabelle senza re-meshing; cache per entità via `content_hash`.
- [ ] **A02.13** I/O `.npz` + `manifest.json` (versione contratti, hash); **fuzz** (con A13): ≥ 500 `Design` casuali → o `SimModel` valido o `PneumaError` con codice; nessun crash.

## 6. Interfacce
Produci `SimModel`/`ModelMap`/`compile_design`. Consumi `Design` (A01) e `Tier` (A00). A03/A04/A05 si appoggiano a questi array: congela i nomi dei campi per primi (anche prima che tutto funzioni) e pubblica una fixture `make_unit_models()` (cubo-camera, cilindro con tappi, patch piano) in `tests/pneuma/mesh/fixtures.py` per sbloccare gli altri.

## 7. Test di accettazione
| ID | Verifica |
|---|---|
| A02-T1 | sfera-palloncino (12 segmenti, calotte a cupola): chiusa, `V` entro il rapporto poliedro-inscritto dell'analitico (documentato), `SimModel.check()` ok |
| A02-T2 | cilindro `r,L` con tappi: `V = π r² L · (n/2π)·sin(2π/n)` entro 1e-6 relativo |
| A02-T3 | cuscino a due pannelli saldati: camera chiusa, `V0 ≥ 1e-9`, orientamento corretto (segno), `n_mol` coerente |
| A02-T4 | due pannelli con suddivisioni diverse cuciti (non conformi): residuo a riposo < 1e-6 m; con `ease = 2 %` la differenza di lunghezza a riposo è 2 % ± 1e-6 |
| A02-T5 | colorazione valida su tutte le fixture; `colors ≤ 12`; verificata anche per vertici opposti di cerniera |
| A02-T6 | fuzz: 500 casi senza crash, tutti con esito definito |
| A02-T7 | compilazione di un modello da ~20k vertici: tempo misurato e registrato (soglia di avviso 2 s su CPU di CI) |
| A02-T8 | determinismo: stesso `Design` + seed → `SimModel` identico (hash) |
| A02-T9 | due coste affiancate collegate da un lembo (U7): camere distinte e chiuse, lembo cucito a due generatrici con residuo < 1e-6 m |

## 8. Rischi e punti aperti
- **Chiusura del gas vs cuciture non conformi**: con stitch il bordo non è topologicamente chiuso → la scelta conforme per i bordi di camera (A02.5) è una decisione di progetto da validare con G01/G03.
- Robustezza di Delaunay vincolata e di junction fra coste: limitare lo scope v1, errori chiari.
- Prestazioni in Python puro: vettorizzare con NumPy; niente loop per-vertice > 20k.
- Orientamento delle normali dei tappi e dei setti fra camere (segno doppio).

## 9. Prompt di avvio (copia-incolla)
```
Sei il sub-agent **A02 Mesh & Compile** del progetto Pneuma (strutture gonfiabili, app standalone; repo Blender-real-time-interactive, branch di integrazione claude/inflatable-structures-modeling-xbbu0f).
Leggi, in ordine: docs/pneuma/PLAN.md §0–§5, docs/pneuma/CONTRACTS.md (C1–C3, C9), docs/pneuma/agents/A02-mesh-compile.md e docs/pneuma/RESEARCH.md §3–§4.
Regole: (1) tocca solo i file di tua proprietà (PLAN §6.3); (2) contract-first: se un contratto non basta scrivi docs/pneuma/requests/A02-to-A00-<slug>.md e prosegui con un adattatore locale; (3) test insieme al codice; (4) commit piccoli "A02: <messaggio>" sul branch pneuma/A02-compile; (5) nessuna costante fisica o di materiale senza fonte: TODO(source); (6) non fingere risultati; (7) a fine lavoro esegui tools/pneuma/run_all_tests.sh, compila il Log e riassumi deviazioni e numeri misurati.
Primi passi: A02.1 e la fixture make_unit_models() (sblocca A03/A04), poi A02.3 (coste), A02.2 (pannelli), A02.5–A02.6 (cuciture e camere), infine colorazione, incrementale e fuzz.
```

## 10. Log (da compilare)
| Data | Sessione | Cosa è stato fatto | Numeri misurati | Deviazioni / richieste aperte |
|---|---|---|---|---|
| | | | | |
