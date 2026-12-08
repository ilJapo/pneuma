# A06 — NEDO Backend (adattatore, benchmark, gate G3)

| Campo | Valore |
|---|---|
| Stato | non iniziato |
| Ondata / taglia | 1 (spike S1) → 3 / L (3–5 sessioni) |
| Dipende da | S1: nessuno. S2–S5: A05 (VBD come baseline), A03 (`nedo_compat` e termini), A04 (gas), A02 (SimModel) |
| Sblocca | gate **G3** (go/no-go su nedo), tier Draft/Interactive con ottimizzatore neurale |
| GPU | **sì** (NVIDIA, CUDA 12, Linux) — non nei container cloud; D1: la tua macchina Linux (Omarchy) + NVIDIA |
| Branch | `pneuma/A06-nedo` |

## 1. Missione
Stabilire **con numeri** se e dove l'ottimizzatore neurale di nedo (Zhou, Zhou, Cao, Macklin, Chen; Apache-2.0) migliora il solver classico sul nostro problema (tessuto ortotropo + gas + coste), e integrarlo come backend `nedo-cuda` nel worker. Se non conviene, dichiararlo: **un "no-go" documentato è un risultato valido**.

## 2. Perché conta
Il prompt di partenza dell'utente era "combinare nedo con algoritmi di frontiera". nedo risolve la parte strutturale (gradiente → aggiornamento), non la fluidodinamica; il suo valore per noi va **misurato** su scene di gonfiaggio, che non fanno parte dei dati di training (capi di abbigliamento). Rischi noti: rigidezze tecniche ≫ `tri_ke = 10 N/m`, modi globali di pressione, solo Linux+NVIDIA, codice di training non pubblicato, licenza dei dataset.

## 3. Proprietà dei file
Possiedi `pneuma/solver/nedo/**`, `third_party/nedo/**` (copia vendorizzata + `NOTICE` + `PATCHES.md`), `docs/pneuma/research/nedo_*.md`, `tools/pneuma/make_nedo_env.sh`, `tests/pneuma/nedo/**`. **Non toccare** `pneuma/solver/**` fuori da `nedo/` (A05).

## 4. Deliverable
- `docs/pneuma/research/nedo_spike.md` (S1: cosa gira, tempi, memoria, scene del README, GPU usata).
- `pneuma/solver/nedo/{adapter.py, energy_wrapper.py, convert.py, worker_env.md}` + `third_party/nedo/`.
- `docs/pneuma/research/nedo_g3_report.md` con tabelle e **verdetto G3**.
- `tools/pneuma/make_nedo_env.sh` (venv/conda con versioni **come in `environment.yml` di nedo**: Python 3.14.8, torch 2.14.1+cu126, numpy 2.5.3, scipy 1.18.1, warp-lang 1.18.0, trimesh 5.1.1 — da riverificare).

## 5. Task
- [ ] **S1 (spike, in parallelo con tutto, su macchina con GPU)** clona `zhojyu/nedo`, crea l'ambiente, esegui gli esempi del README, misura ms/passo e memoria per N vertici, annota modello GPU/driver. Leggi il **paper** (`zhoujingyu.com/nedo.pdf`): se l'host è bloccato (D7) chiedi all'utente di allegarlo; registra loss, dati, confronti con VBD/XPBD, casi di fallimento. Se non c'è GPU in sessione: esegui solo ciò che è CPU (lettura codice, conversioni) e dichiara il resto non eseguito.
- [ ] **S2 (vendor + adattatore)** copia in `third_party/nedo/` rispettando la licenza Apache-2.0 (LICENSE + NOTICE, modifiche elencate in `PATCHES.md`); `convert.py`: `SimModel → (Model, Scene, MeshGraph)` di nedo (formato `garment.npz`); `energy_wrapper.py`: `PneumaEnergy(base)` con lo **stesso schema a wrapper** di `StitchEnergy/TetEnergy` (chiama `base`, poi somma gas + membrana ortotropa + aero), usando i termini scatter di A03/A04/A07; interoperabilità Warp↔torch (`wp.to_torch`).
- [ ] **S3 (inflation-suite e G3)** scene: palloncino sferico, cuscino, arco gonfiabile a 1 costa, pannello drop-stitch, a rapporti di rigidezza ×1, ×10, ×10², ×10³; metriche: energia residua a iterazioni uguali e a tempo uguale vs A05, errore di volume, divergenza/NaN, ms/passo. **Verdetto G3** secondo PLAN §7: energia residua ≤ 50 % del baseline a iterazioni uguali, stabile fino a rapporto ≥ 10³, tempo/passo ≤ baseline.
- [ ] **S4 (mitigazioni se G3 è debole)** scala di rigidezza live (`fabric.<n>.stiff`), inizializzazione multi-risoluzione, ibrido nedo → polish VBD, nedo solo come tier Draft; **R3** (fine-tuning/training) *solo* se i risultati lo giustificano e il codice di training è ricostruibile.
- [ ] **S5 (integrazione)** `nedo-cuda` come backend scelto da `doctor` (A09): in-process se l'ambiente dell'app è quello di nedo, altrimenti worker PSP (A05b), anche remoto via LAN; `capabilities()` onesto (niente self-collision se non provata).
- [ ] **S6 (licenze)** audit dei dataset di training (HOOD, ContourCraft, VTO-Dataset nel README) prima di ridistribuire il checkpoint (456 KB); proposta: scaricabile come opzione.

