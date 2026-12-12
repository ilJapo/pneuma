# Pneuma UI (A10)

```bash
python -m pneuma_app.ui                 # opens http://127.0.0.1:8765/ with the 3-arch U7 template
python -m pneuma_app.ui --tier interactive --device cuda:0
python -m pneuma_app.ui --backend fake  # kinematic preview, no Warp needed
pytest tests/pneuma/ui
```

The server is Python 3.11+ stdlib (three.js r171, MIT, is vendored in `static/vendor/three`).
With `numpy` + `warp-lang` installed (`--backend auto`, the default) the 3D view runs the **real
simulation core** (`pneuma`: `compile_design` + `vbd-warp`): *Inflate* = inflation in time,
*Equilibrium* = static shape at the target pressures with a progress bar. Without Warp it falls back
to the **fake** backend. Spec, workflow and open hypotheses: `docs/pneuma/ui-spec.md`.

| File | Role |
|---|---|
| `model.py` | design document, JSON commands, validation, undo/redo, templates (stand-in for A01/A09) |
| `bridge.py` | UI document -> core `pneuma.doc.Design` (airbeams -> tubes, flaps -> membranes, network) |
| `realsim.py` | worker thread: compile, inflate in time, static equilibrium with progress, frames + telemetry |
| `fakesim.py` | fake pressure dynamics + tube/flap meshes (kinematic fallback, `--backend fake`) |
| `server.py` | stdlib HTTP: `/api/state`, `/api/command`, `/api/frame` |
| `static/js/view2d.js` | Plan (authoring) and Pattern (P0 cut pieces) windows |
| `static/js/view3d.js` | three.js viewer, picking, tension/fill maps |
| `static/js/panels.js` | object browser, properties, pneumatic network, live sliders |
| `static/js/app.js` | top bar, pipeline stepper, tools, shortcuts |
