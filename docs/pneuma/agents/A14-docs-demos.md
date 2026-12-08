# A14 — Docs & Demos (manuale, esempi, preset finali, release)

| Campo | Valore |
|---|---|
| Stato | non iniziato |
| Ondata / taglia | 4 / M (2–3 sessioni; bozze del manuale possono iniziare in W3) |
| Dipende da | tutti (A01 preset, A10 UI, A11 mappe, A12 live, A08 export, A13 report) |
| Sblocca | milestone M5, gate **G7** (release readiness) |
| GPU | no |
| Branch | `pneuma/A14-docs` |

## 1. Missione
Rendere il progetto usabile da una persona nuova: **manuale utente** (inglese, D5), tutorial per i casi U1–U6, **esempi eseguibili**, preset di tessuto **senza `TODO(source)`**, audit licenze, pacchetto dell'estensione `.zip`, checklist di rilascio e CHANGELOG.

## 2. Perché conta
Il criterio di successo n. 3 (PLAN §2.5: un utente nuovo completa U1 in < 15 min) si verifica solo con documentazione e esempi che funzionano davvero. Senza un audit di licenze e fonti, il rilascio è rischioso (checkpoint nedo, preset di materiale, brevetti).

## 3. Proprietà dei file
Possiedi `docs/pneuma/MANUAL.md` (+ `MANUAL_IT.md` se D5 lo richiede), `docs/pneuma/CHANGELOG.md`, `docs/pneuma/RELEASE_CHECKLIST.md`, `docs/pneuma/LICENSES.md`, `NOTICE` (radice), `examples/pneuma/**`, `tools/pneuma/check_docs.py`. **Eccezione concordata:** una sezione "Pneuma" in `README.md` di radice, aggiunta solo a fine lavoro e dopo il tuo ok. Non toccare codice di altri agenti: i problemi si segnalano con richieste.

## 4. Deliverable
Manuale (struttura: Quick start · Concetti [tessuto, camere, coste, cuciture, tier] · Tutorial **U7 camere collegate da lembi (caso guida)**, U1 tenda ad archi, U3 arco con gonfiaggio sequenziale, U4 pannello drop-stitch, U2 ala/aquilone LEI nel vento, U6 controllo MIDI/OSC · Riferimento UI · Libreria di tessuti e tabella delle fonti · Prestazioni e tier · Risoluzione problemi con **tutti i codici `E-/W-`** · FAQ) · `examples/pneuma/*.py` (scene costruite via script, nello stile di `demo/build_demo.py`) · preset finali · `LICENSES.md` · pacchetto `.zip` · checklist.

