"""CLI: python -m pneuma {demo,run,bench,doctor}."""
from __future__ import annotations

import argparse
import csv
import json
import logging
import os
import sys
import time

import numpy as np


def _backend(model, tier, device):
    from .contracts import TIERS, SolverConfig
    from .solver.vbd import VbdBackend
    return VbdBackend(model, SolverConfig(device=device, tier=TIERS[tier]))


def cmd_run(design, args, name):
    from .mesh import compile_design
    from .render import render_png, write_obj
    model = compile_design(design, args.tier)
    print(f"[pneuma] {name}: {model.n_vertices} vertices, {model.n_faces} faces, "
          f"{len(model.chamber_names)} chambers, {len(model.stitch_idx)} stitches", flush=True)
    b = _backend(model, args.tier, args.device)
    print(f"[pneuma] device={b.device} tier={args.tier}", flush=True)
    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, "design.json"), "w") as f:
        f.write(design.to_json())
    fps = 60
    n_frames = int(args.seconds * fps)
    snaps = set(np.linspace(0, n_frames - 1, args.snapshots).astype(int)) if args.snapshots else set()
    tel = open(os.path.join(args.out, "telemetry.csv"), "w", newline="")
    wr = csv.writer(tel)
    wr.writerow(["t", "wall_ms"] + [f"{c}.p_gauge" for c in model.chamber_names] + [f"{c}.V" for c in model.chamber_names])
    wall = []
    for fr in range(n_frames):
        st = b.step(1 / fps)
        wall.append(st.wall_ms)
        r = b.read()
        wr.writerow([f"{st.sim_time:.4f}", f"{st.wall_ms:.2f}"] + [f"{v:.2f}" for v in r.chambers[:, 0]]
                    + [f"{v:.6e}" for v in r.chambers[:, 1]])
        if args.obj_every and fr % args.obj_every == 0:
            write_obj(model, r.positions, os.path.join(args.out, f"frame_{fr:05d}.obj"))
        if fr in snaps:
            ps = ", ".join(f"{c}={p:.0f} Pa" for c, p in zip(model.chamber_names, r.chambers[:, 0]))
            render_png(model, r.positions, r.face_tension[:, 0], os.path.join(args.out, f"snap_{fr:05d}.png"),
                       title=f"t={st.sim_time:.2f}s  {ps}", vmax=args.vmax)
            print(f"[pneuma] t={st.sim_time:5.2f}s  {ps}  ({np.mean(wall[-30:]):.1f} ms/frame)", flush=True)
    tel.close()
    print(f"[pneuma] mean {np.mean(wall[1:]):.1f} ms per 1/60 s frame -> {1000 / np.mean(wall[1:]):.1f} fps "
          f"(real time needs <= 16.7 ms). Output in {args.out}")


def cmd_bench(args):
    from .demos import arch_shelter
    from .mesh import compile_design
    rows = []
    for tier in args.tiers.split(","):
        for n in (1, 3, 6):
            model = compile_design(arch_shelter(n_arches=n), tier)
            b = _backend(model, tier, args.device)
            b.step(1 / 60)  # JIT / warm-up
            t = time.perf_counter()
            k = 0
            while time.perf_counter() - t < args.seconds:
                b.step(1 / 60)
                k += 1
            ms = (time.perf_counter() - t) * 1e3 / k
            tr = b.cfg.tier
            sweeps = tr.substeps * tr.iterations
            rows.append(dict(tier=tier, arches=n, vertices=model.n_vertices, device=b.device, ms_per_frame=round(ms, 2),
                             fps=round(1000 / ms, 1), us_per_vertex_sweep=round(ms * 1e3 / sweeps / model.n_vertices, 3)))
            print(json.dumps(rows[-1]), flush=True)
    return rows


def cmd_doctor():
    import platform
    print("python", platform.python_version(), platform.system(), platform.machine())
    print("numpy", np.__version__)
    try:
        import warp as wp
        wp.init()
        print("warp", wp.__version__, "cuda available:", wp.is_cuda_available(),
              [str(d) for d in wp.get_devices()])
    except Exception as exc:  # pragma: no cover
        print("warp: NOT available:", exc)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m pneuma")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("demo", "run"):
        p = sub.add_parser(name)
        if name == "run":
            p.add_argument("design", help="design JSON file")
        else:
            p.add_argument("--scene", default="arches", choices=["arches", "pavilion"],
                           help="arches: 3 air beams + flaps; pavilion: free-form torus ring + variable-radius arch + sails")
            p.add_argument("--arches", type=int, default=3)
        p.add_argument("--tier", default="draft", choices=["draft", "interactive", "reference"])
        p.add_argument("--device", default="auto")
        p.add_argument("--seconds", type=float, default=6.0)
        p.add_argument("--out", default="build/pneuma_demo")
        p.add_argument("--snapshots", type=int, default=6)
        p.add_argument("--obj-every", type=int, default=0, help="write an OBJ every N frames (0 = off)")
        p.add_argument("--vmax", type=float, default=None)
    pb = sub.add_parser("bench")
    pb.add_argument("--tiers", default="draft,interactive")
    pb.add_argument("--device", default="auto")
    pb.add_argument("--seconds", type=float, default=3.0)
    sub.add_parser("doctor")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.WARNING)
    if args.cmd == "demo":
        from .demos import arch_shelter, freeform_pavilion
        if args.scene == "pavilion":
            cmd_run(freeform_pavilion(), args, "free-form pavilion")
        else:
            cmd_run(arch_shelter(n_arches=args.arches), args, f"arch shelter x{args.arches}")
    elif args.cmd == "run":
        from .doc import Design
        with open(args.design) as f:
            cmd_run(Design.from_json(f.read()), args, args.design)
    elif args.cmd == "bench":
        cmd_bench(args)
    else:
        cmd_doctor()
    return 0


if __name__ == "__main__":
    sys.exit(main())
