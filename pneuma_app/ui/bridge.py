"""UI document (``model.py`` dicts) -> simulation core ``pneuma.doc.Design``.

This replaces hypotheses H1/H2/H5 for the solver path: the UI keeps its own authoring document
(control points, arch height, flaps with spans/sides, chamber targets) and every time the solver
needs it the document is translated into the core format.

Mapping (see docs/pneuma/ui-spec.md §8):
- fabric           -> ``Fabric`` (k_warp/k_weft/k_shear/density/buckling_ratio, bend = mean of the 3 bends)
- rib (airbeam)    -> ``Tube`` with the sampled spine, radius per sample and the section aspect.
                      UI: radius = half-height, half-width = radius * aspect; core: ``radius`` along the
                      horizontal frame axis, ``aspect`` = height / width.
                      Pillow / rounded-rectangle sections and roll are approximated by an ellipse (W-SIM-0002).
- chamber          -> ``Chamber`` (initial gauge pressure: ``gas.p_gauge_init``, at least ``P_INIT_MIN``)
- pump             -> ``Pump`` whose ``p_max`` is the chamber target (``chamber.<id>.target`` control or ``ui.target``)
- valve a<->b      -> ``Valve`` (relief -> check); a valve to "atm" -> ``Leak`` on the chamber
- leak             -> ``Leak``
- flap             -> ``Membrane`` between two curves computed on the two tubes (span, seam angle "side"),
                      sewn continuously or only at ``attach.count`` points. Pre-tension (N/m) becomes a
                      negative ease (pre-strain = T / k_weft). Scalloped free edges are not simulated (W-SIM-0003).
- anchors          -> automatic: the ends of an arched airbeam that touch the ground are pinned
                      (as in the core's arch demo). Tubes lying on the ground are held by friction only.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from pneuma.doc import Anchor, Chamber, Design, Fabric, Leak, Membrane, Pump, Tube, Valve

P_INIT_MIN = 100.0      # Pa gauge: a completely slack chamber at t=0 makes the first frames needlessly violent
GROUND_LIFT = 0.04      # x radius: lift tubes whose surface would start below the ground
FOOT_TOL = 0.35         # x radius: an end this close to the ground counts as a foot


@dataclass
class Translation:
    design: Design
    targets: dict[str, float]                       # chamber id -> target gauge pressure [Pa]
    notes: list[dict[str, Any]] = field(default_factory=list)   # W-SIM issues (approximations)


def _note(out: list, code: str, msg: str, ref: str) -> None:
    out.append({"code": code, "severity": "warning", "message": msg, "refs": [ref]})


def chamber_target(ui: dict[str, Any], controls: dict[str, float], cid: str) -> float:
    ch = ui["chambers"][cid]
    return float(controls.get(f"chamber.{cid}.target", ch.get("ui", {}).get("target", 3000.0)))


def _fabric(fid: str, f: dict[str, Any]) -> Fabric:
    bends = [float(f.get(k, 1e-4)) for k in ("bend_warp", "bend_weft", "bend_bias")]
    return Fabric(fid, k_warp=float(f.get("k_warp", 2e4)), k_weft=float(f.get("k_weft", 2e4)),
                  k_shear=float(f.get("k_shear", 1e4)), bend=float(np.mean(bends)),
                  density=float(f.get("density", 0.15)), buckling_ratio=float(f.get("buckling_ratio", 0.1)),
                  source=str(f.get("source", "TODO(source)")))


def _section(rib: dict[str, Any]) -> tuple[float, str]:
    sec = rib.get("section") or {}
    shape = sec.get("shape", "circle")
    aspect = 1.0 if shape == "circle" else float(sec.get("aspect", 1.0))
    return aspect, shape


def _rib_geometry(rib: dict[str, Any]) -> tuple[np.ndarray, np.ndarray, float]:
    """Spine (n,3), half-height per sample (n,), lift applied [m]."""
    spine = np.asarray(rib["spine"], np.float64)
    rad = np.asarray(rib["radius"], np.float64)
    if len(rad) != len(spine):
        rad = np.resize(rad, len(spine))
    # drop repeated points (zero-length segments break the frames)
    keep = np.concatenate([[True], np.linalg.norm(np.diff(spine, axis=0), axis=1) > 1e-6])
    spine, rad = spine[keep], rad[keep]
    low = float(np.min(spine[:, 2] - rad))
    lift = max(0.0, GROUND_LIFT * float(rad.max()) - low)
    spine = spine.copy()
    spine[:, 2] += lift
    return spine, rad, lift


def _frame_at(spine: np.ndarray, s: np.ndarray, u: float):
    """Centre and unit tangent at arc-length fraction u."""
    L = s[-1]
    x = min(max(u, 0.0), 1.0) * L
    c = np.array([np.interp(x, s, spine[:, d]) for d in range(3)])
    i = int(np.clip(np.searchsorted(s, x) - 1, 0, len(spine) - 2))
    t = spine[i + 1] - spine[i]
    return c, t / max(np.linalg.norm(t), 1e-12), i


def _seam_curve(geo: dict[str, Any], other_mid: np.ndarray, span, side: float, n: int = 24) -> list[list[float]]:
    """Points on the surface of a tube along ``span`` at the angle ``side`` (0 = facing the other tube,
    +pi/2 = on top), same convention as the UI (fakesim)."""
    spine, rad, s, aspect = geo["spine"], geo["rad"], geo["s"], geo["aspect"]
    pts = []
    for u in np.linspace(span[0], span[1], n):
        c, t, _ = _frame_at(spine, s, u)
        r = float(np.interp(u * s[-1], s, rad))
        d = other_mid - c
        d = d - t * np.dot(d, t)
        d[2] = 0.0 if abs(t[2]) < 0.95 else d[2]   # "facing" is measured horizontally, like the UI
        if np.linalg.norm(d) < 1e-9:
            d = np.cross([0.0, 0.0, 1.0], t)
        hd = d / np.linalg.norm(d)
        upn = np.cross(t, hd)
        upn = upn if upn[2] >= 0 else -upn          # unit, perpendicular to t and hd, pointing up
        p = c + hd * (r * aspect) * math.cos(side) + upn * r * math.sin(side)
        pts.append(p.tolist())
    return pts


def to_core(ui: dict[str, Any], controls: dict[str, float] | None = None) -> Translation:
    controls = controls or {}
    d = Design()
    notes: list[dict[str, Any]] = []
    sc = ui.get("scenario", {})
    d.scenario.gravity = tuple(float(g) for g in sc.get("gravity", (0.0, 0.0, -9.81)))
    d.scenario.atmosphere = float(sc.get("atmosphere", 101325.0))
    d.scenario.ground = True
    d.scenario.ground_z = 0.0

    used_fabrics = {r["fabric_id"] for r in ui["ribs"].values()} | {f["fabric_id"] for f in ui["flaps"].values()}
    for fid in used_fabrics:
        if fid in ui["fabrics"]:
            d.add(_fabric(fid, ui["fabrics"][fid]))

    targets: dict[str, float] = {}
    enclosed = {r["chamber_id"] for r in ui["ribs"].values()}
    for cid, ch in ui["chambers"].items():
        if cid not in enclosed:
            continue
        gas = ch.get("gas", {})
        d.add(Chamber(cid, p_gauge_init=max(P_INIT_MIN, float(gas.get("p_gauge_init", 0.0))),
                      T_K=float(gas.get("T_K", 293.15))))
        targets[cid] = chamber_target(ui, controls, cid)
        if gas.get("model", "isothermal") != "isothermal":
            _note(notes, "W-SIM-0001", f"Chamber {cid}: only the isothermal gas model is simulated", f"chambers/{cid}")

    geos: dict[str, dict[str, Any]] = {}
    for rid, rib in ui["ribs"].items():
        if rib["chamber_id"] not in d.chambers or rib["fabric_id"] not in d.fabrics:
            continue
        spine, rad, lift = _rib_geometry(rib)
        if len(spine) < 2:
            continue
        aspect, shape = _section(rib)
        if shape in ("pillow", "rounded_rect") or abs(float((rib.get("section") or {}).get("roll", 0.0))) > 1e-6:
            _note(notes, "W-SIM-0002", f"Airbeam {rid}: the solver uses an elliptic section (pillow / rounded "
                  "corners and roll are not simulated yet)", f"ribs/{rid}")
        caps = rib.get("caps", "dome")
        d.add(Tube(rid, rib["fabric_id"], rib["chamber_id"], spine=spine.tolist(),
                   radius=(rad * aspect).tolist(), aspect=1.0 / aspect,
                   caps="flat" if caps == "flat" else "dome"))
        s = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(spine, axis=0), axis=1))])
        geos[rid] = dict(spine=spine, rad=rad, s=s, aspect=aspect, lift=lift)
        # feet: pin the ends of an arch that stand on the ground
        rise = float(np.max(spine[:, 2] - rad) - min(spine[0, 2] - rad[0], spine[-1, 2] - rad[-1]))
        if rise > 2.0 * float(rad.max()):
            for end, i in (("start", 0), ("end", -1)):
                if spine[i, 2] - rad[i] < FOOT_TOL * rad[i] + lift:
                    d.add(Anchor(f"{rid}__foot_{end}", rid, end))

    for fid, fl in ui["flaps"].items():
        ra, rb = fl["a"]["rib"], fl["b"]["rib"]
        if ra not in geos or rb not in geos or ra == rb or fl["fabric_id"] not in d.fabrics:
            continue
        ga, gb = geos[ra], geos[rb]
        mid_a = _frame_at(ga["spine"], ga["s"], 0.5 * sum(fl["a"]["span"]))[0]
        mid_b = _frame_at(gb["spine"], gb["s"], 0.5 * sum(fl["b"]["span"]))[0]
        ca = _seam_curve(ga, mid_b, fl["a"]["span"], float(fl["a"].get("side", 0.0)))
        cb = _seam_curve(gb, mid_a, fl["b"]["span"], float(fl["b"].get("side", 0.0)))
        att = fl.get("attach") or {}
        if att.get("mode") == "points":
            k = max(2, int(att.get("count", 5)))
            spec: str | list = [i / (k - 1) for i in range(k)]
        else:
            spec = "continuous"
        k_weft = d.fabrics[fl["fabric_id"]].k_weft
        ease = float(fl.get("ease", 0.0)) - float(fl.get("pretension", 0.0)) / max(k_weft, 1.0)
        d.add(Membrane(fid, fl["fabric_id"], ra, ca, rb, cb, attach_a=spec, attach_b=spec, ease=ease))
        if (fl.get("free_edge") or {}).get("shape") == "scallop":
            _note(notes, "W-SIM-0003", f"Flap {fid}: scalloped free edges are drawn in the pattern but "
                  "simulated as straight", f"flaps/{fid}")

    for pid, p in ui["pumps"].items():
        cid = p["chamber_id"]
        if cid in d.chambers:
            d.add(Pump(pid, cid, flow=None if p.get("flow") is None else float(p["flow"]), p_max=targets[cid]))
    for vid, v in ui["valves"].items():
        a, b = v["a"], v["b"]
        a_eff = float(v.get("a_eff", 5e-5))
        if a == "atm" or b == "atm":
            c = b if a == "atm" else a
            if c in d.chambers:
                d.add(Leak(vid, c, a_eff=a_eff))
            continue
        if a in d.chambers and b in d.chambers:
            kind = "open" if v.get("kind", "open") == "open" else "check"
            d.add(Valve(vid, a, b, a_eff=a_eff, kind=kind, p_crack=float(v.get("p_crack", 0.0))))
    for lid, lk in ui.get("leaks", {}).items():
        c = lk.get("chamber_id")
        if c in d.chambers:
            d.add(Leak(lid, c, a_eff=float(lk.get("a_eff", 1e-6))))
    return Translation(d, targets, notes)
