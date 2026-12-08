# Pneuma — specifica UI (A10.0) · prototipo v0

> **Stato:** bozza da rivedere con te · **Data:** 2026-12-08 · **Codice:** `pneuma_app/ui/` · **Avvio:** `python -m pneuma_app.ui`
> **Backend:** finto (cinematico, nessuna fisica). Le forme e le tensioni mostrate sono **illustrative**.
> Lingua: specifica in italiano; stringhe dell'interfaccia in inglese (D5).

## 1. Idea in una riga
Una finestra **2D ↔ 3D sincronizzata** come nei software per capi (CLO3D, Marvelous Designer), ma con
gli oggetti dei gonfiabili: si **disegnano le camere (airbeam) in pianta**, si **cuciono lembi di tessuto
fra due camere**, si **gonfia**, si guarda la **mappa di tensione**, si ottiene il **cartamodello**.
Il flusso a stadi viene dai software per membrane tese (form-finding → analisi → cutting pattern).

## 2. Layout (A10.1)

```
┌──────────────────────────────────────────────────────────────────────────────────────────────┐
│ Pneuma  New▾ Open Save ↶ ↷   [1 Design][2 Inflate][3 Analyze][4 Pattern][5 Export]   Doctor │
├──────────┬──────────────────────────────┬┬──────────────────────────────┬───────────────────┤
│ TOOLS    │ [Plan|Pattern]  hint          ││ [Shaded|Tension|Fill] ▶ Step ↺│ PROPERTIES        │
│ ↖ Select │                              ││                              │  (oggetto scelto  │
│ ⌒ Airbeam│   finestra 2D (SVG, metri)   ││   vista 3D (three.js, Z-up)  │   o opzioni dello │
│ ▦ Flap   │   pianta: camere + lembi     ││   picking → selezione        │   strumento)      │
│ ⧓ Valve  │   cartamodello: pezzi piani  ││   mappe + legenda            │ PNEUMATIC NETWORK │
│ ⊕ Pump   │                              ││                              │  camere=nodi,     │
│ OBJECTS  │                              ││   [fake backend · illustr.]  │  valvole=archi    │
│ albero   │                              ││                              │ LIVE (slider C6)  │
├──────────┴──────────────────────────────┴┴──────────────────────────────┴───────────────────┤
│ backend: fake · sim Hz · ms · view fps · t · running · tool                 2 errors · 1 warn│
└──────────────────────────────────────────────────────────────────────────────────────────────┘
```

La selezione è **una sola** e condivisa: albero, pianta, cartamodello, vista 3D e grafo pneumatico
evidenziano lo stesso oggetto (`ribs/beam1`, `flaps/flap2`, `chambers/c1`, …).

## 3. Flusso per U7 (camere + lembi) — come si usa oggi
1. **Design** · tasto **B** (Airbeam): clic per i punti della spina in pianta, doppio clic o Invio per
   chiudere. Ogni airbeam crea *una costa + la sua camera + una pompa*. Raggio, altezza d'arco,
   pressione bersaglio e tessuto sono nelle **opzioni dello strumento** (pannello a destra).
2. Tasto **F** (Flap): clic sul primo airbeam, poi sul secondo → lembo cucito sui lati affacciati,
   sul tratto `span` (in % della lunghezza). Poi in Properties: ease, pre-tensione, grano, tessuto.
3. Tasto **L** (Valve): due clic → valvola fra le due camere (check = solo dalla prima alla seconda).
4. **Inflate** (2 o Spazio): la simulazione parte; la mappa *Fill* mostra p/target per camera; gli
   slider *Live* cambiano la pressione bersaglio in tempo reale (nomi C6: `chamber.<id>.target`).
5. **Analyze** (3): mappa *Tension* (N/m, scala globale come la modalità "Global" di CLO).
6. **Pattern** (4): pezzi piani con margine di cucitura, linea del grano, tacche dove si attaccano i lembi.
7. **Export** (5): Design JSON, foglio del cartamodello SVG (1 unità = 1 m). OBJ/glTF arriva con A09.9.

Gli stadi dopo *Design* sono **bloccati se ci sono errori** (`E-DOC-…`); il pulsante in basso a destra
apre l'elenco dei problemi e un clic seleziona l'oggetto colpevole.

