# ADR 0001 — Contratti v1.0 (candidata rc1)

| Campo | Valore |
|---|---|
| Stato | **proposto — in attesa del gate G0** (approvazione dell'utente) |
| Data | 2026-12-12 |
| Autore | A00 Foundation (eseguito in una sessione unica, senza sub-agent) |
| Riguarda | `pneuma/contracts_v1.py` (nuovo, **non ancora adottato dal nucleo**), `pneuma/errors.py` e `pneuma/frames.py` (estesi in modo compatibile), `docs/pneuma/CONTRACTS.md`, tutti gli agenti A01–A15 |

## Contesto
`CONTRACTS.md` v0.1 era una bozza con lacune emerse scrivendo i brief (Q1–Q10). Ogni errore nei contratti si moltiplica per ogni agente che li usa, quindi A00 li ha trasformati in codice tipizzato e **testato**, e ha chiuso le domande con una decisione scritta. Il codice è la fonte di verità; `CONTRACTS.md` lo descrive.

### Cosa è successo durante il lavoro
Mentre scrivevo A00, altre sessioni hanno integrato sul branch la **fase 1 del nucleo**: un `pneuma/contracts.py` ridotto (sottoinsieme, 88 righe), il modello di documento `pneuma/doc` (`Tube`, `Shell`, `Flap`, `Membrane`), il compilatore di mesh, il solver VBD in Warp, un prototipo di UI e il PLAN v0.3 (strutture ibride). Non potevo saperlo: il mio ultimo `fetch` era precedente. Per non rompere un codice funzionante (61 test propri, misure su GPU nel suo rapporto) **non ho sostituito** i loro file: la mia candidata vive in `pneuma/contracts_v1.py`, accanto al loro `contracts.py`. Tre file erano in conflitto diretto e li ho risolti così:
- `pneuma/errors.py`: tengo il mio, che è un **sovrainsieme compatibile** (stessa firma `PneumaError(code, message)`, più registro e contesto). I codici di `contracts_v1` stanno nel blocco riservato `E-DOC-09xx` / `W-DOC-0901`, perché il nucleo usa già `E-DOC-0000…0402` con altri significati.
- `pneuma/frames.py`: tengo il loro `to_solver/from_solver` **invariati** (float64 per qualsiasi ingresso: il bridge della UI e il compilatore ne dipendono) e aggiungo `mat_to_solver`, `mat_from_solver`, `transform_to_solver`.
- `pneuma/contracts.py`, `pneuma/doc`, `pneuma/__init__.py`, `gas/`, `mesh/`: **i loro**, senza modifiche.

## Decisioni
Tabella sintetica in `CONTRACTS.md` (sezione finale). Qui le motivazioni e chi ne è toccato.

**Q1 — vertici fusi, riposo per faccia.** I vertici delle cuciture/saldature di bordo camera sono condivisi (serve alla chiusura del gas). Un vertice condiviso appartiene a più pannelli con più coordinate di riposo, quindi `rest2d`/`panel_id` per vertice non esprimono lo stato di riposo. Si usano `face_rest2d (F,3,2)` e `face_panel (F,)`; `face_dminv` resta. *Alternativa scartata:* vertici duplicati con vincoli di uguaglianza (rompe `V = Σ sign·V_f` e raddoppia i gradi di libertà del gas). *Conseguenze:* A02 produce i campi; A03 legge `face_dminv`/`face_rest2d`; **A06 deve adattare l'ingresso di nedo** (il suo `garment.npz` ha un riposo per vertice — da verificare nel codice di nedo, non l'ho aperto in questa sessione).

**Q2 — `Weld`.** `Weld(id, a: EdgeRef, b: EdgeRef, width=0.0, chambers=())`. Una saldatura unisce due bordi e dichiara le camere che delimita. A02 ne ricava i confini; la chiusura delle camere la verifica A02.

**Q3 — tipi mancanti.** Definiti in `contracts.py`. `EntityRef` è la stringa `"<kind>/<id>"` (kind `panels|ribs|welds`), la stessa forma dell'esempio JSON già presente nel piano. `EdgeRef(entity, index, kind, t0, t1)`: `kind` = `outline` (lato di un pannello), `ring` (anello di una costa a un punto della spina), `generatrix` (linea lungo la costa a un segmento angolare, per i lembi cuciti alle coste, A02.5b); `t0..t1` permette sotto-intervalli. `VertexRef(entity, u, v)`: coordinate nel pattern (pannello) o ascissa curvilinea e angolo (costa). `Transform3D` = posizione + quaternione `(w,x,y,z)`.

