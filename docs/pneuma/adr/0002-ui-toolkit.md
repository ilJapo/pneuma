# ADR 0002 — Toolkit dell'interfaccia

**Stato:** *proposta* (bozza dal prototipo, **senza** lo spike S0 completo) · **Data:** 2026-12-08 · **Decisione utente:** D8

## Contesto
A10 chiede di scegliere il toolkit con misure su ≥ 2 candidati (web locale, Polyscope, Qt/PySide6).
Questo prototipo ne ha costruito **uno** (web locale) per avere qualcosa da provare con l'utente.

## Proposta
UI web locale: server Python **stdlib** (nessuna dipendenza) + pagina HTML/JS a moduli ES, **three.js r171**
(MIT, vendorizzato in `pneuma_app/ui/static/vendor/three/`, ~740 kB) per il 3D, **SVG** per la finestra 2D.
Nessun bundler.

## Cosa è misurato (container cloud, Chromium headless con SwiftShader, senza GPU)
| Misura | Valore | Nota |
|---|---|---|
| Righe di codice del prototipo | ~1,1k JS + ~0,2k CSS + ~1,0k Python (incl. commenti) | `wc -l` |
| Installazione | nessun `pip install`; Python 3.13 stdlib | |
| Test automatici | 25 test pytest + walkthrough U7 con Playwright | |
| Simulazione finta, 3 camere + 2 lembi (~4,8k vertici) | ~60 Hz, 8–16 ms per frame di costruzione mesh in Python puro | il thread della sim è separato dalla UI |
| Vista 3D in headless | 7–8 fps | **non significativo**: rendering software, polling e decodifica base64 inclusi |

## Cosa manca per chiudere l'ADR
- fps reali sulla macchina dell'utente (Linux + NVIDIA) con 20k vertici;
- stesso prototipo minimo in Polyscope e/o Qt per confronto;
- trasporto: polling JSON+base64 vs WebSocket binario (stima del brief: ~14 MB/s a 60 fps per 20k vertici).

## Licenze
three.js MIT (compatibile con GPL-3.0-or-later). Nessun'altra libreria di terze parti.
