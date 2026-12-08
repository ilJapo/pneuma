# A05 — Solver & Service (VBD Warp, collisioni, worker, PSP, CLI)

| Campo | Valore |
|---|---|
| Stato | non iniziato |
| Ondata / taglia | 2 / **XL** (5–8 sessioni) — **consigliato: due sessioni parallele A05a (solver) e A05b (service)** |
| Dipende da | A02 (SimModel), A03 (energie), A04 (gas) per la fisica; A00 (FakeBackend) per testare il servizio |
| Sblocca | A06, A07 (integrazione), A08, A09 (backend reale), A10/A11/A12 (telemetria vera), G1/G2 |
| GPU | opzionale (CPU è il fallback universale; CUDA per Interactive) |
| Branch | `pneuma/A05a-solver`, `pneuma/A05b-service` (o `pneuma/A05-solver` se una sola sessione) |

## 1. Missione
**A05a – Solver:** il backend classico `vbd-warp-cpu` / `vbd-warp-cuda` che implementa `SolverBackend` (C4): Vertex Block Descent (Gauss–Seidel per colore, passo di Newton 3×3 per vertice), inizializzazione "adaptive", collisioni con collider analitici, accoppiamento col gas e con l'aero, modalità quasi-statica `solve_equilibrium`.
**A05b – Service:** il **worker** di simulazione fuori processo, il **PSP** (controllo + shared memory a seqlock), il client usato da A09 (worker opzionale) e da A15, la CLI (`python -m pneuma …`).

## 2. Perché conta
È il cammino critico del progetto e il **baseline** contro cui nedo dovrà vincere (G3). Un solver robusto e misurato è anche il fallback su Mac/Windows/senza GPU.

## 3. Proprietà dei file
- A05a: `pneuma/solver/**` **tranne** `nedo/` (A06) e `fake.py` (A00); `tests/pneuma/solver/**`.
- A05b: `pneuma/service/**`; `tests/pneuma/service/**`.
**Non toccare** energie/gas (richieste ad A03/A04), contratti (richiesta ad A00).

## 4. Deliverable
A05a: `pneuma/solver/{vbd.py, kernels_wp.py, init.py, contact.py, equilibrium.py, backends.py (registro), config.py}`.
A05b: `pneuma/service/{psp.py, shm.py, codec.py, worker.py, client.py, cli.py, remote.py}`.

## 5. Task A05a — solver
- [ ] **A05a.1** `vbd.py`: per colore → per vertice `g = Σ g_terms + M/dt²(x − x̃)`, `H = Σ H_terms + M/dt² I` (PSD), `Δx = −H⁻¹g` (3×3, con regolarizzazione e limite di passo); un colore alla volta (risultato deterministico a parità di ordine dei colori). Fonti: VBD (arXiv:2403.06321) e `nedo/solver/solver.py`.
- [ ] **A05a.2** Predizione `x̃ = x_n + dt·v_n + dt²·a_ext` e **inizializzazione adaptive** (leggere VBD e il codice di nedo; test di non-regressione dell'energia: l'energia iniziale ≤ quella di `x̃`).
- [ ] **A05a.3** Accoppiamento: gas (pressione ricalcolata da `V(x)` a ogni iterazione, A04), aero (forze esplicite per sotto-passo + termine di smorzamento linearizzato opzionale, A07), `Controls` (pin animati, `fabric.<n>.stiff`).
- [ ] **A05a.4** Collisioni: piani/sfere/box analitici come penalty/proiezione con attrito (v1); mesh collider via SDF su griglia (stretch); auto-collisione con hash spaziale (stretch, serve a U3).
- [ ] **A05a.5** `solve_equilibrium(tol, max_iters)`: rilassamento dinamico con smorzamento cinetico o VBD con `dt` grande; definizione di residuo documentata; usato da A08.
- [ ] **A05a.6** **Modi globali** (pressione/volume, travi rigide): VBD locale converge lentamente. Ipotesi da **testare, non assunta**: dopo ogni iterazione una ricerca 1-D sulla scala uniforme attorno al baricentro di camera che minimizza l'energia totale ("correzione a grana grossa"); inoltre accelerazione di Chebyshev (VBD) e inizializzazione multi-risoluzione. Misura e conserva solo ciò che aiuta.
- [ ] **A05a.7** Prestazioni: nessuna allocazione per passo, grafi CUDA (stretch), tier da C8; benchmark con la tabella di PLAN §8.4 come confronto; **G2**.
- [ ] **A05a.8** Registro dei backend, `capabilities()`, conformità alla suite di A00.

