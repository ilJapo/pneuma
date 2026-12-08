# A03 — Energies (membrana ortotropa, flessione, tether, cuciture)

| Campo | Valore |
|---|---|
| Stato | non iniziato |
| Ondata / taglia | 1 / L (3–5 sessioni) |
| Dipende da | A00 (contratti 1.0); fixture di A02 quando disponibili (all'inizio costruisci mesh di prova a mano) |
| Sblocca | A05, A06 (energia `nedo_compat`), A08, A11 (sforzi per le mappe), A13 |
| GPU | opzionale (kernel Warp girano anche su CPU) |
| Branch | `pneuma/A03-energy` |

## 1. Missione
Implementare i termini energetici del **tessuto** come `EnergyTerm` (C5): membrana ortotropa con rigidezze di ordito/trama/taglio, comportamento a *tension field* (compressione quasi nulla ⇒ grinze) e limitatore di allungamento; flessione a cerniera con anisotropia; tether; cuciture punto-su-bordo; ancoraggi; inerzia/gravità. Ogni termine in **due forme**: NumPy float64 (riferimento) e Warp float32 (prestazioni), con forma "scatter" (gradiente globale) e "gather" (per-vertice, `g` e `H` 3×3 per VBD).

## 2. Perché conta
È la fisica che l'utente chiama "elasticità". Gli stessi gradienti alimentano VBD (A05) e nedo (A06): se sono sbagliati, falliscono entrambi in modi difficili da diagnosticare. Il test a differenze finite è obbligatorio.

## 3. Proprietà dei file
Possiedi `pneuma/energy/**` e `tests/pneuma/energy/**`. I kernel Warp **devono stare in file `.py`** (non `exec`/stdin: verificato [M], vedi `docs/pneuma/research/warp_cpu_bench.py`). **Non toccare** `contracts.py`, né i termini del gas (A04).

## 4. Deliverable
`pneuma/energy/{membrane.py, bending.py, tether.py, stitch.py, anchor.py, inertia.py, nedo_compat.py, kernels_wp.py, stress.py, registry.py}` · fixture `tests/pneuma/energy/fixtures.py` · nota di derivazione `docs/pneuma/energy-derivations.md`.

## 5. Task
- [ ] **A03.1** **Membrana ortotropa**. Proposta (da raffinare e documentare): `F = Ds·Dm⁻¹` (3×2); assi materiali `u = face_grain`, `v = u⊥`; `λ_u = ‖F u‖`, `λ_v = ‖F v‖`, `ε = λ−1`, taglio `γ = (F u)·(F v)/(λ_u λ_v)`. Densità di energia `ψ = ½ k_u s(ε_u) ε_u² + ½ k_v s(ε_v) ε_v² + ½ k_s γ²` con `s(ε) = 1` per `ε ≥ 0` e `s(ε) = buckling_ratio` per `ε < 0` (continua in derivata prima); energia `A0·ψ` (le `k` sono in N/m). Gradiente `P = ∂ψ/∂F` in forma chiusa; Hessiana 3×3 per vertice proiettata PSD (Gauss–Newton + clamp degli autovalori).
- [ ] **A03.2** **Limitatore**: oltre `max_strain` aggiungi un termine quadratico con rigidezza `k_lim` (default `10·k`), C¹; regione *toe* (`toe_strain`) opzionale in v1 (se esclusa, dichiaralo).
- [ ] **A03.3** **Flessione**: energia di cerniera `½ k_b ℓ θ²` con `θ` relativo a `hinge_rest` (C1). Anisotropia: `k_b` interpolato fra `bend_warp/bend_weft/bend_bias` in funzione dell'angolo fra lo spigolo e il grano. **Derivare** la relazione con la rigidezza flessionale per unità di larghezza `D = E t³/12(1−ν²)` e verificarla con il test del cilindro: energia totale ≈ `½ D κ² · Area` con `κ = 1/R` (una sola curvatura principale) [formula standard di lastra: da verificare in A03, non assunta].
- [ ] **A03.4** `tether` (solo trazione: `½ k (max(0, ℓ−ℓ0))²`), `stitch` (`½ k ‖x_i − (x_j + r(x_k−x_j))‖²` come nedo), `anchor`/pin soft, `inertia` (`½‖x−x̃‖²_M/dt²` con `x̃ = x_n + dt·v_n + dt²·a_ext`), gravità (Y-up, da `Scenario` convertito da A02).
- [ ] **A03.5** `nedo_compat.py`: replica **esattamente** l'energia di nedo (stiramento `μ/2(‖F‖²−2J)+κ/2(J−1)²` con estensione C¹ per `det<1e-20`, flessione `edge_ke`, gravità) — serve ad A06 per valutare nedo "in distribuzione". Fonte: `nedo/energy/{physical,kernels}.py` e `nedo/config.py` (Apache-2.0: cita e rispetta la licenza se copi qualcosa; preferisci riscrivere).
- [ ] **A03.6** Kernel Warp: forma scatter (atomic add) e forma gather (CSR per vertice, senza atomics), entrambe misurate (riferimento: membrana-solo, gather ≈ 3 ms a 22,5k vertici su CPU [M]).
- [ ] **A03.7** `element_stress`: per faccia strain principali e tensioni principali (N/m) per mappe (A11) e per G02.
- [ ] **A03.8** `registry.py`: costruzione dei termini da `SimModel` + controlli (`fabric.<n>.stiff` scala live, C6).
- [ ] **A03.9** Documenta in `energy-derivations.md`: formule, unità, la legge **chiusa per la sfera** di G01: con `k_warp = k_weft = k` e nessun accoppiamento di Poisson, `p·R = 2k(R/R0 − 1)` ⇒ `R = R0/(1 − p R0/(2k))` (valida per `p R0 < 2k`) — **derivazione mia, da verificare** — e il fatto che per G02 il rapporto `T_θ/T_x = 2` vale per equilibrio statico indipendentemente dalla legge costitutiva.

## 6. Interfacce
Consumi `SimModel` (C3). Produci `EnergyTerm` (C5) registrati in `registry.py`; A05 li chiama in `vertex_terms`; A06 li usa in forma scatter; A11 chiama `element_stress`. Concorda con A04 il formato dei buffer per-vertice `g, H` (stesso layout, così A05 somma i contributi senza copie).

## 7. Test di accettazione
| ID | Verifica |
|---|---|
| A03-T1 | per **ogni** termine: gradiente vs differenze finite centrali (err. rel. ≤ 1e-6 in f64, ≤ 1e-3 in f32); blocco 3×3 PSD; invarianza rigida (< 1e-6 rel.); `grad_scatter` ≡ somma di `vertex_terms.g` (C5) |
| A03-T2 | striscia uniassiale: tensione = `k·ε` (±1e-6); taglio semplice: tensione = `k_s·γ`; `buckling_ratio = 0` ⇒ tensione di compressione nulla |
| A03-T3 | limitatore: tensione monotona crescente e C¹ attraverso `max_strain` |
| A03-T4 | flessione: cilindro di raggio R discretizzato: energia ≈ `½ D κ² A` entro 5 %; cerniera piatta a riposo ⇒ energia 0 |
| A03-T5 | parità Warp(f32) vs NumPy(f64): errore relativo energia e gradiente ≤ 1e-4 su mesh casuali |
| A03-T6 | `nedo_compat`: energia e gradiente uguali a quelli del repo nedo su una mesh di prova (confronto numerico, test marcato `gpu` se serve CUDA per eseguire nedo; il riferimento NumPy dei suoi formule è comunque testabile su CPU) |
| A03-T7 | benchmark `perf` registrato: scatter e gather a 2.5k/10k/22.5k vertici (confronto con la tabella di PLAN §8.4) |

## 8. Rischi e punti aperti
- **Rigidezze elevate** dei teli tecnici ⇒ cattivo condizionamento in f32: valutare scalatura adimensionale dell'energia e massa effettiva; riportare i limiti numerici incontrati.
- Grano degenerato (parallelo a uno spigolo), triangoli quasi collassati: proteggere i denominatori.
- La legge "ordito/trama indipendenti" non è rotazionalmente invariante in caso generale: documentarlo (per G01/G02 le deformazioni sono equibiassiali/statiche, quindi il test è valido).
- Modello tension-field semplificato: nessuna grinza sub-mesh; accettato per "efficienza, non precisione".

## 9. Prompt di avvio (copia-incolla)
```
Sei il sub-agent **A03 Energies** del progetto Pneuma (strutture gonfiabili, app standalone; repo Blender-real-time-interactive, branch di integrazione claude/inflatable-structures-modeling-xbbu0f).
Leggi, in ordine: docs/pneuma/PLAN.md §0–§5, docs/pneuma/CONTRACTS.md (C1, C3, C5, C9), docs/pneuma/agents/A03-energies.md, docs/pneuma/RESEARCH.md §1–§4 e docs/pneuma/research/warp_cpu_bench.py.
Regole: (1) tocca solo i file di tua proprietà (PLAN §6.3); (2) contract-first: se un contratto non basta scrivi docs/pneuma/requests/A03-to-A00-<slug>.md e prosegui con un adattatore locale; (3) test insieme al codice (il test a differenze finite viene PRIMA del kernel Warp); (4) commit piccoli "A03: <messaggio>" sul branch pneuma/A03-energy; (5) nessuna costante fisica o di materiale senza fonte: TODO(source); (6) non fingere risultati; (7) a fine lavoro esegui tools/pneuma/run_all_tests.sh, compila il Log e riassumi deviazioni e numeri misurati.
Primi passi: implementa la versione NumPy f64 di membrana+flessione con test FD (A03.1, A03.3, A03-T1), poi i kernel Warp (A03.6), poi gli altri termini.
```

## 10. Log (da compilare)
| Data | Sessione | Cosa è stato fatto | Numeri misurati | Deviazioni / richieste aperte |
|---|---|---|---|---|
| | | | | |
