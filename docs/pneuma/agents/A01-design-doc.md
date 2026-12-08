# A01 — Design Doc (modello dati del progetto, validazione, preset tessuti)

| Campo | Valore |
|---|---|
| Stato | non iniziato |
| Ondata / taglia | 1 / M (2–3 sessioni) |
| Dipende da | A00 (contratti 1.0) |
| Sblocca | A02, A08, A09, A13, A14 |
| GPU | no |
| Branch | `pneuma/A01-doc` |

## 1. Missione
Implementare `pneuma/doc/`: il **modello del progetto** (`Design`, C2) come documento puro Python serializzabile, con validazione azionabile, hash di contenuto per la ricompilazione incrementale, **libreria di preset di tessuto con fonti** e *builder* parametrici di strutture canoniche (palloncino, costa, tenda ad archi, pannello drop-stitch, aquilone LEI base).

## 2. Perché conta
È il linguaggio comune fra l'app (A09), Blender (A15, opzionale), compilatore (A02), patterning (A08), test (A13) e manuale (A14). I preset sono ciò che l'utente percepisce come "elasticità": numeri inventati qui = software che mente.

## 3. Proprietà dei file
Possiedi `pneuma/doc/**` e `tests/pneuma/doc/**`; dati in `pneuma/doc/presets/*.json`. **Non toccare** `contracts.py` (richiesta ad A00 se manca un campo).
Vincolo: `pneuma.doc` è **numpy-only** (resta importabile nel Python stock di Blender, per A15).

## 4. Deliverable
`pneuma/doc/{model.py, validate.py, io.py, hashing.py, patch.py, builders.py, units.py}` · `pneuma/doc/presets/{fabrics.json, derive.py, SOURCES.md}` · test.