## 5. Task
- [ ] **A14.1** Scheletro del manuale e **esempi eseguibili** headless (`examples/pneuma/u7_multichamber_flaps.py`, `examples/pneuma/u1_arch_tent.py`, `u3_inflatable_arch.py`, `u4_dropstitch.py`, `u2_lei_kite.py`, `u6_live_controls.py`) che generano le scene con i builder di A01 e producono un'immagine/anteprima o un `.blend` piccolo.
- [ ] **A14.2** `tools/pneuma/check_docs.py`: estrae i blocchi di codice marcati ` ```python pneuma-run ` e li esegue in CI; controlla i link interni; verifica che **ogni codice `E-/W-`** presente nel codice compaia nella tabella di risoluzione problemi (e viceversa).
- [ ] **A14.3** **Chiusura dei preset**: con A01 risolvi ogni `TODO(source)`; per ogni tessuto riporta fonte, data di consultazione, e `confidence` (`datasheet/derived/placeholder`); i `placeholder` restano marcati come tali nel manuale.
- [ ] **A14.4** **Audit licenze** (`LICENSES.md` + `NOTICE`): add-on GPL-3.0-or-later; terzi (Warp Apache-2.0, numpy/scipy BSD, nedo Apache-2.0, eventuale VSM, `ezdxf`/`reportlab`/`msgpack`); **licenza dei dataset del checkpoint di nedo**; elenco brevetti noti sui vincoli di pressione PBD (US 7,616,204; US 11,270,041) e nota che **non è consulenza legale**.
- [ ] **A14.5** Pacchetto: installazione dell'app (`pip install .` + comando di avvio, verificata su Linux) e, **solo se esiste A15**, `tools/pneuma/build_extension.py` (A00) → `dist/pneuma.zip` con manifest valido; se è disponibile un binario di Blender, esegui la validazione/build dell'estensione con la sua riga di comando (**non verificata in pianificazione**; se manca, dichiaralo nel Log).
- [ ] **A14.6** Copioni per video dimostrativi (storyboard testuali) per U1, U3, U6; **non** registrare video.
- [ ] **A14.7** `RELEASE_CHECKLIST.md` che incarna **G7**: test verdi (unit, scenari, bpy, Live Nodes 51/51), manuale e esempi eseguiti da `check_docs.py`, preset senza `TODO(source)`, `NOTICE`/`LICENSES.md` verificati, `CHANGELOG`, versione, tag.
- [ ] **A14.8** Traduzione italiana (se D5 la richiede) e predisposizione i18n (stringhe UI già in inglese).

## 6. Interfacce
Consumi tutto; non produci codice di prodotto. Segnala a A13 le scene d'oro da pubblicare nel manuale (con tolleranze) e agli altri agenti i punti dove il manuale non può essere scritto perché la funzione non esiste.

## 7. Test di accettazione
| ID | Verifica |
|---|---|
| A14-T1 | `check_docs.py` verde: blocchi `pneuma-run` eseguiti, link validi, codici di errore coperti |
| A14-T2 | gli esempi `examples/pneuma/*.py` girano headless (app) con `FakeBackend`/`vbd-warp-cpu` e, con A15, anche con `bpy` e producono l'output atteso |
| A14-T3 | nessun `TODO(source)` residuo nei preset pubblicati (altrimenti il tessuto è marcato `placeholder` e la UI lo mostra) |
| A14-T4 | `LICENSES.md` elenca ogni dipendenza con licenza e compatibilità con GPL-3.0-or-later; il punto sui dataset di nedo è risolto o dichiarato aperto |
| A14-T5 | **Prova con utente nuovo** (umana): U1 completato in < 15 min seguendo il manuale — esito nel Log |
| A14-T6 | `RELEASE_CHECKLIST.md` compilata con evidenze (comandi, hash, numeri) |

## 8. Rischi e punti aperti
- Documentare funzioni non finite: scrivere solo ciò che esiste; usare "non ancora disponibile" in modo esplicito.
- Tutorial che dipendono da hardware (MIDI, GPU): fornire alternative simulate.
- La verifica di installazione su macOS/Windows non è possibile dai container: indicarlo.

## 9. Prompt di avvio (copia-incolla)
```
Sei il sub-agent **A14 Docs & Demos** del progetto Pneuma (strutture gonfiabili, app standalone; repo Blender-real-time-interactive, branch di integrazione claude/inflatable-structures-modeling-xbbu0f).
Leggi, in ordine: docs/pneuma/PLAN.md (tutto), docs/pneuma/CONTRACTS.md, docs/pneuma/agents/A14-docs-demos.md, docs/pneuma/RESEARCH.md, i Log degli altri brief in docs/pneuma/agents/ e lo stile esistente di docs/MANUAL.md, docs/NODES.md e demo/build_demo.py.
Regole: (1) tocca solo i file di tua proprietà (PLAN §6.3); (2) se un modulo non offre ciò che serve, scrivi docs/pneuma/requests/A14-to-<ID>-<slug>.md; (3) ogni esempio del manuale deve essere eseguito, non solo scritto; (4) commit piccoli "A14: <messaggio>" sul branch pneuma/A14-docs; (5) nessun numero di materiale senza fonte; (6) non dichiarare funzioni inesistenti; (7) a fine lavoro esegui tools/pneuma/run_all_tests.sh e tools/pneuma/check_docs.py, compila il Log e riassumi deviazioni.
Primi passi: A14.1–A14.2 (scheletro + check_docs) già in W3, così il manuale cresce con il prodotto; A14.4 (audit licenze) in parallelo.
```

## 10. Log (da compilare)
| Data | Sessione | Cosa è stato fatto | Numeri misurati | Deviazioni / richieste aperte |
|---|---|---|---|---|
| | | | | |