**Q4 — grano delle coste.** `Rib.grain = axial | hoop | bias45`, default `axial`. Cambia la rigidezza assiale/anulare, quindi G05/G06.

**Q5 — `Controls`.** `values` (nomi C6), `pin_targets (N,3)`, `body_transforms: dict[str, Transform3D]`. **"Latest wins" per chiave**: il backend fonde ogni nuovo `Controls` (`merged_with`). *Motivo:* una UI che invia solo il cursore cambiato non deve azzerare gli altri. *Differenza dalla proposta:* `Transform3D` al posto di `Mat4` (più compatto, nessuna ambiguità riga/colonna).

**Q6 — codec PSP.** JSON con prefisso di lunghezza di default; msgpack solo se importabile; shared memory binaria. Il nucleo non importa msgpack (verificato da `test_import_hygiene.py`). Il codec vive in A05b.

**Q7 — dove gira `compile_design`.** In-process nell'app; nel worker se c'è un worker o A15. `contracts/frames/doc` restano solo-numpy (test).

**Q8 — camere piatte.** Vuoto iniziale ≥ 1 % del lato minimo e `V0 > 1e-9 m³`, altrimenti `E-MESH-0401` (registrato in `errors.py`); `hinge_rest` pre-formato di default, opzione "piatto". La logica è di A02; qui c'è solo il contratto e il codice di errore.

**Q9 — semantica di `step` e colonne.** `dt` è l'intervallo totale, diviso in `substeps` (la suite lo verifica: `sim_time` avanza di `dt`). Colonne `CHAMBER_COLUMNS = (p_gauge, V, n, T, mdot)`. `mdot` è il flusso netto *medio dell'ultimo passo* (0 dopo load/reset): l'ho precisato perché il test di snapshot l'ha fatto emergere (vedi Verifica).

**Q10 — comandi di `Session`.** Schema `COMMANDS` e `validate_command` in `contracts.py`. `apply_patch` usa un sottoinsieme di RFC 6902 (`add`, `replace`, `remove`, percorsi tipo `/fabrics/nylon/k_warp`): è una **proposta** per A01 (diff/patch) e A09; se A01 trova un formato migliore lo chiede con una richiesta.

**Q11 (nuova) — `SolverBackend.snapshot()`.** `reset(snapshot)` era nel contratto ma nessun metodo restituiva uno snapshot; `Session.snapshot/restore` (A09.1) non era realizzabile. Aggiunto `snapshot() → StateSnapshot`.

## Altre scelte che chiedono la tua approvazione
1. **Tutto `frozen`, sequenze come `tuple`.** Più sicuro (hash, nessuna mutazione accidentale), ma le modifiche si fanno con patch o `dataclasses.replace`. I `dict` interni restano mutabili per convenzione ("trattali come immutabili").
2. **L'`id` viene dalla chiave della mappa** nel JSON compatto (l'esempio del piano non lo ripeteva); `validate()` segnala `E-DOC-0002` se chiave e id differiscono.
3. **`Gas`:** `n_mol` oppure `p_gauge_init` (vince `p_gauge_init`); default `p_gauge_init = 0`.
4. **Valori dei Tier:** punti medi degli intervalli di PLAN §4.6; `edge_length_scale`, la tolleranza e il tetto di vertici di "reference" sono segnaposto `TODO(calibrate)` (A13 li ricalibra).
5. **`Design.validate()` fa solo controlli strutturali** (id, riferimenti, intervalli); chiusura delle camere e geometria sono di A02.
6. **Versione:** `VERSION = "1.0rc1"` finché non approvi G0; poi `"1.0"`. Un documento con versione maggiore dell'attuale viene rifiutato (`E-DOC-0004`); versioni precedenti (`0.x`) sono accettate perché lo schema non è ancora stato usato.
7. **Aggiunte non richieste dal brief ma necessarie:** `ModelMap`, `ChamberTable/PortTable/FabricTable/ColliderTable` (i campi `chambers/ports/fabrics/colliders` di C3 erano "tabella" senza struttura), `Expectation`/`GoldenScene` (C7), `SimModel.check_shapes()`.

## Conseguenze per gli altri agenti (da leggere prima di lanciarli)
Questa tabella vale **se** `contracts_v1` viene adottato; la scelta è la decisione 0 di `G0-review.md`.