## 6. Task A05b — service
- [ ] **A05b.1** `shm.py`: layout seqlock a doppio buffer di C4 (header 64 B `PNSM`, `seq` pari = stabile); writer/reader; **test di torsione** (writer e reader in processi diversi per ≥ 10⁵ frame, zero letture strappate).
- [ ] **A05b.2** `codec.py` e `psp.py`: messaggi di controllo (`hello, load, controls, run, pause, reset, quit, frame, error`) con prefisso di lunghezza. Codec **msgpack se disponibile, altrimenti JSON** (Q6); versione PSP nell'handshake, rifiuto di versioni incompatibili.
- [ ] **A05b.3** `worker.py`: ciclo di simulazione (target FPS dal tier), "latest wins" sui controlli, heartbeat, shutdown pulito, `worker-lost` rilevabile dal client; logging su file.
- [ ] **A05b.4** `client.py`: API usata da A09 (`start(model|design, cfg)`, `set_controls`, `latest()`, `stop`), thread di I/O, nessuna chiamata bloccante nel thread della UI. (v0.2: l'app usa di default il backend in-process; il servizio non è sul cammino critico di M1–M2.)
- [ ] **A05b.5** `cli.py`: `python -m pneuma run design.json --backend … --steps N`, `bench`, `golden --ids G01,G02`, `doctor` (versione Python, warp, CUDA, nedo).
- [ ] **A05b.6** `remote.py` (stretch): TCP LAN con frame compressi (delta + quantizzazione opzionale) per usare una GPU Linux remota (decisione D1).
- [ ] **A05b.7** Sviluppa e testa **con `FakeBackend`** (A00) finché il solver reale non è pronto.

## 7. Interfacce
Consumi `SimModel`, `EnergyTerm` (A03/A04), `AeroModel` (A07, opzionale), `Controls`. Produci `SolverBackend`, `StepStats`, `ReadBuffers`, il worker PSP e il client. A09 e A15 usano `client.py`.

## 8. Test di accettazione
| ID | Verifica |
|---|---|
| A05-T1 | suite di conformità (C4) per `vbd-warp-cpu` (e `-cuda` se disponibile, `@gpu`) |
| A05-T2 | **G01** sfera (Laplace ±2 % Interactive), **G02** cilindro (`T_θ/T_x = 2 ± 5 %`), **G03** Boyle in dinamica (±2 %) end-to-end con A02/A03/A04 → **gate G1** |
| A05-T3 | energia totale non crescente per iterazione in scena rigida di prova (proprietà VBD); eccezioni documentate |
| A05-T4 | determinismo CPU: due run identici ⇒ posizioni identiche bit-a-bit |
| A05-T5 | seqlock: 10⁵ frame, 0 letture strappate; uccidere il worker ⇒ client segnala `worker-lost` entro 1 s e la UI/`Session` non si blocca (test con processo fittizio) |
| A05-T6 | CLI: `run`, `bench`, `golden`, `doctor` terminano con codici d'uscita corretti |
| A05-T7 | **G2**: misurato (non assunto) ms/passo a 1k/3k/10k/20k vertici su CPU 4 core e, se disponibile, GPU; riportare i numeri nel Log |

## 9. Rischi e punti aperti
- Convergenza con teli rigidi (rischio 2) e con la pressione come modo globale (rischio 1): è il motivo della correzione a grana grossa e della "scala di rigidezza live".
- Hessiane non-PSD (VBD): proiezione e regolarizzazione ben testate.
- `multiprocessing.shared_memory` ha semantiche diverse su Windows (unlink): prevedere nome univoco e pulizia; verificare su Windows **non è possibile dal container** → dichiararlo.
- Warp su CPU: primo avvio con JIT ≈ 2 s [M]; cache in `~/.cache/warp`.
- Il worker è **opzionale** nell'app standalone: serve per isolare crash CUDA, per l'ambiente pinnato di nedo, per GPU remota e per A15; ha il proprio interprete.

## 10. Prompt di avvio (copia-incolla)
```
Sei il sub-agent **A05 Solver & Service** (sotto-incarico: <A05a solver | A05b service>) del progetto Pneuma (strutture gonfiabili, app standalone; repo Blender-real-time-interactive, branch di integrazione claude/inflatable-structures-modeling-xbbu0f).
Leggi, in ordine: docs/pneuma/PLAN.md §0–§5 e §8, docs/pneuma/CONTRACTS.md (C1, C3–C6, C9), docs/pneuma/agents/A05-solver-service.md, docs/pneuma/RESEARCH.md §1–§3 e il codice di riferimento di nedo (nedo/solver/solver.py, nedo/energy/*) se disponibile in /home/user/zhojyu/nedo o clonabile.
Regole: (1) tocca solo i file di tua proprietà (PLAN §6.3); (2) contract-first: se un contratto non basta scrivi docs/pneuma/requests/A05-to-A00-<slug>.md e prosegui con un adattatore locale; (3) test insieme al codice; (4) commit piccoli "A05a: …"/"A05b: …" sul tuo branch; (5) nessuna costante fisica o di materiale senza fonte: TODO(source); (6) non fingere risultati: se un test non passa o una misura è sotto soglia, riportalo; (7) a fine lavoro esegui tools/pneuma/run_all_tests.sh, compila il Log e riassumi deviazioni e numeri misurati.
Primi passi: A05a.1 su una mesh patch con la sola membrana (energie di A03 anche non finali) per misurare convergenza; A05b.1–A05b.3 contro FakeBackend.
```

## 11. Log (da compilare)
| Data | Sessione | Cosa è stato fatto | Numeri misurati | Deviazioni / richieste aperte |
|---|---|---|---|---|
| | | | | |
