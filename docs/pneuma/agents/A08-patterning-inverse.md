# A08 — Patterning & Inverse (dal modello 3D al cartamodello, design inverso)

| Campo | Valore |
|---|---|
| Stato | non iniziato |
| Ondata / taglia | 3 / L (3–5 sessioni) |
| Dipende da | A02 (mesh/SimModel), A03 (energie, sforzi), A05 (`solve_equilibrium`); A01 (Design, builder) |
| Sblocca | milestone M4, gate **G6**, scena G12, esportazione per la fabbricazione |
| GPU | no |
| Branch | `pneuma/A08-patterning` |

## 1. Missione
Il flusso **inverso** tipico dei software per membrane tese e per i gonfiabili di Skouras et al. (SIGGRAPH 2014): dalla forma 3D desiderata ai **pannelli piani** da tagliare, con **compensazione** dell'allungamento indotto dalla pressione, e **esportazione 1:1** (DXF/SVG/PDF a tasselli). In più un **design inverso** leggero: stimare pressioni/pattern perché la forma gonfiata coincida con una forma bersaglio.

## 2. Perché conta
Senza il cartamodello il software è un simulatore; con esso diventa uno strumento di progettazione. Le pipeline di riferimento (form-finding → analisi → *cutting pattern* con compensazione di ordito/trama, `RESEARCH.md §7`) sono a stadi: il nostro "pipeline stepper" (A10) le espone.

## 3. Proprietà dei file
Possiedi `pneuma/design/**` e `tests/pneuma/design/**`. **Non toccare** `pneuma/doc/**` (A01) né `pneuma/mesh/**` (A02): se servono nuovi campi o API, richiesta.
Dipendenze: `numpy`, `scipy` (sparse, `lsqr`), opzionali `ezdxf` (MIT, **verificare** la licenza) e `reportlab` (BSD, **verificare**); in alternativa scrivere DXF/SVG/PDF minimali a mano. Vietate librerie con licenza non compatibile con GPL-3.0-or-later.

## 4. Deliverable
`pneuma/design/{cuts.py, flatten.py, compensate.py, distortion.py, layout.py, export_dxf.py, export_svg.py, export_pdf.py, fit.py}` · `docs/pneuma/patterning-notes.md`.

## 5. Task
- [ ] **A08.1** `flatten.py`: appiattimento di una mesh (porzione tagliata) con **LSCM** o **ARAP** (soluzione lineare con `scipy.sparse`), scelta documentata; per superfici sviluppabili (cilindro/cono) il risultato deve essere esatto (G12).
- [ ] **A08.2** `cuts.py`: tagli indicati dall'utente (curve sulla mesh) + suggerimento automatico di tagli (spigoli a bassa curvatura gaussiana integrata / ricerca di albero di taglio minimo) per ridurre la distorsione; bordi "da cucire" mantengono corrispondenza (`Seam` di A01).
- [ ] **A08.3** `distortion.py`: mappa di distorsione per faccia (variazione di area e di lunghezza lungo ordito/trama) e per spigolo di cucitura (disaccordo di lunghezza) → input per A11.
- [ ] **A08.4** `compensate.py` — **iterazione di punto fisso** (stile Skouras, qui concettuale): (1) simula l'equilibrio gonfiato con `solve_equilibrium`; (2) misura per faccia l'allungamento rispetto al riposo; (3) correggi il contorno 2D dei pannelli (`Panel.outline`, da cui A02 ricava `face_rest2d`) per riportare la forma gonfiata al bersaglio (scalando lungo ordito/trama; aggiungere *ease* alle cuciture); (4) ricompila (A02) e ripeti fino a tolleranza. Report: errore di forma per iterazione (deve decrescere).
- [ ] **A08.5** `layout.py`: disposizione dei pannelli sul foglio (nesting semplice), margini di cucitura (parametro), tacche di allineamento, linea del grano con freccia, etichette; scala 1:1.
- [ ] **A08.6** Esportatori: **SVG** (mm, `viewBox` in mm), **DXF** (unità mm, layer separati: taglio/cucitura/grano/testo; **quadrato di controllo da 10 cm**), **PDF a tasselli** (A4/A3/Letter con crocette di registro e numerazione dei tasselli). Test di rilettura (parsing) e di scala.
- [ ] **A08.7** `fit.py`: **design inverso** in due livelli: (a) fitting di 1–5 pressioni di camera su una forma bersaglio (minimi quadrati con differenze finite sui parametri; ogni valutazione = `solve_equilibrium`); (b) compensazione dei pannelli (A08.4). Mappa di sensibilità opzionale. Nota: la formulazione completa di Skouras (gradienti adjoint) è fuori scope v1.
- [ ] **A08.8** Verifica di fabbricabilità: area totale, perimetro di cucitura, lunghezze di cucitura corrispondenti ± tolleranza, avvisi (`W-PAT-xxxx`).

