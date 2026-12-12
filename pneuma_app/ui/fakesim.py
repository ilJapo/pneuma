"""Fake simulation used by the UI prototype.

HYPOTHESIS (H5): the A00 ``FakeBackend`` and the A02 compiler do not exist yet.
This module plays both roles *kinematically*: it builds a tube mesh per airbeam
and a ruled-surface mesh per flap, and animates inflation with a first-order
pressure model. **No physics**: shapes and tensions are illustrative only.
The only closed-form value used is the thin-wall cylinder hoop tension
``T = p r`` (PLAN §3.2), and only to colour the stress map.

Frame layout follows the spirit of C4/A09 ``Frame``: flat float32 positions,
per-vertex scalar (tension, N/m), telemetry dict with C6 names.
"""
from __future__ import annotations

import base64
import math
import threading
import time
from array import array
from typing import Any

from .model import CommandStore, polyline_length

RING_SEGMENTS = 16          # Draft tier, PLAN §4.6 says 8; 16 looks nicer and is still tiny
RING_SPACING = 0.06         # m between rings along a spine
FLAP_ROWS = 10              # across the flap
P_ATM = 101325.0


def _sub(a, b): return (a[0] - b[0], a[1] - b[1], a[2] - b[2])
def _add(a, b): return (a[0] + b[0], a[1] + b[1], a[2] + b[2])
def _mul(a, s): return (a[0] * s, a[1] * s, a[2] * s)
def _cross(a, b): return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _norm(a):
    n = math.sqrt(a[0] ** 2 + a[1] ** 2 + a[2] ** 2) or 1.0
    return (a[0] / n, a[1] / n, a[2] / n)


def resample(spine: list[list[float]], n: int) -> list[tuple[float, float, float]]:
    """Resample a polyline at ``n`` points equally spaced in arc length."""
    seg = [math.dist(spine[i], spine[i + 1]) for i in range(len(spine) - 1)]
    total = sum(seg) or 1e-9
    out, i, acc = [], 0, 0.0
    for k in range(n):
        s = total * k / (n - 1)
        while i < len(seg) - 1 and acc + seg[i] < s:
            acc += seg[i]
            i += 1
        t = 0.0 if seg[i] == 0 else min(1.0, max(0.0, (s - acc) / seg[i]))
        a, b = spine[i], spine[i + 1]
        out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t))
    return out


def resample_r(spine: list[list[float]], radius: list[float], n: int):
    """Resample spine points and the radius attached to them at equal arc length."""
    pts4 = [list(p) + [r] for p, r in zip(spine, radius)]
    seg = [math.dist(pts4[i][:3], pts4[i + 1][:3]) for i in range(len(pts4) - 1)]
    total = sum(seg) or 1e-9
    out, i, acc = [], 0, 0.0
    for k in range(n):
        s = total * k / (n - 1)
        while i < len(seg) - 1 and acc + seg[i] < s:
            acc += seg[i]
            i += 1
        t = 0.0 if seg[i] == 0 else min(1.0, max(0.0, (s - acc) / seg[i]))
        out.append([a + (b - a) * t for a, b in zip(pts4[i], pts4[i + 1])])
    return [tuple(p[:3]) for p in out], [p[3] for p in out]


def section_exponent(shape: str, corner: float) -> float:
    """Superellipse exponent: 2 = ellipse; larger = boxier (pillow, rounded rectangle)."""
    if shape == "pillow":
        return 3.0
    if shape == "rounded_rect":
        return 2.5 + 10.0 * (1.0 - min(1.0, max(0.0, corner)))
    return 2.0


def section_point(th: float, a: float, b: float, n: float, roll: float = 0.0) -> tuple[float, float]:
    c, s = math.cos(th), math.sin(th)
    u = a * math.copysign(abs(c) ** (2.0 / n), c)
    v = b * math.copysign(abs(s) ** (2.0 / n), s)
    if roll:
        cr, sr = math.cos(roll), math.sin(roll)
        u, v = u * cr - v * sr, u * sr + v * cr
    return u, v


