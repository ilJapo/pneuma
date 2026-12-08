# A04 — Gas & Chambers (volume, pressione, rete pneumatica)

| Campo | Valore |
|---|---|
| Stato | non iniziato |
| Ondata / taglia | 1 / M (2–3 sessioni) |
| Dipende da | A00 (contratti 1.0); fixture di A02 (all'inizio: icosfera e cilindro costruiti a mano — vedi `docs/pneuma/research/verify_formulas.py`) |
| Sblocca | A05, A10 (rete pneumatica nella UI), A12, A13 (G03, G04) |
| GPU | opzionale |
| Branch | `pneuma/A04-gas` |

## 1. Missione
La parte "fluida" del sistema, **senza griglia d'aria**: (1) volume e gradiente di ogni camera dalla mesh, (2) energia del gas (isotermo/politropico) come `EnergyTerm`, (3) **rete 0D** di camere, pompe, valvole (aperta/di non ritorno/di sicurezza), perdite e orifizi compressibili con regolatore PID per `chamber.<n>.target`.

## 2. Perché conta
È ciò che distingue Pneuma da "tessuto con un parametro di pressione" (CLO) e dal vincolo di volume PBD. Le formule chiave sono già verificate numericamente (`RESEARCH.md §3`); qui diventano codice robusto e testato.

## 3. Proprietà dei file
Possiedi `pneuma/gas/**` e `tests/pneuma/gas/**`. **Non toccare** `energy/**` (A03) né il solver. I kernel Warp stanno in file `.py`.

## 4. Deliverable
`pneuma/gas/{volume.py, energy.py, network.py, orifice.py, thermo.py, pid.py, kernels_wp.py}` · `docs/pneuma/gas-derivations.md`.

## 5. Task
- [ ] **A04.1** `volume.py`: `V_c = Σ_f sign·⅙ (a−o)·((b−o)×(c−o))` con origine `o` = baricentro di camera (stabilità in f32); `∂V/∂x_i` per vertice (forma gather con CSR faccia→vertice e forma scatter); versione NumPy f64 e Warp f32. Verificata: gradiente corretto, `∂²V/∂x_i² = 0` (V affine in ogni vertice) [N].
- [ ] **A04.2** `energy.py`: `E_iso = −nRT ln V + p_atm V` (forza `(p−p_atm)·∂V/∂x_i`; blocco 3×3 diagonale `(nRT/V²) g gᵀ`, rango 1, PSD) e `E_poly = C V^{1−γ}/(γ−1) + p_atm V` con blocco `(γ p/V) g gᵀ`; passaggio regolare γ→1. I **termini incrociati** `∂²V/∂x_i∂x_j ≠ 0` (matrici antisimmetriche, indefinite) **non** entrano nel blocco VBD: documentarlo; servono solo al polish Newton (R2).
- [ ] **A04.3** `orifice.py`: portata massica di aria (γ=1,4, R=287,05) con `A_eff = Cd·A`. Subsonico `ṁ = A_eff p₀ √(2γ/((γ−1)R T₀) · [r^{2/γ} − r^{(γ+1)/γ}])` con `r = p_b/p₀ ≥ 0,5283`; strozzato `ṁ = 0,0404·A_eff·p₀/√T₀` [N, costanti verificate]. Raccordo regolare vicino a `ΔP→0` (linearizzazione per `ΔP/p < 1e-3`) e **conversione in moli** (massa molare 0,0289647 kg/mol).
- [ ] **A04.4** `network.py`: stato per camera `(n_c, T_c)`; elementi: `Pump` (curva `Q(p) = Q0·(1 − p_gauge/p_max)₊`), `Valve` (`open`, `check` = solo a→b, `relief` = apre sopra `p_crack`), `Leak`, collegamenti camera–camera e camera–atmosfera. Integrazione **semi-implicita** per camera (stabile per camere piccole e orifizi grandi, mai pressioni negative, conservazione di massa a 1e-12 per reti chiuse). API: `step(dt, V_c, Vdot_c, controls) → n_c', telemetry`.
- [ ] **A04.5** `pid.py`: regolatore della pompa per `chamber.<n>.target` (anti-windup, limite di portata); `chamber.<n>.pump` come portata relativa manuale.
- [ ] **A04.6** `thermo.py`: modelli `isothermal` (T = T_amb) e `polytropic(γ)` con stato di riferimento `(p0,V0)`; telemetria `T`; (opzionale R4: rilassamento termico con costante di tempo τ).
- [ ] **A04.7** Inizializzazione: `n_mol = p_abs·V0/(R·T)` da `p_gauge_init` (C2); API `GasState.from_chamber(...)`.
- [ ] **A04.8** Telemetria/controlli con i nomi di C6 (`chamber.<name>.{p,V,n,T,mdot}`), in `pneuma/gas/channels.py`.
- [ ] **A04.9** Derivazioni in `gas-derivations.md` includendo le due soluzioni analitiche per G04 (derivazioni **mie, da rifare e verificare**): *svuotamento strozzato* di un serbatoio isotermo: `p(t) = p0·exp(−t/τ)` con `τ = M·V/(0,0404·A_eff·R·√T)` finché `p > 1,893·p_atm`; *equalizzazione subsonica a piccolo ΔP* fra due serbatoi: con `ṁ = c√Δp`, `√Δp(t) = √Δp₀ − ½κt`, `κ = c·(RT/M)(1/V₁+1/V₂)` e `c = A_eff√(2ρ̄)`.
- [ ] **A04.10** **Reti complesse (D2/U7)**: ≥ 6 camere con topologie ad albero e ad anello, valvole di non ritorno e di sicurezza; test di conservazione di massa e di stabilità (nessuna oscillazione numerica) su sequenze di gonfiaggio.

## 6. Interfacce
Consumi: `SimModel` (`ch_face/ch_id/ch_sign`, `chambers`, `ports`), `Controls` (C4/C6). Produci: `EnergyTerm` per il gas (C5), `GasNetwork`, telemetria di camera. A05 chiama il termine dentro l'iterazione (la pressione si ricalcola da `V(x)` a ogni iterazione) e `GasNetwork.step` fra i sotto-passi (volumi del sotto-passo precedente: accoppiamento esplicito). A12 espone i controlli in Live Nodes.

## 7. Test di accettazione
| ID | Verifica |
|---|---|
| A04-T1 | volume dell'icosfera vs analitico (rapporto poliedro-inscritto), gradiente vs FD, `∂²V/∂x_i² ≈ 0`; Warp f32 ≡ NumPy f64 entro 1e-5 relativo |
| A04-T2 | C5 completo per `E_iso` e `E_poly`: FD, blocco PSD, invarianza rigida, scatter ≡ gather |
| A04-T3 | **G03** a livello di energia: camera sigillata, volume variato a mano ⇒ `pV = nRT` (±0,5 %), `pV^γ = cost` (±0,5 %) |
| A04-T4 | **G04**: svuotamento strozzato e equalizzazione fra 2 camere vs soluzioni analitiche (±2 % Reference, ±5 % Interactive) |
| A04-T5 | conservazione di massa in rete chiusa (1e-12), pressioni sempre > 0 per `dt` fino a 10× il passo stabile esplicito |
| A04-T6 | valvola di non ritorno non inverte il flusso; valvola di sicurezza limita la pressione a `p_crack` ± 2 % |
| A04-T7 | PID: raggiunge il bersaglio senza overshoot > 5 % su camera rigida; rispetta `p_max` della pompa |

## 8. Rischi e punti aperti
- Camere molto piccole + orifizi grandi ⇒ ODE rigida: integratore semi-implicito + passo adattivo interno.
- Accoppiamento esplicito struttura↔rete può oscillare (volume che cambia nel passo): limitare `Vdot`, filtro, test di stabilità.
- Il politropico con γ fisso è un modello a parametri concentrati; calore e scambio con l'esterno sono fuori scope v1.
- Segni: *gauge* vs *assoluta* sempre distinti nei nomi (C1).

## 9. Prompt di avvio (copia-incolla)
```
Sei il sub-agent **A04 Gas & Chambers** del progetto Pneuma (strutture gonfiabili, app standalone; repo Blender-real-time-interactive, branch di integrazione claude/inflatable-structures-modeling-xbbu0f).
Leggi, in ordine: docs/pneuma/PLAN.md §0–§5, docs/pneuma/CONTRACTS.md (C1, C3, C5, C6, C9), docs/pneuma/agents/A04-gas-chambers.md, docs/pneuma/RESEARCH.md §3 e docs/pneuma/research/verify_formulas.py.
Regole: (1) tocca solo i file di tua proprietà (PLAN §6.3); (2) contract-first: se un contratto non basta scrivi docs/pneuma/requests/A04-to-A00-<slug>.md e prosegui con un adattatore locale; (3) test insieme al codice; (4) commit piccoli "A04: <messaggio>" sul branch pneuma/A04-gas; (5) nessuna costante fisica o di materiale senza fonte: TODO(source); (6) non fingere risultati: se un test non passa, riportalo; (7) a fine lavoro esegui tools/pneuma/run_all_tests.sh, compila il Log e riassumi deviazioni e numeri misurati.
Primi passi: porta verify_formulas.py in test veri (A04.1–A04.2), poi orifizi e rete (A04.3–A04.4) e le soluzioni analitiche di G04 (A04.9).
```

## 10. Log (da compilare)
| Data | Sessione | Cosa è stato fatto | Numeri misurati | Deviazioni / richieste aperte |
|---|---|---|---|---|
| | | | | |
