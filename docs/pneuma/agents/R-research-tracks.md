# R — Filoni di ricerca opzionali (fuori dal cammino critico)

> Ogni filone ha una **domanda**, un'**ipotesi**, un **criterio di stop** e un **time-box**. Nessun filone blocca M0–M5. Si avviano solo dopo il gate indicato e se tu li approvi. Formato dei risultati: nota in `docs/pneuma/research/R<n>-<slug>.md` con numeri misurati e verdetto "adottare / non adottare / ancora aperto". Ogni agente R lavora su `pneuma/research/R<n>/**` (nuova cartella, non toccata da nessun altro) e **non** modifica il nucleo: se un'idea vince, propone un cambio al proprietario del modulo.

| ID | Filone | Si innesta su | Parte dopo | Taglia | GPU |
|---|---|---|---|---|---|
| R1 | Aerodinamica Monte Carlo *grid-free* | A07 | G4 | M | opz. |
| R2 | Solver avanzati: AVBD, Chebyshev, multirisoluzione, polish Newton-PCG | A05a | G1/G2 | M | opz. |
| R3 | nedo: fine-tuning / training su scene di gonfiaggio | A06 | G3 (solo se debole ma promettente) | L | **sì** |
| R4 | Gas avanzato e liquidi: tubi 1D R-L, camere con acqua | A04 | G1 | M | no |
| R5 | Calibrazione su materiali reali | A01, A03 | M3 | M | no (serve hardware fisico: **tuo**) |
| R6 | Aggiornamento mesh/solver con `gpu.compute` di Blender | A15 (solo se esiste) | G5 | M | no (serve finestra/GPU) |
| R7 | Visualizzazione del flusso (traccianti, LBM grossolana) | A11 | M3 | S | no |

---

