# A07 — Aero (vento, Newtoniano, Vortex Step Method, pannelli/BEM)

| Campo | Valore |
|---|---|
| Stato | non iniziato |
| Ondata / taglia | 2–3 / L (3–5 sessioni; P0 subito, VSM/BEM dopo M2: D2) |
| Dipende da | A00 (contratti); integrazione con A05 (API di forze); A02 per mesh reali (all'inizio mesh di prova) |
| Sblocca | G4, scena U2 (ala/aquilone), A12 (controlli vento) |
| GPU | opzionale |
| Branch | `pneuma/A07-aero` |

## 1. Missione
Forze aerodinamiche **solo di superficie** (nessuna griglia d'aria), a livelli di fedeltà crescenti, dietro un'unica interfaccia `AeroModel`:
- **P0** Newtoniano/"lastra" per triangolo + campo di vento (raffiche, turbolenza, profilo con la quota);
- **P1** **Vortex Step Method** (VSM) per superfici portanti sottili (aquiloni LEI, ali) con polari 2D;
- **P2** pannelli/BEM a potenziale per corpi chiusi (distribuzione di `C_p`);
- P3 (Monte Carlo grid-free) è ricerca **R1**, fuori da questo incarico.

## 2. Perché conta
È la seconda metà di "fluidodinamica di frontiera": cattura portanza e resistenza su ali gonfiabili a costo di millisecondi. Letteratura di riferimento: Cayon et al. 2023 (modello a particelle + VSM non lineare per un aquilone LEI, validato) — `RESEARCH.md §6`.

## 3. Proprietà dei file
Possiedi `pneuma/aero/**` e `tests/pneuma/aero/**`. **Non toccare** il solver (A05): fornisci forze e, opzionalmente, un termine di smorzamento linearizzato; A05 li consuma.

## 4. Deliverable
`pneuma/aero/{wind.py, newtonian.py, vsm.py, polars.py, bem.py, coupling.py, model.py, kernels_wp.py}` · `docs/pneuma/aero-notes.md` (assunzioni, limiti, fonti).

## 5. Task
- [ ] **A07.1** `wind.py`: vento uniforme + profilo a potenza `u(h) = u_ref (h/h_ref)^α` + raffica discreta (1−cos) + turbolenza a processo di Ornstein–Uhlenbeck per asse; deterministico dato `seed`; controlli `wind.speed/dir/gust/turb` (C6; `dir` in gradi attorno a Z del Design, convertito da A02/A05).
- [ ] **A07.2** `newtonian.py` (P0): per triangolo con velocità relativa `v_rel = v_vento − v_faccia`: `F = ½ ρ C_D,⊥ A (v_rel·n)|v_rel·n| n` (normale) + attrito tangenziale opzionale; solo facce esposte (segno della normale); coefficiente `C_D,⊥` regolabile (default da manuale, **da verificare**: lastra piana ≈ 1,2–2,0 per G07). Kernel Warp; costo O(F).
- [ ] **A07.3** `vsm.py` (P1): ferri di cavallo vorticosi legati a 1/4 corda con punti di controllo a 3/4, iterazione non lineare con polari 2D `C_l(α), C_d(α), C_m(α)` (`polars.py`: tabella o correlazione; **fonte obbligatoria**), a partire dalle sezioni spanwise estratte dalla mesh ("wing spec": bordo d'attacco/uscita per sezione). Distribuzione dei carichi di sezione sui vertici della mesh con forma di pressione assunta e dichiarata. Riferimenti: Damiani et al. 2019, Cayon et al. 2023; implementazione open-source `awegroup/Vortex-Step-Method` (**verifica la licenza prima di vendorizzare**: RESEARCH §6, §11 punto 4; se non è chiara, reimplementa e usala solo come confronto).
- [ ] **A07.4** `bem.py` (P2): pannelli a sorgente costante (Hess–Smith) per corpi chiusi; sistema denso fino a ~3k pannelli, poi GMRES con prodotto matrice-vettore Warp; `C_p` sul corpo; **avvertenza**: il flusso potenziale non dà resistenza (d'Alembert) ⇒ per corpi tozzi aggiungi un modello di scia/pressione di base dichiarato; aggiornamento ogni *k* frame (O(S²)).
- [ ] **A07.5** `coupling.py`: relaxation `f = (1−ω) f_prev + ω f_new`, aggiornamento ogni *k* sotto-passi, smorzamento aero linearizzato per vertice `c_i = ρ A_i C |v_n|` restituito come `c_diag` (rischio 11, PLAN §9).
- [ ] **A07.6** `model.py`: interfaccia `AeroModel.forces(x, v, t, wind) → AeroResult{f (N,3), c_diag (N,), totals{fx,fy,fz,drag,lift}}` e telemetria `aero.*` (C6); selezione per tier (C8: `off/newtonian/vsm/bem`).
- [ ] **A07.7** Scene d'oro G07–G10 (con A13): vedi test.

## 6. Interfacce
Consumi: posizioni/velocità/facce (SimModel di A02), `WindSpec` (Design), tier. Produci: `AeroModel` per A05 (forze esplicite per sotto-passo), telemetria per A12/A11 (frecce di forza), `WingSpec` helper per A01/A10 (definizione delle sezioni). Concorda con A05 dove viene sommata `f` (in `x̃`) e come si usa `c_diag`.

## 7. Test di accettazione
| ID | Verifica |
|---|---|
| A07-T1 | vento: media/varianza della turbolenza OU entro tolleranza statistica; determinismo con `seed` |
| A07-T2 | **G07** lastra piana ⟂ al vento: `C_D` nella banda dichiarata (valori da manuale **da verificare**: ≈ 2,0 lastra infinita … ≈ 1,2 lastra quadrata/disco) |
| A07-T3 | **G08** sfera in flusso potenziale: `C_p(θ) = 1 − (9/4) sin²θ` entro 2 % (Interactive) / 1 % (Reference) |
| A07-T4 | **G09** ala sottile (VSM): pendenza di portanza `≈ 2π·AR/(AR+2)` entro 5 % per AR 4–10 (formula di Prandtl per ala ellittica; verificare l'ambito di validità) |
| A07-T5 | **G10** aquilone LEI vs Cayon et al. (Energies 2023): dati da digitalizzare dal paper (accesso aperto); se non raggiungibile → test saltato con motivo esplicito, **non** inventare i numeri |
| A07-T6 | costo: P0 ≤ 0,5 ms a 20k facce su CPU 4 core (soglia di avviso); VSM ≤ 2 ms per 5k pannelli equivalenti (**gate G4**) |
| A07-T7 | stabilità: scena con vento a raffica e telo leggero non diverge con relaxation attiva (test con `FakeBackend` e, più avanti, con A05) |

## 8. Rischi e punti aperti
- Mappare VSM (sezioni) su mesh arbitrarie è la parte difficile: limitare a "wing spec" esplicite in v1.
- Accoppiamento esplicito instabile con teli leggeri: relaxation + `c_diag`.
- I valori di `C_D`/`C_p` di manuale non sono stati verificati in pianificazione ([K]).
- BEM denso O(S²): confinato al tier Reference e a pochi corpi.

## 9. Prompt di avvio (copia-incolla)
```
Sei il sub-agent **A07 Aero** del progetto Pneuma (strutture gonfiabili, app standalone; repo Blender-real-time-interactive, branch di integrazione claude/inflatable-structures-modeling-xbbu0f).
Leggi, in ordine: docs/pneuma/PLAN.md §0–§5 (soprattutto §3.3, §4.7), docs/pneuma/CONTRACTS.md (C1, C6, C8, C9), docs/pneuma/agents/A07-aero.md e docs/pneuma/RESEARCH.md §5–§6.
Regole: (1) tocca solo i file di tua proprietà (PLAN §6.3); (2) contract-first: se un contratto non basta scrivi docs/pneuma/requests/A07-to-A00-<slug>.md e prosegui con un adattatore locale; (3) test insieme al codice; (4) commit piccoli "A07: <messaggio>" sul branch pneuma/A07-aero; (5) nessuna costante fisica o di materiale senza fonte: TODO(source); (6) non fingere risultati; (7) a fine lavoro esegui tools/pneuma/run_all_tests.sh, compila il Log e riassumi deviazioni e numeri misurati.
Primi passi: wind.py e newtonian.py con G07 (A07.1–A07.2), poi bem.py con G08, poi vsm.py con G09; G10 solo se i dati del paper sono accessibili.
```

## 10. Log (da compilare)
| Data | Sessione | Cosa è stato fatto | Numeri misurati | Deviazioni / richieste aperte |
|---|---|---|---|---|
| | | | | |
