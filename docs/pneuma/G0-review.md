# Gate G0 — riepilogo di una pagina per la tua approvazione

> Stato: **in attesa di te.** A00 (Foundation) è completato come proposta; nessun altro agente è stato lanciato. Dettagli e motivazioni: [`adr/0001-contracts-v1.md`](adr/0001-contracts-v1.md).

## Cosa c'è ora (tutto testato, 70 test verdi su Python 3.11/3.12/3.13)
- `pneuma/contracts.py` — il `Design` (JSON ↔ oggetti, hash stabile, validazione strutturale), `SimModel`, `SolverBackend`, `EnergyTerm`, `Tier`, comandi di `Session`; **solo numpy**.
- `pneuma/frames.py` (Z-up ↔ Y-up), `pneuma/errors.py` (codici `E-/W-`).
- `FakeBackend` + suite di conformità con 9 controlli (provati anche *contro* 7 backend difettosi).
- `docs/pneuma/contracts.schema.json` (generato), `tools/pneuma/{bootstrap_env.sh,run_all_tests.sh,gen_schema.py,build_extension.py}`, `.github/workflows/pneuma.yml` (non eseguito su GitHub), `pyproject.toml`.

## Cosa devi decidere (tutto il resto è tecnico)
| # | Decisione | Mia raccomandazione |
|---|---|---|
| 1 | **Approvare i contratti rc1 come 1.0** (poi cambiarli costa una richiesta + ADR) | sì, dopo aver letto i punti 2–4 |
| 2 | **Q1: riposo per faccia** (`face_rest2d`, `face_panel`) invece che per vertice. Obbliga A06 ad adattare l'ingresso di nedo, che non ho verificato | sì: è l'unico modo coerente con vertici condivisi fra camere (caso U7) |
| 3 | **Q5: "latest wins" per chiave** nei controlli | sì |
| 4 | **Tutto immutabile (`frozen`)**: le modifiche passano da patch | sì: semplifica undo/redo (A09) |
| 5 | Formato delle patch = sottoinsieme di RFC 6902 | provvisorio: A01 può proporre altro |

## Limiti dichiarati
- La CI non è mai girata su GitHub; `bootstrap_env.sh` è provato solo su un ambiente che aveva già numpy/pytest.
- `FakeBackend` è una finta: la sua legge pressione→scala è cosmetica, nessuna fisica del tessuto.
- Nessun test su GPU (il container non ne ha).

## Dopo l'approvazione
Come da `PLAN.md §12`: lanciare in parallelo **A01 A02 A03 A04 A09 A13**; sulla tua macchina NVIDIA **A06 spike S1** (esempi di nedo) in parallelo; **A10.S0** appena A09 ha la `Session` minima.