## R1 — Aerodinamica Monte Carlo *grid-free*
- **Domanda.** Possiamo ottenere carichi di pressione su superfici arbitrarie e deformabili **senza griglia e senza risolvere un sistema globale** usando metodi Monte Carlo per PDE (Walk on Stars; Monte Carlo fluids a velocità; Monte Carlo per Stokes), con query di raggi su BVH in Warp?
- **Ipotesi (da verificare).** Per il potenziale di velocità con condizioni miste (Dirichlet all'infinito, Neumann sul corpo) un estimatore Walk-on-Stars restituisce `C_p` rumoroso ma non distorto e adatto a frame con rumore "accettabile per un look" (efficienza, non precisione).
- **Metodo.** Leggi `RESEARCH.md §5` e le fonti (Sawhney et al. 2023, Rioux-Lavoie et al. 2022, Monte Carlo fluids a velocità 2024). Implementa in Warp un estimatore per il caso G08 (sfera): confronto con `C_p = 1 − (9/4) sin²θ`; poi su un telo deformato; misura varianza vs campioni/ms; filtraggio temporale.
- **Stop.** Se per errore < 5 % servono > 20 ms/frame a 5k facce, o se la varianza richiede filtraggio che introduce ritardo percepibile → "non adottare" (resta VSM/BEM).
- **Deliverable.** `R1-aero-monte-carlo.md`, prototipo `pneuma/research/R1/`, tabella tempo/varianza. Time-box: 3 sessioni.

## R2 — Solver avanzati (VBD/AVBD/Chebyshev/Newton-PCG)
- **Domanda.** Quali tecniche riducono le iterazioni su teli rigidi e modi globali (pressione, travi)? **AVBD** (Giles, Diaz, Yuksel, TOG 2025: vincoli duri e alti rapporti di rigidezza), accelerazione di Chebyshev, inizializzazione multirisoluzione, correzione a grana grossa sulla scala di camera (A05a.6), **polish Newton-PCG** con Hessiana completa (inclusi i termini incrociati di volume) per il tier Reference.
- **Metodo.** Banco di prova = inflation-suite di A06 su `vbd-warp`; misura iterazioni al residuo target per rapporti di rigidezza ×1…×10³.
- **Stop.** Una tecnica entra solo se riduce le iterazioni ≥ 2× a parità di costo per iterazione **senza** peggiorare la robustezza. Time-box: 3 sessioni.
- **Deliverable.** `R2-solvers.md` + patch proposte ad A05a. Nota: dettagli di Chebyshev/adaptive di VBD **non verificati** in pianificazione (`RESEARCH.md §2`).

## R3 — nedo: fine-tuning e training
- **Domanda.** Un modello addestrato (o rifinito) su scene di gonfiaggio batte il VBD? Il codice di training di nedo **non è pubblicato**: servirebbe ricostruirlo dal paper (loss auto-supervisionata sul potenziale incrementale, 500k passi, 98 min su RTX 4090 secondo il README).
- **Precondizioni.** Paper letto (D7), G3 con esito "debole ma promettente", licenza dei dataset chiarita, GPU disponibile.
- **Stop.** Se dopo un budget fisso (es. 8 ore GPU) l'energia residua non scende ≥ 30 % sotto il baseline su 3 scene non viste → chiudere.
- **Deliverable.** `R3-nedo-training.md`, script di training riproducibile, checkpoint candidato **non** distribuito finché non c'è audit di licenza.

## R4 — Gas avanzato e liquidi
- **Domanda.** Servono tubi 1D (modello R-L con inerzia del fluido) per gonfiaggi rapidi/lunghe condotte? Camere riempite con acqua (zattere, barriere) si possono trattare con modelli **di sola superficie** come *Surface-Only Liquids* (Da et al. 2016) o con una massa concentrata + sloshing semplificato?
- **Metodo.** Parti dalla rete di A04; aggiungi elemento "tubo" (due nodi di pressione + portata con inerzia); per i liquidi prototipo minimo (ipotesi: massa concentrata con baricentro mobile).
- **Stop.** Se l'effetto non cambia la risposta di un caso U3/U5 oltre l'incertezza dei parametri → non adottare.
- **Deliverable.** `R4-gas-liquids.md`.

## R5 — Calibrazione su materiali reali (richiede il tuo hardware)
- **Domanda.** I parametri dei preset (rigidezze, flessione, buckling) riproducono tessuti reali alla pressione/rigidezza misurate?
- **Metodo.** Protocollo di prova a basso costo: striscia uniassiale con pesi (rigidezza di ordito/trama), **bulge test** (membrana circolare gonfiata, misura freccia–pressione), sbalzo di un tubo gonfiabile (G05/G06). Script di importazione dei dati e di fitting (`scipy.optimize`) → preset con `confidence = measured`.
- **Stop.** Nessuno dei test è eseguibile in cloud: il filone si apre solo se tu fornisci misure.
- **Deliverable.** `R5-calibration.md`, `tools/pneuma/calibrate.py`.

## R6 — Aggiornamento GPU in Blender (`gpu.compute`)
- **Domanda.** Possiamo scrivere le posizioni nel buffer di vertici GPU senza passare dalla CPU (e magari eseguire kernel di solver portabili Metal/Vulkan/OpenGL)?
- **Fatti.** `gpu.compute.dispatch` esiste (esempio ufficiale con image store); **buffer di storage da Python: non documentati** nei risultati consultati (`RESEARCH.md §8`).
- **Metodo.** Verifica sulla versione di Blender in uso; prototipo di aggiornamento di un attributo; se non c'è API, chiudere con nota.
- **Stop.** Nessuna API Python utilizzabile ⇒ "non adottare". **Deliverable.** `R6-gpu-compute.md`.

## R7 — Visualizzazione del flusso
- **Domanda.** Tracciati su campo potenziale/analitico (e, opzionale, LBM/Stable Fluids su griglia grossa) migliorano la comprensione della struttura nel vento senza costo significativo?
- **Metodo.** Linee di corrente integrate sul campo di A07 (P0/P2) + disegno con `gpu`; budget < 1 ms/frame. **Non influenza la struttura.**
- **Stop.** Costo > budget o risultato fuorviante (il potenziale non mostra scie) ⇒ etichettare come "indicativo" o rimuovere.
- **Deliverable.** `R7-flow-viz.md`, overlay in `pneuma/research/R7/`.

---

## Prompt di avvio generico per un filone R
```
Sei il sub-agent **R<n> <titolo>** del progetto Pneuma (repo Blender-real-time-interactive, branch di integrazione claude/inflatable-structures-modeling-xbbu0f).
Leggi: docs/pneuma/PLAN.md §0–§5, docs/pneuma/CONTRACTS.md, docs/pneuma/RESEARCH.md e la sezione R<n> di docs/pneuma/agents/R-research-tracks.md.
Regole: lavora solo in pneuma/research/R<n>/ e docs/pneuma/research/R<n>-*.md; non modificare il nucleo; rispetta il time-box e il criterio di stop; riporta numeri misurati e il verdetto (adottare / non adottare / aperto); non fingere risultati; senza GPU non dichiarare prestazioni GPU. Commit "R<n>: <messaggio>" sul branch pneuma/R<n>-<slug>.
```
