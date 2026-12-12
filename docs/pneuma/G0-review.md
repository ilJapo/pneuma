# Gate G0 — riepilogo di una pagina per la tua approvazione

> Stato: **in attesa di te.** A00 (Foundation) è completato *come proposta*; non ho lanciato altri agenti. Dettagli e motivazioni: [`adr/0001-contracts-v1.md`](adr/0001-contracts-v1.md).

## La situazione, in due righe
Mentre completavo A00, altre sessioni hanno integrato la **fase 1 del nucleo** (modello `pneuma.doc` con `Tube/Shell/Flap/Membrane`, compilatore, solver VBD, UI, PLAN v0.3). Il nucleo usa un `pneuma/contracts.py` **ridotto**. Non l'ho toccato: la candidata completa è in **`pneuma/contracts_v1.py`**, testata a parte, e per ora non è usata da nessuno.

## Cosa c'è (138 test verdi + 1 saltato per mancanza di GPU, dopo il merge)
- `contracts_v1.py`: `Design` (JSON ↔ oggetti, hash stabile, validazione strutturale), `SimModel`, `SolverBackend` (con `snapshot()`), `EnergyTerm`, `Tier`, comandi di `Session`; solo numpy.
- `errors.py` (registro dei codici, compatibile con le chiamate del nucleo), `frames.py` (funzioni aggiunte, quelle esistenti invariate).
- `FakeBackend` + suite di conformità (9 controlli, provati anche *contro* 7 backend difettosi).
- Schema JSON generato, script `tools/pneuma/*`, workflow CI (mai eseguito su GitHub), `pyproject.toml`.

## Cosa devi decidere
| # | Decisione | Mia raccomandazione |
|---|---|---|
| **0** | **Come riconciliare `contracts_v1` con il nucleo che già gira** | **Adozione graduale, senza riscrivere il modello di documento.** Prendere da v1 ciò che il nucleo non ha: `SolverBackend` con `snapshot()`, `Controls` con fusione per chiave, semantica di `step`/`mdot`, registro degli errori, schema dei comandi di `Session`, suite di conformità. **Non** sostituire `pneuma.doc` (`Tube/Shell/Flap/Membrane`): è più avanti e copre le forme libere (U9), che il mio `Rib/Panel/Seam/Weld` non esprime. Il livello `Panel/Seam` serve quando arriva il pattern 2D (A08): `Flap/Membrane` si compilano verso di esso, come il nucleo già ipotizza. |
| 1 | Approvare come "1.0" solo la parte adottata (punto 0), non l'intera candidata | sì |
| 2 | **Q1: riposo per faccia** (`face_rest2d`, `face_panel`). Il `SimModel` del nucleo ha già `face_ch/face_sign (F,2)` e `stitch_*` baricentrici, cioè una rappresentazione diversa ma equivalente nello scopo | rinviare finché A08 (pattern) non serve davvero |
| 3 | **Q5: "latest wins" per chiave** nei controlli | sì (il nucleo già lo dichiara nel docstring) |
| 4 | Formato delle patch = sottoinsieme di RFC 6902 | provvisorio: A01 può proporre altro |

## Limiti dichiarati
- La CI non è mai girata su GitHub; `bootstrap_env.sh` provato solo su un ambiente con numpy/pytest già presenti.
- `FakeBackend` è una finta (legge pressione→scala cosmetica).
- Nessun test su GPU in questo container; la conformità del solver reale è nella sezione sotto (se presente) e va ripetuta sulla tua macchina NVIDIA.
