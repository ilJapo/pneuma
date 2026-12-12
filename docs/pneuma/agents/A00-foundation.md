# A00 — Foundation (contratti congelati, scheletro, CI, FakeBackend)

| Campo | Valore |
|---|---|
| Stato | **completato come proposta (`contracts_v1`), in attesa di G0 — da riconciliare con il nucleo di fase 1** (2026-12-12) |
| Ondata / taglia | 0 / S (≈ 1 sessione) |
| Dipende da | — |
| Sblocca | tutti gli altri agenti (gate **G0**, revisione umana) |
| GPU | no |
| Branch | `pneuma/A00-foundation` |

## 1. Missione
Trasformare `docs/pneuma/CONTRACTS.md` (bozza v0.1) in contratti **congelati v1.0** e in codice tipizzato (`pneuma/contracts.py`), e costruire lo scheletro eseguibile su cui lavorano gli altri 14 agenti: pacchetto, test runner, CI, script di bootstrap, `FakeBackend`, suite di conformità dei backend. **Nessuna fisica** qui dentro.

## 2. Perché conta
Ogni errore nei contratti si moltiplica per 14. Il `FakeBackend` permette a UI/bridge (A09–A12) di procedere in parallelo alla fisica. Se A00 è lento o troppo ambizioso, l'intero piano ritarda: tenerlo piccolo, tipizzato e testato.

## 3. Proprietà dei file
Possiedi: `pneuma/__init__.py`, `pneuma/contracts.py`, `pneuma/frames.py`, `pneuma/errors.py`, `pneuma/solver/fake.py`, `pneuma/testing/conformance.py` (scheletro; A13 lo estende), `tools/pneuma/{bootstrap_env.sh,run_all_tests.sh,build_extension.py}`, `.github/workflows/pneuma.yml`, `pyproject.toml` in radice (non esiste ancora; solo sezioni `pneuma`), `docs/pneuma/CONTRACTS.md`, `docs/pneuma/adr/**`, `docs/pneuma/requests/**` (smistamento).
**Non toccare:** `README.md`. Il repo **non ha CI esistente** (`.github/` assente): la crei tu.