Scorciatoie: V/B/F/L/P strumenti · 1–5 stadi · Spazio run/pausa · Canc elimina · Esc annulla ·
Ctrl+Z / Ctrl+Shift+Z · Ctrl+S salva · Home inquadra · rotella zoom, tasto centrale/destro pan in 2D.

## 3b. Modalità Advanced (pulsante in alto a destra)
Il pulsante **Advanced** mostra i controlli di forma avanzati; la scelta resta salvata nel browser.
Le spine curve ("Curved spine") ci sono anche in modalità base: il nuovo airbeam di default è curvo.

| Oggetto | Controllo | Cosa fa |
|---|---|---|
| Airbeam | **Mode**: *Plan + arch height* / *Free 3D* | in Free 3D ogni punto di controllo ha la sua altezza z (passando a Free le altezze dell'arco vengono copiate nei punti) |
| Airbeam | **Curved spine** | spline (Catmull-Rom) che passa per i punti di controllo |
| Airbeam | **Control points** (tabella x, y, z, r in cm) | raggio per punto = tubi rastremati/rigonfi; + inserisce, × elimina; "Taper ends", "Swell ends", "Even radius" |
| Airbeam | **Cross-section**: Circle, Ellipse, Pillow, Rounded rectangle; Width/height, Roll, Corner round | sezioni non circolari (superellisse); Roll ruota la sezione attorno alla spina |
| Pianta | Shift+clic sull'airbeam selezionato / doppio clic su una maniglia | aggiunge / toglie un punto di controllo |
| Lembo | **Joined**: *Continuous seam* / *At points (tacks)* + numero di punti | il lembo è cucito di continuo oppure fissato solo in N punti: fra i punti il bordo è libero e si incurva |
| Lembo | **Seam angle** per ciascun tubo | dove gira la cucitura attorno al tubo: 0° di fianco, +90° sopra, −90° sotto |
| Lembo | **Free edges**: *Straight* / *Scalloped* + profondità | i lati liberi del lembo tagliati ad arco verso l'interno (anche nel cartamodello) |
| Cartamodello | corpo del tubo sviluppato | la larghezza segue il perimetro locale della sezione (tubo rastremato ⇒ pezzo sagomato); tacche nei punti di fissaggio |

Esempio pronto: **New → Curved canopy (advanced shapes)**: due archi 3D curvi e rastremati (sezione ellittica e a cuscino),
un lembo fissato in 6 punti con lati smerlati, un tubo a S a sezione rettangolare arrotondata.

## 4. Cosa prendiamo dai software tessili e cosa è nostro

| Da | Idea | Nel prototipo |
|---|---|---|
| CLO3D / Marvelous | finestra 2D↔3D sincronizzata | pianta/cartamodello ↔ 3D, selezione condivisa |
| CLO3D / Marvelous | Physical Property a gruppi + preset | pannello Fabric: Stretch, Shear, Bending, Buckling, Limits, Damping, Mass; preset; unità comode (kN/m, g/m², %) |
| CLO Fit Maps | mappe Stress/Strain, scala globale | mappa *Tension* (N/m) + *Fill* |
| Membrane tese | pipeline a stadi | stepper Design → Inflate → Analyze → Pattern → Export |
| Cartamodello | margini, grano, tacche | pezzi P0 con margine 1,5 cm, freccia del grano, tacche dei lembi |
| Grasshopper | slider live | pannello Live (canali C6, non salvati) |
| **Nostro** | camere a gas vere, rete pneumatica | strumenti Airbeam/Valve/Pump, grafo camere-valvole-pompe, pressione per camera |
| **Nostro** | lembi fra camere diverse (U7) | strumento Flap, entità `flaps` |

Niente asset, nomi o icone di CLO/Marvelous (RESEARCH §9): solo il flusso di lavoro.

## 5. Ipotesi (da confermare o smontare)

| ID | Ipotesi | Perché | Come si verifica / chi la chiude |
|---|---|---|---|
| **H1** | `CommandStore` locale al posto di `Session`/`commands` di A09 | A09 non esiste ancora | quando arriva A09 il file `model.py` diventa uno shim; stessi comandi JSON |
| **H2** | Entità `flaps` nel Design (non c'è in C2) | U7 ha bisogno di "lembo fra due camere"; con `Panel`+`Seam`+`EdgeRef` oggi non si esprime "lato affacciato di un tubo" | richiesta `requests/A10-to-A00-flap-entity.md`; A02 la compila in Panel + 2 Seam |
| **H3** | Spina disegnata **in pianta + altezza d'arco** (parabola) | copre U1/U7/U4 con due clic; l'editing 3D libero è costoso | revisione UX con te (A10-T7); poi A10.7 |
| **H4** | Undo/redo a **istantanee** del documento | semplice e sicuro per documenti piccoli | A09.4 passa a diff/patch di A01 |
| **H5** | Backend finto **cinematico**: raggio e arco crescono col riempimento, lembo con freccia che cala | serve solo a dare vita alla UI | sostituito da `FakeBackend` (A00) e poi VBD (A05) |
| **H6** | Server **stdlib** (`http.server`) + polling a ~30 Hz, niente FastAPI/WebSocket | zero `pip install`; mesh piccole | spike S0: misurare a 20k vertici; se non basta → WebSocket + binario |
| **H7** | Cartamodello P0: airbeam = rettangolo L × 2πr + 2 calotte a disco (raggio πr/2, approssimato); lembo = trapezio con lati = tratti cuciti e altezza = distanza fra i tubi × (1+ease) | dà già misure utili per un primo taglio | A08 (appiattimento vero, compensazione) |
| **H8** | Margine di cucitura fisso 1,5 cm, grano lungo l'asse del tubo | valore tipico di sartoria, non verificato per teli tecnici | renderlo proprietà del tessuto/cucitura |
| **H9** | Tutti i numeri dei preset di tessuto sono **segnaposto** (`TODO(source)`) | nessuna scheda tecnica ancora (RESEARCH §11.5) | sostituire con dati da datasheet; la UI mostra l'avviso |
| **H10** | Tensione colorata: tubi `T = p·r` (formula verificata, PLAN §3.2); lembi = valore **inventato** proporzionale | solo per provare la mappa | A11 con le tensioni del solver |
| **H12** | Sezione del tubo come **superellisse** (`rib.section`: shape, aspect, roll, corner); `radius` = semi-altezza, semi-larghezza = r·aspect | un solo modello copre cerchio, ellisse, cuscino, rettangolo arrotondato | richiesta `A10-to-A00-flap-entity.md` (§sezione); A02 deve generare la mesh vera |
| **H13** | Cartamodello del corpo = **sviluppo approssimato** (larghezza = perimetro locale lungo la lunghezza d'arco); calotte = dischi di raggio P/4 | esatto per cilindri, buona prima stima per tubi poco rastremati e poco curvi | A08: appiattimento vero (le curve forti richiedono pinces/pezzi multipli) |
| **H14** | Lembo "a punti": fra due fissaggi il bordo si accorcia e scende di una quantità fissa nella sim finta | solo visivo | solver reale (A05) con vincoli puntuali |
| **H11** | Toolkit: **web locale** (SVG per il 2D, three.js r171 vendorizzato, nessun bundler) | raccomandazione del brief; testabile con Playwright | ADR 0002 (bozza): manca il confronto misurato con Polyscope/Qt |

## 6. Prossimi passi proposti
1. **Tu provi il prototipo** (15 minuti, U7) e dici cosa non torna: è l'unico vero test (A10-T7).
2. Spike S0 con misure (20k vertici, 60 fps sulla tua NVIDIA) e chiusura ADR 0002.
3. Collegare A09 (`Session`) e il `FakeBackend` di A00 quando esistono, togliendo H1/H5.
4. Editor 2D dei pezzi (P1): spostare/ruotare pezzi, modificare contorni, corrispondenza delle cuciture.
5. Spina 3D editabile, coste a raggio variabile, tiranti e ancoraggi (A10.6–A10.7).

## 7. Test
- `pytest tests/pneuma/ui` — comandi (accettati/rifiutati, undo/redo, cascata), template, controlli "latest wins", server HTTP.
- `node tests/pneuma/ui/walkthrough_u7.cjs` (server avviato con `--template empty`) — **U7 col mouse**:
  3 airbeam disegnati in pianta + 2 lembi → `issues == []`, nessun errore in console, screenshot.