## 5. Task
- [ ] **A01.1** Implementa le dataclass di `contracts.py` come modello operativo: costruttori con default sensati, `copy_with(**kw)`, riferimenti (`EdgeRef`, …) con risoluzione e controlli.
- [ ] **A01.2** `validate(design) → list[Issue]` con codici stabili: `E-DOC-0001` id inesistente/duplicato, `E-DOC-0002` camera senza membri, `E-DOC-0003` valore non finito o ≤ 0 dove richiesto, `E-DOC-0004` cucitura fra bordi con rapporto di lunghezza fuori da `ease ± tolleranza`, `W-DOC-0101` rigidezza fuori dal range plausibile (< 1 N/m o > 10⁷ N/m), `W-DOC-0102` camera senza pompa né perdita… Ogni codice ha messaggio *cosa/dove/come correggere* e un test che lo provoca.
- [ ] **A01.3** I/O: JSON canonico (chiavi ordinate, float con `repr`), array grandi in `.npz` affiancato; migrazione di versione (`migrate(doc, from, to)`), rifiuto esplicito di versioni future.
- [ ] **A01.4** `content_hash` per entità e globale (SHA-256 su JSON canonico) e `diff(a, b) → Patch` classificando le modifiche in *parametriche* (rigidezze, pressioni: nessun re-meshing) vs *topologiche/geometriche* (serve A02).
- [ ] **A01.5** `units.py`: conversioni (mm↔m, g/m²↔kg/m², N/5cm↔N/m, kPa↔Pa, °C↔K); la UI usa unità comode, il documento solo SI.
- [ ] **A01.6** **Preset di tessuto**: per ogni tessuto una voce con `source` reale. Procedura: cerca la scheda tecnica/pubblicazione, annota resistenza a trazione (N/5 cm), allungamento a rottura, massa areica, spessore; deriva `K = F/(ε·larghezza)` (rigidezza secante in N/m, inclusa la regione "toe" se dichiarata) con `derive.py` **documentando la formula**; se i dati non si trovano scrivi `TODO(source)` e **non inventare**. Candidati: nylon ripstop 40D PU (aquiloni), poliestere 210D PU, nylon TPU (airbeam/drop-stitch), PVC-su-poliestere (gommoni), Dacron, film metallizzato (palloncini foil), lattice (elastomero). Per il lattice/elastomeri la legge lineare è inadeguata: segnalare il limite.
- [ ] **A01.7** `builders.py`: `make_balloon(r, …)`, `make_airbeam(L, r, …)`, `make_arch_tent(n_ribs, span, height, …)`, `make_dropstitch_panel(w, l, thickness, …)`, `make_lei_kite(span, chord, tube_d, …)`, **`make_multichamber_flaps(n, radius, length, flap_width, …)`** (caso guida U7: coste/camere affiancate collegate da lembi di tessuto) → `Design` valido; usati da A13 (scene d'oro), A10 (template) e A14 (esempi).
- [ ] **A01.8** Test, documentazione di modulo (`docs/pneuma/doc-model.md` breve, in inglese, per l'utente sviluppatore).

## 6. Interfacce
Produci: `Design` + `validate` + `diff` + builder + preset. Consumi: `contracts.py`. Chi ti usa: A02 (compilazione), A09 (progetto e comandi), A15 (costruisce `Design` dalla scena di Blender), A13/A14 (builder). Fino a G0 lavora con tipi locali minimi.

## 7. Test di accettazione
| ID | Verifica |
|---|---|
| A01-T1 | round trip JSON/npz per tutti i builder; `content_hash` stabile e sensibile (cambia se e solo se cambia il contenuto) |
| A01-T2 | ogni codice E/W-DOC ha un caso di test che lo provoca e uno che non lo provoca |
| A01-T3 | `diff` classifica correttamente: cambio di `k_warp` → parametrico; spostamento di un punto della spina → geometrico |
| A01-T4 | tutti i builder producono `Design` con `validate() == []` (nessun errore; avvisi ammessi se documentati) |
| A01-T5 | nessun preset con `source` vuota; i `TODO(source)` sono elencati in `SOURCES.md` con cosa manca |
| A01-T6 | `import pneuma.doc` non importa `scipy`/`warp`/`bpy` |

## 8. Rischi e punti aperti
- **Numeri di materiale**: rischio massimo. Le schede tecniche spesso danno solo resistenza e allungamento a rottura, non la rigidezza nel range operativo (pochi %): dichiararlo, includere un campo `confidence` (`datasheet` / `derived` / `placeholder`).
- Troppi parametri per l'utente: i preset devono bastare per il 90 % dei casi.
- Schema che cambia dopo G0: ogni modifica passa da richiesta + ADR.

## 9. Prompt di avvio (copia-incolla)
```
Sei il sub-agent **A01 Design Doc** del progetto Pneuma (strutture gonfiabili, app standalone; repo Blender-real-time-interactive, branch di integrazione claude/inflatable-structures-modeling-xbbu0f).
Leggi, in ordine: docs/pneuma/PLAN.md §0–§5, docs/pneuma/CONTRACTS.md (C1, C2, C9), docs/pneuma/agents/A01-design-doc.md e docs/pneuma/RESEARCH.md §7.
Regole: (1) tocca solo i file di tua proprietà (PLAN §6.3); (2) contract-first: se un contratto non basta scrivi docs/pneuma/requests/A01-to-A00-<slug>.md e prosegui con un adattatore locale; (3) test insieme al codice; (4) commit piccoli "A01: <messaggio>" sul branch pneuma/A01-doc; (5) nessuna costante fisica o di materiale senza fonte: TODO(source) — mai inventare numeri di tessuto; (6) non fingere risultati; (7) a fine lavoro esegui tools/pneuma/run_all_tests.sh, compila il Log e riassumi deviazioni e numeri misurati.
Primi passi: A01.1–A01.3, poi i builder (A01.7) perché sbloccano gli altri agenti; i preset (A01.6) richiedono ricerca web e possono procedere in parallelo.
```

## 10. Log (da compilare)
| Data | Sessione | Cosa è stato fatto | Numeri misurati | Deviazioni / richieste aperte |
|---|---|---|---|---|
| | | | | |