## 6. Interfacce
Consumi `SimModel`, termini di A03/A04/A07, baseline A05. Produci `NedoBackend` (C4), report G3. Nota: la rete vede solo il gradiente (9 feature per vertice, un passaggio sui vicini): il termine di gas è un **accoppiamento globale** che la rete non ha mai visto — ipotesi di rischio, da misurare.

## 7. Test di accettazione
| ID | Verifica |
|---|---|
| A06-T1 | (CPU) `convert.py`: shape/dtype dei buffer prodotti da `SimModel` coincidono con quelli attesi da nedo (test con dati finti, nessuna GPU) |
| A06-T2 | (`@gpu`) l'adattatore riproduce un esempio del README di nedo entro tolleranza dichiarata |
| A06-T3 | (`@gpu`) suite di conformità C4 per `nedo-cuda` |
| A06-T4 | (`@gpu`) `nedo_g3_report.md` completo con numeri e verdetto G3 firmato con GPU/driver usati |
| A06-T5 | audit licenze scritto; `third_party/nedo/NOTICE` e `PATCHES.md` presenti |

## 8. Rischi e punti aperti
- **Nessuna GPU nei container cloud** ⇒ S1/S3/S5 richiedono la macchina dell'utente (D1) o una sessione collegata al suo computer (Remote Control) o un runner con GPU; il resto è CPU.
- Ambiente pinnato (Python 3.14, torch 2.14): l'app può girare **in quell'ambiente** (in-process) oppure usare un worker; la scelta spetta a `doctor` (A09). Con A15 (Python di Blender) resta sempre fuori processo.
- Il paper non è stato letto in fase di pianificazione: ogni affermazione su nedo in `RESEARCH.md §1` è dal **codice**, non dal paper.
- Gravità cablata su Y: coerente con C1 (solver Y-up).

## 9. Prompt di avvio (copia-incolla)
```
Sei il sub-agent **A06 NEDO Backend** del progetto Pneuma (strutture gonfiabili, app standalone; repo Blender-real-time-interactive, branch di integrazione claude/inflatable-structures-modeling-xbbu0f).
Leggi, in ordine: docs/pneuma/PLAN.md §0–§5 e §7 (gate G3), docs/pneuma/CONTRACTS.md (C3–C5, C9), docs/pneuma/agents/A06-nedo-backend.md e docs/pneuma/RESEARCH.md §1–§2.
Regole: (1) tocca solo i file di tua proprietà (PLAN §6.3); (2) contract-first: se un contratto non basta scrivi docs/pneuma/requests/A06-to-A00-<slug>.md e prosegui con un adattatore locale; (3) test insieme al codice; (4) commit piccoli "A06: <messaggio>" sul branch pneuma/A06-nedo; (5) nessuna costante fisica o di materiale senza fonte: TODO(source); (6) non fingere risultati: senza GPU NON dichiarare numeri di prestazioni di nedo; (7) a fine lavoro esegui tools/pneuma/run_all_tests.sh, compila il Log e riassumi deviazioni e numeri misurati.
Primi passi: verifica se la sessione ha una GPU NVIDIA (nvidia-smi) o un computer collegato; se sì esegui S1, altrimenti prepara S2 lato CPU (convert.py, wrapper, test A06-T1) e scrivi cosa resta da eseguire sulla macchina GPU.
```

## 10. Log (da compilare)
| Data | Sessione | Cosa è stato fatto | Numeri misurati | Deviazioni / richieste aperte |
|---|---|---|---|---|
| | | | | |
