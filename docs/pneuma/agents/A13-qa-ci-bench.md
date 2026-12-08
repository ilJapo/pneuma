# A13 — QA · CI · Benchmark (scene d'oro, strumenti di test, runbook)

| Campo | Valore |
|---|---|
| Stato | non iniziato |
| Ondata / taglia | 1 → continuo / M (2–3 sessioni iniziali, poi manutenzione ad ogni gate) |
| Dipende da | A00 (runner, CI, `FakeBackend`); A01 (builder) per le scene reali |
| Sblocca | tutti i gate (G1–G7) e le revisioni incrociate |
| GPU | no (prepara i test `@gpu` per la macchina dell'utente) |
| Branch | `pneuma/A13-qa` |

## 1. Missione
Rendere **misurabile** la correttezza e le prestazioni: helper di test (differenze finite, PSD, invarianza), **registro delle scene d'oro G01–G12** con soluzioni analitiche derivate e documentate, harness di benchmark con impronta della macchina, CI evoluta, report confrontabile fra backend, runbook per eseguire i test GPU, revisioni incrociate dei test degli altri agenti, fuzz.

## 2. Perché conta
Un piano multi-agente senza un arbitro condiviso produce moduli che "passano" i propri test e non si integrano. A13 scrive l'arbitro **prima** che la fisica esista (le scene falliscono/`xfail` con motivo finché non c'è il solver) e ne protegge l'onestà (nessuna tolleranza allargata per far passare un test).

## 3. Proprietà dei file
Possiedi `pneuma/testing/**` (escluso lo scheletro `conformance.py` di A00, che estendi), `tests/pneuma/golden/**`, `tools/pneuma/bench/**`, `docs/pneuma/GOLDEN.md`, `docs/pneuma/GPU_RUNBOOK.md`, `docs/pneuma/reports/**`, `docs/pneuma/reviews/**`. Ogni altro agente scrive i **propri** test in `tests/pneuma/<modulo>/`.

## 4. Deliverable
`pneuma/testing/{assertions.py, golden.py, fixtures.py, report.py, fuzz.py}` · `tools/pneuma/bench/{harness.py, suites/*.py, baselines/*.json}` · `docs/pneuma/GOLDEN.md` (derivazioni) · `docs/pneuma/GPU_RUNBOOK.md` · rapporti in `docs/pneuma/reports/`.

## 5. Task
- [ ] **A13.1** `assertions.py`: `check_gradient_fd(term, x, eps, rtol)` (differenze centrali), `check_hessian_psd`, `check_rigid_invariance`, `check_scatter_gather(term)`, `assert_close_rel`, `assert_deterministic(fn, seed)`; usati da A03/A04/A07.
- [ ] **A13.2** `golden.py` (C7): registro `G01…G12` con `build(tier)`, `run(backend, design, tier)`, `expected` e tolleranze per tier. Ogni formula analitica ha anche un **test della sola formula** (indipendente dal solver). Scene (dettaglio in `GOLDEN.md`):

| ID | Cosa deve derivare/verificare A13 | Richiede |
|---|---|---|
| G01 | legge costitutiva ⇒ `R(p)`; con la proposta di A03: `R = R0/(1 − pR0/2k)` (da verificare). Con camera a `n` fisso: risolvere numericamente `nRT/V(R) − p_atm = 2k(R/R0 − 1)/R` (equazione scalare gas+membrana, **derivata qui, da verificare**) | A02 A03 A04 A05 |
| G02 | `T_θ = p r`, `T_x = p r/2` (statica) | idem |
| G03 | isotermo `pV = nRT`, politropico `pV^γ = cost` | A04 (+A05 dinamica) |
| G04 | svuotamento strozzato e equalizzazione: soluzioni di A04.9 (da rifare) | A04 |
| G05 | `M_w = π p r³/2`, `M_c = π p r³`; sbalzo: `P_w = π p r³/(2L)` | A05 |
| G06 | freccia(p) monotona decrescente; formula Eulero–Bernoulli + taglio **da derivare dalle fonti** (Comer–Levy 1963, Fichter 1966, Main et al. 1994: non lette in pianificazione) | A05 |
| G07 | `C_D` lastra piana: banda da manuale **da verificare** | A07 |
| G08 | `C_p = 1 − (9/4) sin²θ` (flusso potenziale su sfera) | A07 |
| G09 | `dC_L/dα ≈ 2π·AR/(AR+2)` (Prandtl, ala ellittica) | A07 |
| G10 | Cayon et al., Energies 16(7):3061 (2023): dati da digitalizzare | A07, A05 |
| G11 | messaggio OSC → controllo → telemetria in ≤ 1 frame di propagazione | A09 A12 |
| G12 | cilindro/cono: lunghezze < 0,1 %; DXF con quadrato da 10 cm | A08 |