## 6. Interfacce
Consumi `Design` (A01), `SimModel` (A02), `SolverBackend.solve_equilibrium` (A05), sforzi di A03. Produci: `Pattern{panels2d, seams, grain, notches}`, file di esportazione, mappe di distorsione per A11, API per l'editor 2D di A10 (P1).

## 7. Test di accettazione
| ID | Verifica |
|---|---|
| A08-T1 | **G12**: cilindro e cono sviluppabili: errore di lunghezza < 0,1 %; DXF con quadrato di controllo che, riletto, misura 100 mm ± 0,01 |
| A08-T2 | **G6**: calotta sferica con tagli: errore d'area ≤ 2 % dopo compensazione; l'errore di forma decresce monotonicamente nelle prime iterazioni |
| A08-T3 | export SVG/DXF/PDF: rilettura con parser e verifica di unità, layer, numero di tasselli; nessuna dipendenza con licenza incompatibile |
| A08-T4 | fitting: su una forma bersaglio generata da pressioni note, recupera le pressioni entro 5 % |
| A08-T5 | lunghezze delle cuciture corrispondenti entro `ease ± 0,5 %` dopo la compensazione |
| A08-T6 | tempo di appiattimento per 5k triangoli < 2 s su CPU di CI (soglia di avviso) |

## 8. Rischi e punti aperti
- La compensazione dipende dalla qualità di `solve_equilibrium` (A05): se non converge, il punto fisso è inaffidabile.
- Scelta dei tagli = problema aperto; v1: tagli dati dall'utente + suggerimento euristico.
- Superfici non sviluppabili (sfera): distorsione inevitabile, va mostrata (A11) e non nascosta.
- Formati: DXF ha molte varianti (versione, unità); dichiarare quella supportata.

## 9. Prompt di avvio (copia-incolla)
```
Sei il sub-agent **A08 Patterning & Inverse** del progetto Pneuma (strutture gonfiabili, app standalone; repo Blender-real-time-interactive, branch di integrazione claude/inflatable-structures-modeling-xbbu0f).
Leggi, in ordine: docs/pneuma/PLAN.md §0–§5 e §7 (gate G6), docs/pneuma/CONTRACTS.md (C1–C3, C9), docs/pneuma/agents/A08-patterning-inverse.md e docs/pneuma/RESEARCH.md §4 e §7.
Regole: (1) tocca solo i file di tua proprietà (PLAN §6.3); (2) contract-first: se un contratto non basta scrivi docs/pneuma/requests/A08-to-A00-<slug>.md e prosegui con un adattatore locale; (3) test insieme al codice; (4) commit piccoli "A08: <messaggio>" sul branch pneuma/A08-patterning; (5) nessuna costante fisica o di materiale senza fonte: TODO(source); (6) non fingere risultati; (7) a fine lavoro esegui tools/pneuma/run_all_tests.sh, compila il Log e riassumi deviazioni e numeri misurati.
Primi passi: flatten + export su cilindro/cono (A08.1, A08.6, G12), poi distorsione, poi compensazione (richiede il solver di A05).
```

## 10. Log (da compilare)
| Data | Sessione | Cosa è stato fatto | Numeri misurati | Deviazioni / richieste aperte |
|---|---|---|---|---|
| | | | | |