## 4. Deliverable
1. `pneuma/contracts.py` — dataclass `frozen` + `Protocol` per C2–C8, con `VERSION = "1.0"`; `to_json/from_json`, `content_hash`.
2. `pneuma/frames.py`, `pneuma/errors.py` (`PneumaError(code)`, registro dei codici, logger `pneuma.<modulo>`).
3. Sotto-pacchetti vuoti con `__init__.py`: `doc/ mesh/ energy/ gas/ solver/ service/ aero/ design/ testing/` + `py.typed`.
4. `FakeBackend` (`pneuma/solver/fake.py`) e `pneuma/testing/conformance.py`.
5. `tools/pneuma/bootstrap_env.sh` (da PLAN §8.3, idempotente), `run_all_tests.sh`, `build_extension.py` (stub per A15: costruisce lo zip come in `README.md`: `cd pneuma_blender && zip -r ../dist/pneuma.zip . -x '*__pycache__*'`).
6. `.github/workflows/pneuma.yml` (ubuntu-latest: bootstrap → pytest unit+scenari → test dell'app headless); nessun job GPU.
7. `docs/pneuma/adr/0001-contracts-v1.md`: elenco delle differenze rispetto a v0.1 e decisioni prese sulle **domande aperte** (CONTRACTS.md, ultima sezione).
8. `docs/pneuma/adr/TEMPLATE.md` e `docs/pneuma/requests/TEMPLATE.md`.

## 5. Task
- [ ] **A00.1** Rileggi CONTRACTS.md riga per riga; chiudi le **domande aperte Q1–Q10** (sezione finale di CONTRACTS.md) con una decisione scritta e motivata; correggi incoerenze interne.
- [ ] **A00.2** Definisci i tipi mancanti: `EdgeRef VertexRef EntityRef BodyRef Transform3D WindSpec Event Gas Issue Caps StateSnapshot Controls Weld`.
- [ ] **A00.3** Scrivi `contracts.py` con docstring sulle unità (SI) e sugli assi; niente logica fisica. Genera `docs/pneuma/contracts.schema.json` (JSON Schema del `Design`) con uno script in `tools/pneuma/`.
- [ ] **A00.4** `frames.py`: `to_solver/from_solver` su vettori, array `(N,3)` e matrici 3×3 (rotazione propria, det = +1); test di andata-e-ritorno.
- [ ] **A00.5** Layout di pacchetto + `pyproject.toml` (marker pytest: `gpu`, `blender`, `slow`, `perf`; `testpaths = ["tests/pneuma"]`).
- [ ] **A00.6** `FakeBackend`: carica un `SimModel` qualsiasi; con `chamber.<n>.target` scala le posizioni dei vertici di ogni camera attorno al suo baricentro con un filtro del primo ordine (costante di tempo 0,3 s) e riporta telemetria coerente con gas ideale (`p = nRT/V`, `V` dalla geometria); `step` deterministico.
- [ ] **A00.7** Suite di conformità (C4): carica/reset deterministico; `step` ripetibile a parità di seed; `read` senza allocazioni; `set_controls` da due thread; camera sigillata con `Controls` nulli mantiene `pV = nRT` entro tolleranza; `close` idempotente.
- [ ] **A00.8** Script `tools/pneuma/*`; verifica su container pulito (tempi inclusi nel Log).
- [ ] **A00.9** CI: scrivi il workflow e valida la sintassi YAML (`python -c "import yaml; yaml.safe_load(open(...))"`); dichiara nel Log che **non è stato eseguito su GitHub** finché non lo è.
- [ ] **A00.10** Pacchetto G0: `docs/pneuma/adr/0001-contracts-v1.md` + riepilogo di una pagina per la tua revisione; **fermati e aspetta l'approvazione** prima di dichiarare i contratti 1.0.

## 6. Interfacce
Produci: `pneuma.contracts` (tutto), `pneuma.frames`, `pneuma.errors`, `FakeBackend`, runner di test. Consumi: nulla. Regola di igiene: `import pneuma.contracts, pneuma.frames, pneuma.doc` deve funzionare con **solo numpy** (nessun import di `warp`, `scipy`, `bpy`, `torch`) — così gira nel Python di Blender (policy "nucleo numpy-only", vedi PLAN §4.1 punto 8).

## 7. Test di accettazione
| ID | Verifica |
|---|---|
| A00-T1 | `tools/pneuma/bootstrap_env.sh` su container pulito termina senza errori; `tools/pneuma/run_all_tests.sh` verde |
| A00-T3 | `Design.from_json(d.to_json()) == d` e `content_hash` stabile (ordine chiavi irrilevante) per l'esempio di CONTRACTS.md |
| A00-T4 | `from_solver(to_solver(v)) == v` (property test su 1000 vettori), `det(R) = +1`, gravità `(0,0,−9.81)` → `(0,−9.81,0)` |
| A00-T5 | `FakeBackend` supera tutta la suite di conformità e due run con lo stesso seed coincidono bit-a-bit |
| A00-T6 | import hygiene: dopo `import pneuma.contracts, pneuma.frames` `sys.modules` non contiene `warp`, `scipy`, `bpy`, `torch` |
| A00-T7 | il workflow YAML è sintatticamente valido (esecuzione reale su GitHub: **non verificata** finché non avviene) |

## 8. Rischi e punti aperti
- Contratti troppo ricchi → rallentano tutti: preferire pochi campi ben definiti, estendibili con campi opzionali.
- La CI non si può eseguire dal container: il primo push può rivelare differenze (versioni di Python/pip). Registrare nel Log cosa resta non verificato.
- `msgpack` dentro Blender non è garantito (Q6): non farlo dipendere dal nucleo; il codec del protocollo vive in `pneuma/service/` (A05) con fallback.

## 9. Prompt di avvio (copia-incolla)
```
Sei il sub-agent **A00 Foundation** del progetto Pneuma (strutture gonfiabili, app standalone; repo Blender-real-time-interactive, branch di integrazione claude/inflatable-structures-modeling-xbbu0f).
Leggi, in ordine: docs/pneuma/PLAN.md §0–§5, docs/pneuma/CONTRACTS.md (incluse le domande aperte in fondo), docs/pneuma/agents/A00-foundation.md e docs/pneuma/RESEARCH.md §8–§10.
Regole: (1) tocca solo i file di tua proprietà (PLAN §6.3); (2) contract-first; (3) test insieme al codice; (4) commit piccoli "A00: <messaggio>" sul branch pneuma/A00-foundation; (5) nessuna costante fisica o di materiale senza fonte: TODO(source); (6) non fingere risultati: se un test non passa, riportalo; (7) a fine lavoro esegui tools/pneuma/run_all_tests.sh, compila il Log in fondo al brief e riassumi deviazioni e numeri misurati.
Primi passi: A00.1 (chiudi Q1–Q10), poi A00.2–A00.3. Non implementare fisica. Fermati al gate G0 e chiedi la revisione umana.
```

## 10. Log (da compilare)
| Data | Sessione | Cosa è stato fatto | Numeri misurati | Deviazioni / richieste aperte |
|---|---|---|---|---|
| 2026-12-12 | 1 (sessione unica, senza sub-agent; branch `claude/inflatable-structures-modeling-xbbu0f`) | A00.1–A00.9 come proposta: Q1–Q11 decise (ADR 0001), **`pneuma/contracts_v1.py`** (candidata rc1, non adottata dal nucleo), estensioni compatibili di `errors.py`/`frames.py`, `FakeBackend`, suite di conformità (9 controlli), schema JSON, script, workflow, template. Merge con la fase 1 del nucleo (19 commit arrivati durante il lavoro). **A00.10 pronto: attende il gate G0** (`G0-review.md`) | prima del merge 70 test su Python 3.11/3.12/3.13; dopo il merge 149 passati, 1 saltato (GPU) in 36 s; solver reale `VbdBackend` passa 9/9 controlli di conformità (CPU) dopo aver chiuso `snapshot()` e la validazione dei buffer; 7/7 backend difettosi bocciati; Live Nodes 51/51 (poi rimosso dal remoto) | CI **mai eseguita su GitHub**; `--solver/--blender/--system-libs` non provati; `contracts_v1` ≠ `contracts.py` del nucleo (da riconciliare); `snapshot()` (Q11) e `mdot` precisati |
