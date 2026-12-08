# Pneuma UI prototype (A10 v0)

```bash
python -m pneuma_app.ui                 # opens http://127.0.0.1:8765/ with the 3-arch U7 template
python -m pneuma_app.ui --template empty --no-browser
pytest tests/pneuma/ui
```

No dependencies beyond Python 3.11+ stdlib (three.js r171, MIT, is vendored in `static/vendor/three`).
The backend is **fake** (kinematic, no physics). Spec, workflow and open hypotheses: `docs/pneuma/ui-spec.md`.

| File | Role |
|---|---|
| `model.py` | design document, JSON commands, validation, undo/redo, templates (stand-in for A01/A09) |
| `fakesim.py` | fake pressure dynamics + tube/flap meshes, frames with C6 telemetry (stand-in for A00/A02) |
| `server.py` | stdlib HTTP: `/api/state`, `/api/command`, `/api/frame` |
| `static/js/view2d.js` | Plan (authoring) and Pattern (P0 cut pieces) windows |
| `static/js/view3d.js` | three.js viewer, picking, tension/fill maps |
| `static/js/panels.js` | object browser, properties, pneumatic network, live sliders |
| `static/js/app.js` | top bar, pipeline stepper, tools, shortcuts |