def _at(rings: list, u: float):
    """Interpolate (centre, a, b) along a ring list at parameter u in [0, 1]."""
    m = len(rings) - 1
    x = min(max(u, 0.0), 1.0) * m
    k = min(m - 1, int(x))
    f = x - k
    (c0, a0, b0), (c1, a1, b1) = rings[k], rings[k + 1]
    return ((c0[0] + (c1[0] - c0[0]) * f, c0[1] + (c1[1] - c0[1]) * f, c0[2] + (c1[2] - c0[2]) * f),
            a0 + (a1 - a0) * f, b0 + (b1 - b0) * f)


def _smooth(x: float) -> float:
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


class FakeSim:
    """Owns the per-chamber pressure state and turns the design into a mesh frame."""

    def __init__(self, store: CommandStore):
        self.store = store
        self.lock = threading.RLock()
        self.running = False
        self.t = 0.0
        self.p: dict[str, float] = {}          # gauge pressure per chamber, Pa
        self.topology_rev = -1
        self._topo: dict[str, Any] = {}
        self._frame: dict[str, Any] = {}
        self._fps = 0.0
        self._ms = 0.0
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    # -- lifecycle -------------------------------------------------------------
    def start_thread(self, hz: float = 60.0) -> None:
        def loop():
            period = 1.0 / hz
            last = time.perf_counter()
            while not self._stop.is_set():
                t0 = time.perf_counter()
                self.tick(period)
                dt = time.perf_counter() - t0
                self._ms = dt * 1000.0
                now = time.perf_counter()
                self._fps = 0.9 * self._fps + 0.1 * (1.0 / max(1e-6, now - last))
                last = now
                time.sleep(max(0.0, period - (time.perf_counter() - t0)))
        self._thread = threading.Thread(target=loop, name="pneuma-fakesim", daemon=True)
        self._thread.start()

    def stop_thread(self) -> None:
        self._stop.set()

    def action(self, what: str, **_kw) -> dict[str, Any]:
        with self.lock:
            if what == "run":
                self.running = True
            elif what == "pause":
                self.running = False
            elif what == "reset":
                self.running = False
                self.t = 0.0
                self.p = {}
            elif what == "step":
                self.running = False
                self._integrate(1.0 / 60.0)
            elif what == "tier":
                pass                      # quality tiers only matter for the real solver
            elif what == "inflate_all":
                for cid, ch in self.store.design["chambers"].items():
                    self.p[cid] = self._target(cid, ch)
            else:
                raise ValueError(f"unknown sim action {what!r}")
            return {"running": self.running, "t": self.t}

    # -- model -----------------------------------------------------------------
    def _target(self, cid: str, ch: dict[str, Any]) -> float:
        return float(self.store.controls.get(f"chamber.{cid}.target", ch.get("ui", {}).get("target", 3000.0)))

    def _integrate(self, dt: float) -> None:
        d = self.store.design
        ctl = self.store.controls
        for cid in list(self.p):
            if cid not in d["chambers"]:
                del self.p[cid]
        dp = {cid: 0.0 for cid in d["chambers"]}
        for pump in d["pumps"].values():
            cid = pump["chamber_id"]
            if cid not in dp:
                continue
            tgt = self._target(cid, d["chambers"][cid])
            rate = float(ctl.get(f"chamber.{cid}.pump", 1.0))
            # first-order regulator towards the target (tau ~ 1.5 s): fake dynamics
            dp[cid] += rate * (tgt - self.p.get(cid, 0.0)) / 1.5
        for vid, v in d["valves"].items():
            a, b = v["a"], v["b"]
            pa = 0.0 if a == "atm" else self.p.get(a, 0.0)
            pb = 0.0 if b == "atm" else self.p.get(b, 0.0)
            if v["kind"] == "check" and pa < pb:
                continue
            k = float(ctl.get(f"valve.{vid}.open", 1.0)) * v["a_eff"] / 5e-5 * 0.8
            q = k * (pa - pb)
            if a in dp:
                dp[a] -= q
            if b in dp:
                dp[b] += q
        for lid, lk in d["leaks"].items():
            if lk["chamber_id"] in dp:
                dp[lk["chamber_id"]] -= float(ctl.get(f"leak.{lid}.open", 1.0)) * self.p.get(lk["chamber_id"], 0.0) * 0.2
        for cid, v in dp.items():
            self.p[cid] = max(0.0, self.p.get(cid, 0.0) + v * dt)
        self.t += dt

    def _fill(self, cid: str) -> float:
        """0 = flat, 1 = fully inflated (relative to the chamber's own target)."""
        ch = self.store.design["chambers"].get(cid)
        if ch is None:
            return 0.0
        return min(1.0, self.p.get(cid, 0.0) / max(1.0, self._target(cid, ch)))

    # -- geometry --------------------------------------------------------------
    def tick(self, dt: float) -> None:
        with self.lock:
            if self.running:
                self._integrate(dt)
            self._frame = self._build()

    def _build(self) -> dict[str, Any]:
        d = self.store.design
        pos = array("f")
        val = array("f")
        idx = array("I")
        ent: list[str] = []
        ent_of_vertex = array("H")
        centers: dict[str, tuple[list, float, float]] = {}  # rib -> (centres, r_eff, fill)

        for rid, rib in d["ribs"].items():
            sec = rib.get("section") or {"shape": "circle", "aspect": 1.0, "roll": 0.0, "corner": 0.35}
            shape = sec.get("shape", "circle")
            aspect = 1.0 if shape == "circle" else float(sec.get("aspect", 1.0))
            roll = float(sec.get("roll", 0.0))
            expo = section_exponent(shape, float(sec.get("corner", 0.35)))
            L = polyline_length(rib["spine"])
            n = max(8, min(160, int(L / RING_SPACING) + 1))
            base, rs = resample_r(rib["spine"], rib["radius"], n)
            fill = self._fill(rib["chamber_id"])
            s = _smooth(fill ** 0.5)
            grow = 0.3 + 0.7 * s
            squash = 0.35 + 0.65 * s          # deflated tubes lie flat
            # Deflated beams collapse onto the ground; arches rise while filling.
            cs = [(c[0], c[1], r * grow * squash + (c[2] - r) * s) for c, r in zip(base, rs)]
            rings = []                         # (centre, half-width a, half-height b) per ring
            p = self.p.get(rib["chamber_id"], 0.0)
            ei = len(ent)
            ent.append(f"ribs/{rid}")
            v0 = len(pos) // 3
            for k, c in enumerate(cs):
                t = _norm(_sub(cs[min(k + 1, n - 1)], cs[max(k - 1, 0)]))
                up = (0.0, 0.0, 1.0) if abs(t[2]) < 0.95 else (1.0, 0.0, 0.0)
                nrm = _norm(_cross(up, t))      # horizontal, across the beam
                bin_ = _cross(t, nrm)           # roughly up
                a = rs[k] * grow * aspect
                b = rs[k] * grow * squash
                rings.append((c, a, b))
                tension = p * rs[k] * max(1.0, aspect) ** 0.5  # T = p r (PLAN 3.2); flattening raises it (illustrative)
                for j in range(RING_SEGMENTS):
                    th = 2 * math.pi * j / RING_SEGMENTS
                    wob = 1.0 + (1.0 - s) * 0.18 * math.sin(3 * th + 0.7 * k)  # floppy when deflated
                    u, v = section_point(th, a * wob, b * wob, expo, roll)
                    pos.extend(_add(c, _add(_mul(nrm, u), _mul(bin_, v))))
                    val.append(tension)
                    ent_of_vertex.append(ei)
            centers[rid] = (rings, fill)
            for k in range(n - 1):
                for j in range(RING_SEGMENTS):
                    a_ = v0 + k * RING_SEGMENTS + j
                    b_ = v0 + k * RING_SEGMENTS + (j + 1) % RING_SEGMENTS
                    idx.extend((a_, a_ + RING_SEGMENTS, b_, b_, a_ + RING_SEGMENTS, b_ + RING_SEGMENTS))
            if rib.get("caps", "dome") != "none":
                for end, k in ((0, 0), (1, n - 1)):
                    t = _norm(_sub(cs[min(k + 1, n - 1)], cs[max(k - 1, 0)]))
                    depth = 0.8 if rib.get("caps", "dome") == "dome" else 0.02
                    pole = _add(cs[k], _mul(t, (rs[k] * grow * depth) * (1 if end else -1)))
                    pi_ = len(pos) // 3
                    pos.extend(pole)
                    val.append(p * rs[k] * 0.5)  # sphere cap T = p r / 2
                    ent_of_vertex.append(ei)
                    for j in range(RING_SEGMENTS):
                        a_ = v0 + k * RING_SEGMENTS + j
                        b_ = v0 + k * RING_SEGMENTS + (j + 1) % RING_SEGMENTS
                        idx.extend((pi_, b_, a_) if end else (pi_, a_, b_))

        for fid, fl in d["flaps"].items():
            ca = centers.get(fl["a"]["rib"])
            cb = centers.get(fl["b"]["rib"])
            if ca is None or cb is None:
                continue
            ei = len(ent)
            ent.append(f"flaps/{fid}")
            att = fl.get("attach", {"mode": "continuous", "count": 5})
            fe = fl.get("free_edge", {"shape": "straight", "depth": 0.0})
            sa, sb = float(fl["a"].get("side", 0.0)), float(fl["b"].get("side", 0.0))
            span_len = 0.5 * ((fl["a"]["span"][1] - fl["a"]["span"][0]) * len(ca[0]) +
                              (fl["b"]["span"][1] - fl["b"]["span"][0]) * len(cb[0])) * RING_SPACING
            cols = max(12, min(90, int(span_len / 0.04) + 2))
            fill = min(ca[1], cb[1])
            stiff = float(self.store.controls.get(f"fabric.{fl['fabric_id']}.stiff", 1.0))
            taut = _smooth(fill) * min(1.0, 0.6 + 0.4 * stiff)
            p_avg = 0.5 * (self.p.get(d["ribs"][fl["a"]["rib"]]["chamber_id"], 0.0) +
                           self.p.get(d["ribs"][fl["b"]["rib"]]["chamber_id"], 0.0))
            r_avg = 0.5 * (d["ribs"][fl["a"]["rib"]]["radius"][0] + d["ribs"][fl["b"]["rib"]]["radius"][0])
            pointed = att.get("mode") == "points"
            count = max(2, int(att.get("count", 5)))
            v0 = len(pos) // 3
            for r in range(FLAP_ROWS + 1):
                v = r / FLAP_ROWS
                for i in range(cols):
                    w = i / (cols - 1)
                    if fe.get("shape") == "scallop":
                        # free ends cut as an inward arc: shrink the span in the middle rows
                        shrink = min(0.3, float(fe.get("depth", 0.15)) * 0.6) * math.sin(math.pi * v)
                        w = shrink + w * (1 - 2 * shrink)
                    ua = fl["a"]["span"][0] + w * (fl["a"]["span"][1] - fl["a"]["span"][0])
                    ub = fl["b"]["span"][0] + w * (fl["b"]["span"][1] - fl["b"]["span"][0])
                    (cA, aA, bA), (cB, aB, bB) = _at(ca[0], ua), _at(cb[0], ub)
                    hd = _norm((cB[0] - cA[0], cB[1] - cA[1], 0.0))
                    pa = _add(cA, _add(_mul(hd, aA * math.cos(sa)), (0.0, 0.0, bA * math.sin(sa))))
                    pb = _add(cB, _add(_mul(hd, -aB * math.cos(sb)), (0.0, 0.0, bB * math.sin(sb))))
                    width = math.dist(pa, pb)
                    g = abs(math.sin(math.pi * w * (count - 1))) if pointed else 0.0  # 0 at the tacks
                    if pointed:
                        # between tacks the edge is free: it pulls in and droops
                        pull = (0.10 + 0.10 * (1 - taut)) * g
                        pa, pb = _add(pa, _mul(_sub(pb, pa), pull)), _add(pb, _mul(_sub(pa, pb), pull))
                        pa = (pa[0], pa[1], pa[2] - 0.05 * width * g)
                        pb = (pb[0], pb[1], pb[2] - 0.05 * width * g)
                    sag = width * (0.04 + 0.25 * (1.0 - taut) + 0.6 * max(0.0, fl["ease"]))
                    q = _add(_mul(pa, 1 - v), _mul(pb, v))
                    q = (q[0], q[1], max(0.002, q[2] - sag * math.sin(math.pi * v)))
                    pos.extend(q)
                    # ILLUSTRATIVE flap tension (not physics; A11 will provide real maps):
                    # share of the neighbours' hoop tension, concentrated at the tacks.
                    conc = (1.0 + 1.5 * (1 - g) * (1 - math.sin(math.pi * v))) if pointed else 1.0
                    val.append(p_avg * r_avg * taut * conc * (0.5 + 0.5 * math.sin(math.pi * v)) /
                               (1.0 + 20 * max(0.0, fl["ease"])))
                    ent_of_vertex.append(ei)
            for r in range(FLAP_ROWS):
                for i in range(cols - 1):
                    a_ = v0 + r * cols + i
                    b_ = a_ + cols
                    idx.extend((a_, b_, a_ + 1, a_ + 1, b_, b_ + 1))
        tel: dict[str, float] = {"sim.t": self.t, "sim.fps": self._fps, "sim.ms": self._ms,
                                 "sim.run": 1.0 if self.running else 0.0}
        for cid in d["chambers"]:
            p = self.p.get(cid, 0.0)
            tel[f"chamber.{cid}.p"] = p
            vol = 0.0
            for rid, rib in d["ribs"].items():
                if rib["chamber_id"] == cid and rid in centers:
                    rings = centers[rid][0]
                    for k in range(len(rings) - 1):
                        (c0, a0, b0), (c1, a1, b1) = rings[k], rings[k + 1]
                        vol += math.pi * 0.25 * (a0 + a1) * (b0 + b1) * math.dist(c0, c1)
            tel[f"chamber.{cid}.V"] = vol
            tel[f"chamber.{cid}.fill"] = self._fill(cid)
        maxv = max(val) if len(val) else 0.0
        tel["sim.maxtension"] = maxv
        return {
            "rev": self.store.rev,
            "nverts": len(pos) // 3,
            "positions": base64.b64encode(pos.tobytes()).decode(),
            "values": base64.b64encode(val.tobytes()).decode(),
            "indices": base64.b64encode(idx.tobytes()).decode(),
            "entity_of_vertex": base64.b64encode(ent_of_vertex.tobytes()).decode(),
            "entities": ent,
            "telemetry": tel,
            "fake": True,
            "status": {"backend": "fake", "phase": "running" if self.running else "paused", "progress": None,
                       "message": "kinematic stand-in: shapes and tensions are illustrative"},
        }

    def latest(self) -> dict[str, Any]:
        """Last complete frame ('latest wins'); never blocks on the integrator for long."""
        with self.lock:
            if not self._frame or self._frame["rev"] != self.store.rev:
                self._frame = self._build()
            return self._frame
