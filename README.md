# Pneuma — design and simulation of inflatable structures

Pneuma is a standalone application (Python + [NVIDIA Warp](https://github.com/NVIDIA/warp),
CPU or CUDA) for **designing, inflating and simulating** complex inflatable structures:
networks of air chambers and inflatable beams joined by flaps of tensioned fabric.

The goal is interactive design with credible shape and tension, not structural
certification. The workflow is borrowed from textile and membrane software:

**Design → Inflate → Analyze → Pattern → Export**

- **Chambers with real gas:** each chamber has a volume, a pressure and a gas law
  (isothermal or polytropic), and chambers can be linked by orifices, valves and pumps
  for sequential inflation.
- **Orthotropic fabric:** warp/weft/shear stiffness, bending, stretch limits and
  pre-tension, with fabric presets.
- **Flaps and seams:** fabric panels sewn between chambers, with tension maps.
- **Wind (planned):** boundary-only aerodynamic models, with no volumetric air grid.
- **Pattern export (planned):** flattened 2D cutting patterns at 1:1 scale.

## Status

Early development. The full plan (in Italian) is in [`docs/pneuma/PLAN.md`](docs/pneuma/PLAN.md),
with the shared contracts in [`docs/pneuma/CONTRACTS.md`](docs/pneuma/CONTRACTS.md),
the research notes in [`docs/pneuma/RESEARCH.md`](docs/pneuma/RESEARCH.md) and one brief
per work package in [`docs/pneuma/agents/`](docs/pneuma/agents/).

| Part | Where | State |
|---|---|---|
| Simulation core (design document, meshing, gas, energies, VBD solver in Warp) | `pneuma/` | phase 1 in progress |
| Desktop UI (pattern 2D ↔ 3D, chambers and fabric panels, tension maps) | `pneuma_app/` | prototype in progress |
| Blender front-end | — | optional, postponed until after milestone M3 |

## Requirements

- Linux (primary target) with Python 3.11+.
- An NVIDIA GPU with CUDA 12 for interactive speed; the CPU backend works everywhere
  but is slower.

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install warp-lang scipy
```

## License

Planned: GPL-3.0-or-later (see `docs/pneuma/RESEARCH.md` §9). A `LICENSE` file has not been added yet.