- [ ] **A13.3** `GOLDEN.md`: per ogni scena derivazione, unità, ambito di validità, **etichetta di affidabilità** ([N] verificato numericamente, [S] da fonte, [K] da verificare) e cosa fare se i dati non sono accessibili (non inventarli).
- [ ] **A13.4** `bench/harness.py`: warm-up, mediana e p95 su N ripetizioni, impronta macchina (CPU, RAM, Python, numpy/Warp/bpy, commit), uscita JSON; suite: gradiente di membrana (come `docs/pneuma/research/warp_cpu_bench.py`), passo VBD, `apply` mesh (G5), compilazione, aero. Le soglie sono **avvisi**, non fallimenti, su CI condivisa.
- [ ] **A13.5** CI: estendere il workflow di A00 con job *unit*, *scenari*, *app-headless*, *ui-screenshot* (Playwright, se la UI è web), *nightly perf* e, solo con A15, *blender-headless*; job GPU **disabilitato** con istruzioni; cache di `pip` e `~/.cache/warp`.
- [ ] **A13.6** `GPU_RUNBOOK.md`: comandi esatti per eseguire `pytest -m gpu`, la inflation-suite di A06 e `bench` sulla macchina dell'utente o su un runner con GPU; come inviare indietro i JSON.
- [ ] **A13.7** Rapporto confrontabile `build/golden_report.json` → `docs/pneuma/reports/golden-<data>.md` (tabella scene × backend × tier con esito e numeri).
- [ ] **A13.8** **Regressione visiva**: screenshot a seed fisso di 2–3 scene con `FakeBackend` (UI di A10; con A15 anche render Workbench); confronto con PNG di riferimento (tolleranza RMS dichiarata); immagini piccole.
- [ ] **A13.9** **Fuzz** del compilatore (con A02): generatore di `Design` casuali (poligoni, spine, cuciture); verifica "SimModel valido oppure `PneumaError` con codice".
- [ ] **A13.10** **Revisioni incrociate** (PLAN §11): per ogni agente che consegna, scrivi `docs/pneuma/reviews/<ID>-reviewed-by-A13.md` con: i test coprono il brief? tolleranze allargate? numeri senza fonte? flakiness? tempo dei test.

## 6. Interfacce
Consumi `SolverBackend`, `Design`, builder (A01), `FakeBackend`. Produci helper e registro usati da tutti. Le scene d'oro con `FakeBackend` devono risultare `xfail("needs physics")` — mai passare "per finta".

## 7. Test di accettazione
| ID | Verifica |
|---|---|
| A13-T1 | gli helper di `assertions.py` rilevano un gradiente volutamente sbagliato (test negativo) e accettano quello giusto |
| A13-T2 | per ogni G01–G12 esiste il test della formula analitica e la scena registrata con builder valido |
| A13-T3 | `tools/pneuma/bench` produce JSON valido con impronta della macchina; due run consecutivi differiscono < 15 % (mediana) sullo stesso container |
| A13-T4 | il report si genera da `golden_report.json` anche con esiti `xfail`/`skip` |
| A13-T5 | `GPU_RUNBOOK.md` eseguibile alla lettera da una persona (verificato su una checklist) |
| A13-T6 | nessuna tolleranza in `golden.py` più larga di PLAN §8.2 senza ADR |

## 8. Rischi e punti aperti
- Molte formule di riferimento non sono state verificate in pianificazione ([K], vedi RESEARCH §11): A13 le deriva e le etichetta; se una fonte non è raggiungibile, la scena resta "banda dichiarata" o `skip` motivato.
- Test flaky su CI condivisa: soglie di prestazione solo come avvisi.
- La regressione visiva è fragile fra versioni/driver: tolleranza larga, immagini piccole.

## 9. Prompt di avvio (copia-incolla)
```
Sei il sub-agent **A13 QA · CI · Bench** del progetto Pneuma (strutture gonfiabili, app standalone; repo Blender-real-time-interactive, branch di integrazione claude/inflatable-structures-modeling-xbbu0f).
Leggi, in ordine: docs/pneuma/PLAN.md §0–§5 e §7–§8, docs/pneuma/CONTRACTS.md (C5, C7, C8, C9), docs/pneuma/agents/A13-qa-ci-bench.md, docs/pneuma/RESEARCH.md §3–§4, §6, §10–§11 e docs/pneuma/research/*.
Regole: (1) tocca solo i file di tua proprietà (PLAN §6.3); (2) contract-first; (3) test insieme al codice; (4) commit piccoli "A13: <messaggio>" sul branch pneuma/A13-qa; (5) nessuna costante senza fonte: TODO(source) o etichetta [K]; (6) non fingere risultati e NON allargare tolleranze per far passare un test; (7) a fine lavoro esegui tools/pneuma/run_all_tests.sh, compila il Log e riassumi deviazioni e numeri misurati.
Primi passi: A13.1 (helper, subito: servono ad A03/A04), poi A13.2–A13.3 (registro e derivazioni delle scene), poi benchmark e CI.
```

## 10. Log (da compilare)
| Data | Sessione | Cosa è stato fatto | Numeri misurati | Deviazioni / richieste aperte |
|---|---|---|---|---|
| | | | | |
