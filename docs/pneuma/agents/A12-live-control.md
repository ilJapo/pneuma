# A12 — Live Control (OSC/MIDI diretti, timeline, telemetria in uscita)

| Campo | Valore |
|---|---|
| Stato | non iniziato — **priorità bassa** (D2: U6 viene dopo U7) |
| Ondata / taglia | 3 / S (1–2 sessioni) |
| Dipende da | A09 (`Session`, registro dei canali C6, timeline); A04 (nomi dei canali pneumatici) |
| Sblocca | caso U6 (performance live), scena **G11** |
| GPU | no |
| Branch | `pneuma/A12-live` |

> **Nota v0.2.** Nella v0.1 era "Live Nodes Bridge" (nodi dentro Blender). Ora l'app riceve **OSC/MIDI direttamente**; il ponte Live Nodes è stato annullato e il suo codice rimosso dal repo.

## 1. Missione
Permettere di pilotare la simulazione dal vivo — manopole MIDI, controller OSC (TouchOSC…), script — mappando messaggi sui **controlli C6** (`chamber.<n>.target`, `valve.<n>.open`, `wind.*`, `fabric.<n>.stiff`) e pubblicando la telemetria (`chamber.<n>.p`, `sim.*`) in uscita via OSC.

## 2. Perché conta
È la versione "performance" di forma ed elasticità: cambiare pressioni e rigidezza in modo continuo. Il costo è basso perché `Session.set_controls` esiste già (A09).

## 3. Proprietà dei file
`pneuma_app/live/**` e `tests/pneuma/live/**`. **Non toccare** `session/` (A09) né `pneuma_blender/` (A15). Dipendenze **opzionali con import guardato**; verificare le licenze prima di dichiararle (candidati, [K] non verificati: `python-osc`, `mido` + `python-rtmidi`).

## 4. Deliverable
`pneuma_app/live/{osc.py, midi.py, mapping.py, learn.py, timeline.py}` · pannello di mappatura per A10 (dati e comandi, non UI).

## 5. Task
- [ ] **A12.1** `mapping.py`: tabella *sorgente → controllo* con scala, offset, clamp, **smoothing** (passa-basso con costante di tempo) e curva (lineare/esp.); salvata nel progetto (A09).
- [ ] **A12.2** `osc.py`: server UDP in ingresso (indirizzi `/pneuma/<canale>`) e client in uscita per la telemetria a frequenza configurabile; bundle e tipi float/int.
- [ ] **A12.3** `midi.py`: ingresso MIDI (CC, note) su Linux/ALSA; elenco dispositivi; **MIDI learn** (`learn.py`: muovi una manopola → scegli il controllo).
- [ ] **A12.4** `timeline.py`: sequenze temporizzate di controlli (rampe, passi, loop) per gonfiaggi ripetibili (U3/U7); usa `Scenario.events` di A09.
- [ ] **A12.5** Robustezza: nomi non validi → avviso con suggerimento; dispositivo scollegato → nessuna eccezione; carico di messaggi (1 kHz) non degrada la sim.
- [ ] **A12.6** **G11**: messaggio OSC in ingresso → `set_controls` → telemetria visibile nel frame successivo (≤ 1 frame di *propagazione*; la dinamica fisica della pressione è un altro tempo).

## 6. Interfacce
Consumi `Session.set_controls`, `telemetry`, `names()` (A09). Produci mappature, ricevitori e trasmettitori. Cambi ai nomi C6 ⇒ richiesta ad A00.

## 7. Test di accettazione
| ID | Verifica |
|---|---|
| A12-T1 | mappatura: scala/offset/clamp/smoothing numericamente corretti; curva esponenziale monotona |
| A12-T2 | OSC su loopback UDP: pacchetto → controllo ricevuto; telemetria in uscita alla frequenza richiesta (± 10 %) |
| A12-T3 | MIDI con porta simulata: CC → controllo; *learn* associa il controllo scelto |
| A12-T4 | **G11** con `FakeBackend`: ritardo di propagazione ≤ 1 frame |
| A12-T5 | 1000 msg/s per 10 s: nessuna perdita oltre la soglia dichiarata, costo CPU < 5 % di un core (avviso) |
| A12-T6 | senza dipendenze opzionali installate, `import pneuma_app.live` funziona e le funzioni dipendenti segnalano un errore chiaro |

## 8. Rischi e punti aperti
- Hardware MIDI/OSC reale non testabile in cloud: test con loopback e porte simulate; prova reale = tua.
- Latenza percepita (criterio di successo n. 5, < 100 ms) dipende dalla UI e dal backend, non solo da questo modulo.

## 9. Prompt di avvio (copia-incolla)
```
Sei il sub-agent **A12 Live Control** del progetto Pneuma (strutture gonfiabili, app standalone; repo Blender-real-time-interactive, branch di integrazione claude/inflatable-structures-modeling-xbbu0f).
Leggi, in ordine: docs/pneuma/PLAN.md §0–§5, docs/pneuma/CONTRACTS.md (C6, C9), docs/pneuma/agents/A12-live-control.md e il brief di A09.
Regole: (1) tocca solo i file di tua proprietà (PLAN §6.3); (2) contract-first; (3) test insieme al codice; (4) commit piccoli "A12: <messaggio>" sul branch pneuma/A12-live; (5) verifica la licenza di ogni dipendenza prima di usarla; (6) non fingere risultati; (7) a fine lavoro esegui tools/pneuma/run_all_tests.sh, compila il Log e riassumi deviazioni e numeri misurati.
Primi passi: mapping.py con i suoi test, poi OSC su loopback, poi MIDI e learn.
```

## 10. Log (da compilare)
| Data | Sessione | Cosa è stato fatto | Numeri misurati | Deviazioni / richieste aperte |
|---|---|---|---|---|
| | | | | |