| Agente | Cosa cambia |
|---|---|
| A01 | implementa `diff/patch` sul JSON del `Design` (sottoinsieme RFC 6902); estende `validate` con regole di dominio; non cambia i tipi |
| A02 | produce `face_rest2d/face_panel`, le quattro tabelle e `ModelMap`; usa `SimModel.check_shapes()` come prima barriera; `E-MESH-0401/0402` |
| A03/A04 | leggono `face_dminv`, `face_grain`, `ChamberTable`; nessun accesso a `rest2d` per vertice |
| A05/A06 | implementano `snapshot()`; passano la suite di conformità (`pneuma/testing/conformance.py`); A06 adatta l'ingresso di nedo al riposo per faccia |
| A09 | usa `COMMANDS/validate_command`, `Controls.merged_with`, `snapshot/reset` |
| A13 | estende la suite; ricalibra i Tier |

## Verifica (misurata in questa sessione)
- Prima del merge: **70 test miei verdi in 0,77 s** su Python 3.11.18, 3.12.3 e 3.13.18 (numpy 2.4–2.5). Dopo il merge con il remoto: **149 test verdi, 1 saltato in 36 s** (Python 3.13.18, warp 1.20.1 su CPU): i 61 test del nucleo (invariati rispetto alla base, che li passa da sola) più i miei 85. Il test saltato richiede la GPU NVIDIA. Fra i miei:
  - round trip JSON e hash stabile del `Design` (esempio di `CONTRACTS.md` letto dal file, più un documento con ogni tipo di entità);
  - 1000 vettori casuali nei due sensi, `det(R) = +1`, gravità `(0,0,−9.81) → (0,−9.81,0)`, destrorsità conservata;
  - `FakeBackend` supera i **9 controlli di conformità**, e **7 backend volutamente difettosi vengono bocciati** dal controllo giusto (allocazione in `read`, non determinismo, legge dei gas violata, `dt` per sotto-passo, `set_controls` che solleva, `reset` ignorato, buffer di dimensione errata accettato);
  - import hygiene in un sottoprocesso isolato: nessun `warp/scipy/bpy/torch/triton/msgpack` (e il rilevamento è stato provato su un modulo noto).
- La suite Live Nodes: era **51/51 in 13 s** con `bpy 5.3.0` quando l'ho eseguita (A00-T2). Poco dopo il remoto ha **rimosso l'add-on Live Nodes**: A00-T2 non si applica più e ho tolto dal workflow il job `live-nodes`.
- Il controllo di conformità sugli snapshot ha trovato un'imprecisione del *mio test*, non del backend: `mdot` non è ripristinabile (è un flusso dell'ultimo passo). Corretto il test e precisato il contratto (Q9).

## Cosa NON è verificato
- Il workflow CI **non è mai stato eseguito su GitHub** (sintassi validata con PyYAML; le versioni delle action `checkout@v4` e `setup-python@v5` sono quelle che conosco, non controllate sul sito).
- Python: la suite passa (70/70) su **3.11.18, 3.12.3 e 3.13.18**, ognuna in un venv con numpy 2.4–2.5; **3.14** (l'ambiente pinnato di nedo) non è stato provato.
- `bootstrap_env.sh` provato in 3,2 s su un ambiente che aveva già numpy/pytest/pyyaml: **non è un container pulito**; i percorsi `--solver`, `--blender`, `--system-libs` non sono stati eseguiti.
- `FakeBackend` non contiene fisica del tessuto: la mappa pressione→scala è cosmetica e non va usata per misure.
- Il riposo per faccia (Q1) e l'adattamento di nedo (A06) non sono stati provati contro il codice di nedo.
- `contracts_v1` **non è usato dal nucleo**. Il solver reale (`VbdBackend`), provato su CPU con un adattatore di soli tipi, passava 7 controlli su 9; ho chiuso le due lacune (`snapshot()`/`reset(snapshot)`, Q11, e il rifiuto dei buffer errati con `E-SOLV-0002`) e ora passa tutti e 9, con ripresa da snapshot identica bit a bit a una corsa continua; `read` ha un overhead fisso di ~7,4 KB ogni 50 chiamate, indipendente dalla taglia (misurato da 26 a 1986 vertici). Dettagli in `G0-review.md`. Su GPU non provato.
- Il confronto fra il modello `pneuma.doc` del nucleo e il mio `Design` (Rib/Panel/Seam/Weld) è fatto leggendo il codice, non con test di equivalenza.
