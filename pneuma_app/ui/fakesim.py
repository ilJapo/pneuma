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

    def action(self, what: str) -> dict[str, Any]:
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
            L = polyline_length(rib["spine"])
            n = max(8, min(120, int(L / RING_SPACING) + 1))
            base = resample(rib["spine"], n)
            r0 = rib["radius"][0]
            fill = self._fill(rib["chamber_id"])
            s = _smooth(fill ** 0.5)
            r_eff = r0 * (0.3 + 0.7 * s)
            # Deflated beams collapse onto the ground; arch rises while filling.
            cs = [(c[0], c[1], r_eff + (c[2] - r0) * s) for c in base]
            centers[rid] = (cs, r_eff, fill)
            p = self.p.get(rib["chamber_id"], 0.0)
            tension = p * r0  # hoop tension T = p r, N/m (PLAN §3.2)
            ei = len(ent)
            ent.append(f"ribs/{rid}")
            v0 = len(pos) // 3
            for k, c in enumerate(cs):
                t = _norm(_sub(cs[min(k + 1, n - 1)], cs[max(k - 1, 0)]))
                up = (0.0, 0.0, 1.0) if abs(t[2]) < 0.95 else (1.0, 0.0, 0.0)
                nrm = _norm(_cross(up, t))
                bin_ = _cross(t, nrm)
                for j in range(RING_SEGMENTS):
                    th = 2 * math.pi * j / RING_SEGMENTS
                    wob = 1.0 + (1.0 - s) * 0.18 * math.sin(3 * th + 0.7 * k)  # floppy when deflated
                    q = _add(c, _add(_mul(nrm, math.cos(th) * r_eff * wob), _mul(bin_, math.sin(th) * r_eff * wob)))
                    pos.extend(q)
                    val.append(tension)
                    ent_of_vertex.append(ei)
            for k in range(n - 1):
                for j in range(RING_SEGMENTS):
                    a = v0 + k * RING_SEGMENTS + j
                    b = v0 + k * RING_SEGMENTS + (j + 1) % RING_SEGMENTS
                    idx.extend((a, a + RING_SEGMENTS, b, b, a + RING_SEGMENTS, b + RING_SEGMENTS))
            # dome caps: fan to a pole pushed out along the tangent
            for end, k in ((0, 0), (1, n - 1)):
                t = _norm(_sub(cs[min(k + 1, n - 1)], cs[max(k - 1, 0)]))
                pole = _add(cs[k], _mul(t, (r_eff * 0.8) * (1 if end else -1)))
                pi_ = len(pos) // 3
                pos.extend(pole)
                val.append(tension * 0.5)  # sphere cap T = p r / 2
                ent_of_vertex.append(ei)
                for j in range(RING_SEGMENTS):
                    a = v0 + k * RING_SEGMENTS + j
                    b = v0 + k * RING_SEGMENTS + (j + 1) % RING_SEGMENTS
                    idx.extend((pi_, b, a) if end else (pi_, a, b))

        for fid, fl in d["flaps"].items():
            ca = centers.get(fl["a"]["rib"])
            cb = centers.get(fl["b"]["rib"])
            if ca is None or cb is None:
                continue
            ei = len(ent)
            ent.append(f"flaps/{fid}")
            cols = max(8, min(80, int(len(ca[0]) * (fl["a"]["span"][1] - fl["a"]["span"][0])) + 2))
            ea = _span_points(ca[0], fl["a"]["span"], cols)
            eb = _span_points(cb[0], fl["b"]["span"], cols)
            fill = min(ca[2], cb[2])
            stiff = float(self.store.controls.get(f"fabric.{fl['fabric_id']}.stiff", 1.0))
            taut = _smooth(fill) * min(1.0, 0.6 + 0.4 * stiff)
            p_avg = 0.5 * (self.p.get(d["ribs"][fl["a"]["rib"]]["chamber_id"], 0.0) +
                           self.p.get(d["ribs"][fl["b"]["rib"]]["chamber_id"], 0.0))
            r_avg = 0.5 * (d["ribs"][fl["a"]["rib"]]["radius"][0] + d["ribs"][fl["b"]["rib"]]["radius"][0])
            v0 = len(pos) // 3
            for i in range(cols):
                pa, pb = ea[i], eb[i]
                hd = _norm((pb[0] - pa[0], pb[1] - pa[1], 0.0))
                pa2 = _add(pa, _mul(hd, ca[1]))
                pb2 = _sub(pb, _mul(hd, cb[1]))
                width = math.dist(pa2, pb2)
                sag = width * (0.04 + 0.25 * (1.0 - taut) + 0.6 * max(0.0, fl["ease"]))
                for r in range(FLAP_ROWS + 1):
                    v = r / FLAP_ROWS
                    q = _add(_mul(pa2, 1 - v), _mul(pb2, v))
                    q = (q[0], q[1], max(0.002, q[2] - sag * math.sin(math.pi * v)))
                    pos.extend(q)
                    # ILLUSTRATIVE flap tension: share of the neighbours' hoop tension,
                    # dropping with ease. Not physics (A11 will provide real maps).
                    val.append(p_avg * r_avg * taut * (0.5 + 0.5 * math.sin(math.pi * v)) / (1.0 + 20 * max(0.0, fl["ease"])))
                    ent_of_vertex.append(ei)
            for i in range(cols - 1):
                for r in range(FLAP_ROWS):
                    a = v0 + i * (FLAP_ROWS + 1) + r
                    b = a + FLAP_ROWS + 1
                    idx.extend((a, b, a + 1, a + 1, b, b + 1))

        tel: dict[str, float] = {"sim.t": self.t, "sim.fps": self._fps, "sim.ms": self._ms,
                                 "sim.run": 1.0 if self.running else 0.0}
        for cid in d["chambers"]:
            p = self.p.get(cid, 0.0)
            tel[f"chamber.{cid}.p"] = p
            vol = 0.0
            for rid, rib in d["ribs"].items():
                if rib["chamber_id"] == cid and rid in centers:
                    cs, r_eff, _ = centers[rid]
                    vol += math.pi * r_eff ** 2 * polyline_length([list(c) for c in cs])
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
        }

    def latest(self) -> dict[str, Any]:
        """Last complete frame ('latest wins'); never blocks on the integrator for long."""
        with self.lock:
            if not self._frame or self._frame["rev"] != self.store.rev:
                self._frame = self._build()
            return self._frame


def _span_points(cs: list, span: list[float], n: int) -> list[tuple[float, float, float]]:
    s0, s1 = span
    m = len(cs) - 1
    out = []
    for i in range(n):
        u = (s0 + (s1 - s0) * i / (n - 1)) * m
        k = min(m - 1, int(u))
        f = u - k
        a, b = cs[k], cs[k + 1]
        out.append((a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, a[2] + (b[2] - a[2]) * f))
    return out
