"""Local stand-in for the A01 `Design` document and the A09 command layer.

HYPOTHESIS (H1): A01 (`pneuma.doc`) and A09 (`Session`, `commands/`) do not exist
yet. This module is a *local adapter* with the same shape the briefs describe
(JSON commands ``{cmd, args}``, undo/redo, ``validate() -> issues``) so the UI
can be built and tested now. When A09 lands, ``CommandStore`` is replaced by
its dispatcher and this file shrinks to a thin shim.

HYPOTHESIS (H2): C2 has no entity for a "fabric flap between two chambers".
We keep a ``flaps`` section in the document (``ui-spec.md`` §Flaps) and file a
contract request; A02 would compile a flap into a ``Panel`` + two ``Seam``.

The document is plain dicts/lists so that it serialises to JSON untouched.
Units are SI, Design axes are Z-up (contract C1).
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
from dataclasses import dataclass
from typing import Any, Callable

DOC_VERSION = "0.1-ui-proto"

# ---------------------------------------------------------------------------
# Fabric presets.  NOTE: every number here is a PLACEHOLDER chosen only so the
# prototype shows plausible orders of magnitude.  Contract C2 forbids
# un-sourced material constants in release presets -> source = TODO(source).
# ---------------------------------------------------------------------------
FABRIC_PRESETS: dict[str, dict[str, Any]] = {
    "tpu-coated-nylon-70d": {
        "name": "TPU-coated nylon 70D", "kind": "woven",
        "k_warp": 6.0e4, "k_weft": 5.0e4, "k_shear": 2.0e3,
        "bend_warp": 1.0e-4, "bend_weft": 1.0e-4, "bend_bias": 1.0e-4,
        "buckling_ratio": 0.5, "max_strain": 0.03, "density": 0.12,
        "damping": 0.05, "friction": 0.5, "gas_tight": True, "source": "TODO(source)",
    },
    "pvc-polyester-650": {
        "name": "PVC-coated polyester 650 g/m²", "kind": "woven",
        "k_warp": 3.0e5, "k_weft": 2.5e5, "k_shear": 1.0e4,
        "bend_warp": 1.0e-3, "bend_weft": 1.0e-3, "bend_bias": 1.0e-3,
        "buckling_ratio": 0.5, "max_strain": 0.02, "density": 0.65,
        "damping": 0.05, "friction": 0.6, "gas_tight": True, "source": "TODO(source)",
    },
    "ripstop-nylon-40d": {
        "name": "Ripstop nylon 40D (not airtight)", "kind": "woven",
        "k_warp": 3.0e4, "k_weft": 2.5e4, "k_shear": 1.0e3,
        "bend_warp": 2.0e-5, "bend_weft": 2.0e-5, "bend_bias": 2.0e-5,
        "buckling_ratio": 0.3, "max_strain": 0.04, "density": 0.04,
        "damping": 0.05, "friction": 0.4, "gas_tight": False, "source": "TODO(source)",
    },
    "tpu-film-0.3": {
        "name": "TPU film 0.3 mm", "kind": "film",
        "k_warp": 4.0e3, "k_weft": 4.0e3, "k_shear": 1.3e3,
        "bend_warp": 1.0e-5, "bend_weft": 1.0e-5, "bend_bias": 1.0e-5,
        "buckling_ratio": 1.0, "max_strain": None, "density": 0.35,
        "damping": 0.1, "friction": 0.7, "gas_tight": True, "source": "TODO(source)",
    },
}

DEFAULT_CHAMBER_FABRIC = "tpu-coated-nylon-70d"
DEFAULT_FLAP_FABRIC = "ripstop-nylon-40d"


class CommandError(Exception):
    """Rejected command (bad args or invalid reference). Code style follows C9."""

    def __init__(self, code: str, message: str):
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message


@dataclass
class Issue:
    code: str          # E-DOC-xxxx / W-DOC-xxxx (C9 style; numbers are local to the prototype)
    severity: str      # "error" | "warning"
    message: str
    refs: list[str]

    def as_dict(self) -> dict[str, Any]:
        return {"code": self.code, "severity": self.severity, "message": self.message, "refs": self.refs}


# ---------------------------------------------------------------------------
# Document helpers
# ---------------------------------------------------------------------------
def empty_design() -> dict[str, Any]:
    return {
        "version": DOC_VERSION, "units": "SI",
        "fabrics": {}, "panels": {}, "ribs": {}, "seams": {}, "welds": {},
        "chambers": {}, "pumps": {}, "valves": {}, "leaks": {},
        "tethers": {}, "anchors": {}, "colliders": {},
        "flaps": {},  # H2: UI-level entity, see module docstring
        "scenario": {"gravity": [0.0, 0.0, -9.81], "atmosphere": 101325.0, "wind": None, "events": []},
    }


def content_hash(design: dict[str, Any]) -> str:
    blob = json.dumps(design, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(blob).hexdigest()[:16]


def spine_from_plan(points2d: list[list[float]], radius: float, arch_height: float) -> list[list[float]]:
    """Plan polyline (x, y) -> 3D spine (Z-up). The tube rests on the ground (z = r)
    and is lifted by a parabolic arch of height ``arch_height`` along its arc length.
    HYPOTHESIS (H3): 'draw in plan + arch height' is enough authoring for U1/U7 v0;
    free 3D spine editing comes later (A10.7 Add airbeam)."""
    if len(points2d) < 2:
        raise CommandError("E-UI-0001", "a spine needs at least 2 points")
    seg = [math.dist(points2d[i], points2d[i + 1]) for i in range(len(points2d) - 1)]
    total = sum(seg) or 1.0
    out, acc = [], 0.0
    for i, p in enumerate(points2d):
        t = acc / total
        out.append([float(p[0]), float(p[1]), radius + arch_height * 4.0 * t * (1.0 - t)])
        if i < len(seg):
            acc += seg[i]
    return out


def polyline_length(pts: list[list[float]]) -> float:
    return sum(math.dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1))


# ---------------------------------------------------------------------------
# Advanced shape model (ui-spec §Advanced).  HYPOTHESIS (H12): C2 has a sampled
# spine + radius per point but no cross-section; we add ``rib.section`` and keep
# the authoring data (control points, mode, smoothing) in ``rib.ui``.
# ---------------------------------------------------------------------------
SECTION_SHAPES = ("circle", "ellipse", "pillow", "rounded_rect")
RIB_MODES = ("arch", "free")
ATTACH_MODES = ("continuous", "points")
EDGE_SHAPES = ("straight", "scallop")


def default_section() -> dict[str, Any]:
    return {"shape": "circle", "aspect": 1.0, "roll": 0.0, "corner": 0.35}


def default_flap_extras() -> dict[str, Any]:
    return {"attach": {"mode": "continuous", "count": 5}, "free_edge": {"shape": "straight", "depth": 0.15}}


def catmull_rom(pts: list[list[float]], sub: int = 10) -> list[list[float]]:
    """Uniform Catmull-Rom through all control points (any dimension), ends clamped."""
    if len(pts) < 3:
        return [list(p) for p in pts]
    out: list[list[float]] = []
    n = len(pts)
    for i in range(n - 1):
        p0, p1, p2 = pts[max(i - 1, 0)], pts[i], pts[i + 1]
        p3 = pts[min(i + 2, n - 1)]
        for k in range(sub):
            t = k / sub
            t2, t3 = t * t, t * t * t
            out.append([0.5 * (2 * b + (-a + c) * t + (2 * a - 5 * b + 4 * c - d) * t2 + (-a + 3 * b - 3 * c + d) * t3)
                        for a, b, c, d in zip(p0, p1, p2, p3)])
    out.append(list(pts[-1]))
    return out


def _densify(pts: list[list[float]], sub: int = 6) -> list[list[float]]:
    out = []
    for i in range(len(pts) - 1):
        for k in range(sub):
            t = k / sub
            out.append([a + (b - a) * t for a, b in zip(pts[i], pts[i + 1])])
    out.append(list(pts[-1]))
    return out


def ensure_rib_ui(rib: dict[str, Any]) -> None:
    """Fill advanced fields on ribs from older documents (migration)."""
    ui = rib.setdefault("ui", {})
    ui.setdefault("arch_height", 0.0)
    ui.setdefault("mode", "arch")
    ui.setdefault("smooth", False)
    if "points" not in ui:
        r = rib["radius"][0] if rib.get("radius") else 0.1
        plan = ui.get("plan") or [[p[0], p[1]] for p in rib["spine"]]
        ui["points"] = [[float(p[0]), float(p[1]), r, r] for p in plan]
    ui["plan"] = [[p[0], p[1]] for p in ui["points"]]
    rib.setdefault("section", default_section())


def derive_rib(rib: dict[str, Any]) -> None:
    """Control points -> sampled spine (Z-up) + radius per sample."""
    ensure_rib_ui(rib)
    ui = rib["ui"]
    pts = ui["points"]
    if len(pts) < 2:
        raise CommandError("E-UI-0001", "a spine needs at least 2 points")
    if any(p[3] <= 0 for p in pts):
        raise CommandError("E-UI-0005", "radius must be positive")
    samples = catmull_rom(pts) if ui["smooth"] else _densify(pts)
    if ui["mode"] == "arch":
        seg = [math.dist(samples[i][:2], samples[i + 1][:2]) for i in range(len(samples) - 1)]
        total = sum(seg) or 1.0
        acc = 0.0
        for i, p in enumerate(samples):
            t = acc / total
            p[2] = p[3] + ui["arch_height"] * 4.0 * t * (1.0 - t)
            if i < len(seg):
                acc += seg[i]
    rib["spine"] = [[p[0], p[1], p[2]] for p in samples]
    rib["radius"] = [max(1e-4, p[3]) for p in samples]
    ui["plan"] = [[p[0], p[1]] for p in pts]


def bake_arch_heights(rib: dict[str, Any]) -> None:
    """Switching arch -> free: copy the current arch heights into the control points."""
    ui = rib["ui"]
    pts = ui["points"]
    seg = [math.dist(pts[i][:2], pts[i + 1][:2]) for i in range(len(pts) - 1)]
    total = sum(seg) or 1.0
    acc = 0.0
    for i, p in enumerate(pts):
        t = acc / total
        p[2] = p[3] + ui["arch_height"] * 4.0 * t * (1.0 - t)
        if i < len(seg):
            acc += seg[i]


def normalize(design: dict[str, Any]) -> None:
    for rib in design["ribs"].values():
        derive_rib(rib)
    for fl in design["flaps"].values():
        for side in ("a", "b"):
            fl[side].setdefault("side", 0.0)
        for k, v in default_flap_extras().items():
            fl.setdefault(k, v)


# ---------------------------------------------------------------------------
# Validation (stand-in for Design.validate)
# ---------------------------------------------------------------------------
def validate(d: dict[str, Any]) -> list[Issue]:
    issues: list[Issue] = []
    for rid, rib in d["ribs"].items():
        if len(rib["spine"]) < 2:
            issues.append(Issue("E-DOC-0101", "error", f"Airbeam {rid} needs at least 2 spine points", [f"ribs/{rid}"]))
        if rib["chamber_id"] not in d["chambers"]:
            issues.append(Issue("E-DOC-0102", "error", f"Airbeam {rid} refers to a missing chamber", [f"ribs/{rid}"]))
        if rib["fabric_id"] not in d["fabrics"]:
            issues.append(Issue("E-DOC-0103", "error", f"Airbeam {rid} refers to a missing fabric", [f"ribs/{rid}"]))
        elif not d["fabrics"][rib["fabric_id"]].get("gas_tight", True):
            issues.append(Issue("W-DOC-0104", "warning", f"Airbeam {rid} uses a fabric that is not airtight", [f"ribs/{rid}"]))
        if min(rib["radius"]) <= 0:
            issues.append(Issue("E-DOC-0105", "error", f"Airbeam {rid} has a non-positive radius", [f"ribs/{rid}"]))
        sec = rib.get("section", {})
        if sec.get("shape", "circle") not in SECTION_SHAPES or not (0.2 <= float(sec.get("aspect", 1.0)) <= 5.0):
            issues.append(Issue("E-DOC-0106", "error", f"Airbeam {rid} has an invalid cross-section (aspect 0.2-5)", [f"ribs/{rid}"]))
        if rib.get("ui", {}).get("mode", "arch") not in RIB_MODES:
            issues.append(Issue("E-DOC-0107", "error", f"Airbeam {rid} has an unknown spine mode", [f"ribs/{rid}"]))
        if any(p[2] - p[3] < -1e-6 for p in rib.get("ui", {}).get("points", [])) and rib["ui"].get("mode") == "free":
            issues.append(Issue("W-DOC-0108", "warning", f"Airbeam {rid} goes below the ground", [f"ribs/{rid}"]))
    for cid, ch in d["chambers"].items():
        if not any(m.startswith("ribs/") and m[5:] in d["ribs"] for m in ch["members"]):
            issues.append(Issue("E-DOC-0201", "error", f"Chamber {cid} is not enclosed by any airbeam", [f"chambers/{cid}"]))
        fed = any(p["chamber_id"] == cid for p in d["pumps"].values()) or any(
            cid in (v["a"], v["b"]) for v in d["valves"].values())
        if not fed:
            issues.append(Issue("W-DOC-0202", "warning", f"Chamber {cid} has no pump or valve: it cannot inflate", [f"chambers/{cid}"]))
    for fid, fl in d["flaps"].items():
        for side in ("a", "b"):
            if fl[side]["rib"] not in d["ribs"]:
                issues.append(Issue("E-DOC-0301", "error", f"Flap {fid} edge {side} refers to a missing airbeam", [f"flaps/{fid}"]))
            s0, s1 = fl[side]["span"]
            if not (0.0 <= s0 < s1 <= 1.0):
                issues.append(Issue("E-DOC-0302", "error", f"Flap {fid} edge {side} has an empty span", [f"flaps/{fid}"]))
        if fl["a"]["rib"] == fl["b"]["rib"]:
            issues.append(Issue("E-DOC-0303", "error", f"Flap {fid} joins an airbeam to itself", [f"flaps/{fid}"]))
        if fl["fabric_id"] not in d["fabrics"]:
            issues.append(Issue("E-DOC-0304", "error", f"Flap {fid} refers to a missing fabric", [f"flaps/{fid}"]))
        att = fl.get("attach", {})
        if att.get("mode", "continuous") not in ATTACH_MODES or int(att.get("count", 2)) < 2:
            issues.append(Issue("E-DOC-0305", "error", f"Flap {fid}: attachment needs a valid mode and at least 2 points", [f"flaps/{fid}"]))
        fe = fl.get("free_edge", {})
        if fe.get("shape", "straight") not in EDGE_SHAPES or not (0.0 <= float(fe.get("depth", 0)) <= 0.45):
            issues.append(Issue("E-DOC-0306", "error", f"Flap {fid}: free edge depth must be 0-45 %", [f"flaps/{fid}"]))
    for vid, v in d["valves"].items():
        for end in (v["a"], v["b"]):
            if end != "atm" and end not in d["chambers"]:
                issues.append(Issue("E-DOC-0401", "error", f"Valve {vid} refers to a missing chamber", [f"valves/{vid}"]))
    for pid, p in d["pumps"].items():
        if p["chamber_id"] not in d["chambers"]:
            issues.append(Issue("E-DOC-0402", "error", f"Pump {pid} refers to a missing chamber", [f"pumps/{pid}"]))
    return issues


# ---------------------------------------------------------------------------
# Command store: JSON commands, undo/redo by whole-document snapshots.
# HYPOTHESIS (H4): snapshots are fine for documents of a few hundred kB;
# A09.4 will use A01 diff/patch instead.
# ---------------------------------------------------------------------------
class CommandStore:
    MAX_UNDO = 200

    def __init__(self, design: dict[str, Any] | None = None):
        self.design = design or empty_design()
        self.rev = 0
        self._undo: list[dict[str, Any]] = []
        self._redo: list[dict[str, Any]] = []
        self._listeners: list[Callable[[dict[str, Any]], None]] = []
        self.controls: dict[str, float] = {}

    # -- plumbing ----------------------------------------------------------
    def on_change(self, cb: Callable[[dict[str, Any]], None]) -> None:
        self._listeners.append(cb)

    def _commit(self, before: dict[str, Any]) -> None:
        self._undo.append(before)
        del self._undo[: -self.MAX_UNDO]
        self._redo.clear()
        self._changed()

    def _changed(self) -> None:
        self.rev += 1
        for cb in self._listeners:
            cb(self.design)

    def _new_id(self, section: str, prefix: str) -> str:
        n = 1
        while f"{prefix}{n}" in self.design[section]:
            n += 1
        return f"{prefix}{n}"

    def _ensure_fabric(self, preset: str) -> str:
        if preset not in FABRIC_PRESETS:
            raise CommandError("E-UI-0002", f"unknown fabric preset {preset!r}")
        if preset not in self.design["fabrics"]:
            self.design["fabrics"][preset] = {"id": preset, "preset": preset, **copy.deepcopy(FABRIC_PRESETS[preset])}
        return preset

    def _get(self, ref: str) -> tuple[str, str, dict[str, Any]]:
        try:
            section, eid = ref.split("/", 1)
            return section, eid, self.design[section][eid]
        except (ValueError, KeyError):
            raise CommandError("E-UI-0003", f"no such entity {ref!r}") from None

    # -- public API --------------------------------------------------------
    def execute(self, cmd: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
        args = args or {}
        fn = getattr(self, f"cmd_{cmd}", None)
        if fn is None:
            raise CommandError("E-UI-0000", f"unknown command {cmd!r}")
        mutating = getattr(fn, "_mutating", False)
        before = copy.deepcopy(self.design) if mutating else None
        try:
            result = fn(**args)
        except TypeError as exc:
            if before is not None:
                self.design = before
            raise CommandError("E-UI-0004", f"bad arguments for {cmd}: {exc}") from None
        except CommandError:
            if before is not None:
                self.design = before
            raise
        if mutating:
            self._commit(before)
        return {"result": result, "rev": self.rev}

    def issues(self) -> list[dict[str, Any]]:
        return [i.as_dict() for i in validate(self.design)]


def mutating(fn):
    fn._mutating = True
    return fn


def _delete_chamber(d: dict[str, Any], cid: str) -> list[str]:
    gone = [f"chambers/{cid}"]
    d["chambers"].pop(cid, None)
    for sec, key in (("pumps", "chamber_id"), ("leaks", "chamber_id")):
        for eid in [e for e, x in d[sec].items() if x[key] == cid]:
            del d[sec][eid]
            gone.append(f"{sec}/{eid}")
    for vid in [v for v, x in d["valves"].items() if cid in (x["a"], x["b"])]:
        del d["valves"][vid]
        gone.append(f"valves/{vid}")
    return gone


class _Commands:
    """Command implementations, mixed into CommandStore."""

    @mutating
    def cmd_add_chamber(self, plan: list[list[float]] = (), radius: float = 0.15, arch_height: float = 0.0,
                        fabric: str = DEFAULT_CHAMBER_FABRIC, name: str | None = None,
                        pump: bool = True, target: float = 3000.0, smooth: bool = False,
                        points: list[list[float]] | None = None, section: dict[str, Any] | None = None) -> dict[str, str]:
        """Draw an airbeam in plan view: creates Rib + Chamber (+ Pump).
        Advanced: ``points`` = [[x, y, z, r], ...] gives a free 3D spine with a radius per point;
        ``smooth`` passes a spline through the points; ``section`` sets the cross-section."""
        if radius <= 0:
            raise CommandError("E-UI-0005", "radius must be positive")
        if points is not None:
            if len(points) < 2 or any(len(p) != 4 for p in points):
                raise CommandError("E-UI-0018", "points must be a list of [x, y, z, r] with at least 2 entries")
            cps, mode = [[float(v) for v in p] for p in points], "free"
        else:
            if len(plan) < 2:
                raise CommandError("E-UI-0001", "a spine needs at least 2 points")
            cps, mode = [[float(p[0]), float(p[1]), radius, radius] for p in plan], "arch"
        sec = default_section()
        sec.update(section or {})
        fab = self._ensure_fabric(fabric)
        cid = self._new_id("chambers", "c")
        rid = self._new_id("ribs", "beam")
        rib = {
            "id": rid, "fabric_id": fab, "chamber_id": cid, "spine": [], "radius": [],
            "caps": "dome", "segments": None, "section": sec,
            "ui": {"points": cps, "arch_height": arch_height, "mode": mode, "smooth": bool(smooth)},
        }
        derive_rib(rib)
        self.design["ribs"][rid] = rib
        self.design["chambers"][cid] = {
            "id": cid, "name": name or f"Chamber {cid[1:]}",
            "gas": {"p_gauge_init": 0.0, "T_K": 293.15, "model": "isothermal", "gamma": 1.4},
            "members": [f"ribs/{rid}"],
            "ui": {"target": target},  # pressure target (Pa gauge) mirrored to control chamber.<id>.target
        }
        out = {"chamber": cid, "rib": rid}
        if pump:
            pid = self._new_id("pumps", "pump")
            # placeholder flow / p_max (TODO(source)): only drive the fake backend
            self.design["pumps"][pid] = {"id": pid, "chamber_id": cid, "flow": 0.002, "p_max": 2.0 * target, "curve": None}
            out["pump"] = pid
        return out

    @mutating
    def cmd_add_flap(self, a: str, b: str, span_a: list[float] = (0.15, 0.85), span_b: list[float] | None = None,
                     fabric: str = DEFAULT_FLAP_FABRIC, ease: float = 0.0, grain_angle: float = 0.0,
                     pretension: float = 0.0, attach: dict[str, Any] | None = None,
                     free_edge: dict[str, Any] | None = None, side_a: float = 0.0, side_b: float = 0.0) -> dict[str, str]:
        """A fabric flap sewn between two airbeams (H2). ``a``/``b`` are rib ids.
        Advanced: ``attach`` {mode: continuous|points, count}, ``free_edge`` {shape: straight|scallop, depth},
        ``side_a``/``side_b`` = angle (rad) of the seam around each tube, 0 = facing the other tube, + = upwards."""
        for r in (a, b):
            if r not in self.design["ribs"]:
                raise CommandError("E-UI-0006", f"no airbeam {r!r}")
        if a == b:
            raise CommandError("E-UI-0007", "a flap must join two different airbeams")
        fab = self._ensure_fabric(fabric)
        fid = self._new_id("flaps", "flap")
        span_b = list(span_b) if span_b is not None else list(span_a)
        self.design["flaps"][fid] = {
            "id": fid, "fabric_id": fab,
            "a": {"rib": a, "span": [float(span_a[0]), float(span_a[1])], "side": float(side_a)},
            "b": {"rib": b, "span": [float(span_b[0]), float(span_b[1])], "side": float(side_b)},
            "ease": float(ease), "grain_angle": float(grain_angle), "pretension": float(pretension),
            "seam_kind": "sew", **default_flap_extras(),
        }
        if attach:
            self.design["flaps"][fid]["attach"].update(attach)
        if free_edge:
            self.design["flaps"][fid]["free_edge"].update(free_edge)
        return {"flap": fid}

    @mutating
    def cmd_add_valve(self, a: str, b: str, a_eff: float = 5e-5, kind: str = "open") -> dict[str, str]:
        if kind not in ("open", "check", "relief"):
            raise CommandError("E-UI-0008", f"bad valve kind {kind!r}")
        for c in (a, b):
            if c != "atm" and c not in self.design["chambers"]:
                raise CommandError("E-UI-0009", f"no chamber {c!r}")
        vid = self._new_id("valves", "valve")
        self.design["valves"][vid] = {"id": vid, "a": a, "b": b, "a_eff": a_eff, "kind": kind, "p_crack": 0.0}
        return {"valve": vid}

    @mutating
    def cmd_add_pump(self, chamber: str, flow: float = 0.002, p_max: float = 6000.0) -> dict[str, str]:
        if chamber not in self.design["chambers"]:
            raise CommandError("E-UI-0009", f"no chamber {chamber!r}")
        pid = self._new_id("pumps", "pump")
        self.design["pumps"][pid] = {"id": pid, "chamber_id": chamber, "flow": flow, "p_max": p_max, "curve": None}
        return {"pump": pid}

    @mutating
    def cmd_set(self, ref: str, path: str, value: Any) -> None:
        """Generic property edit: ``set ribs/beam1 radius 0.2`` style. ``path`` is dotted."""
        section, eid, ent = self._get(ref)
        keys = path.split(".")
        if keys[0] == "id":
            raise CommandError("E-UI-0010", "ids are not editable")
        # Derived fields: editing a rib's radius/arch re-derives the spine.
        if section == "ribs" and keys[0] in ("radius", "arch_height"):
            if keys[0] == "radius":
                if float(value) <= 0:
                    raise CommandError("E-UI-0005", "radius must be positive")
                for p in ent["ui"]["points"]:
                    if ent["ui"]["mode"] == "free":
                        p[2] += float(value) - p[3]  # keep the tube on the same support
                    p[3] = float(value)
            else:
                ent["ui"]["arch_height"] = float(value)
            derive_rib(ent)
            return None
        if section == "ribs" and keys == ["ui", "mode"]:
            if value not in RIB_MODES:
                raise CommandError("E-UI-0019", f"unknown spine mode {value!r}")
            if value == "free" and ent["ui"]["mode"] == "arch":
                bake_arch_heights(ent)
            ent["ui"]["mode"] = value
            derive_rib(ent)
            return None
        if section == "ribs" and keys[0] == "section" and keys[-1] == "shape" and value not in SECTION_SHAPES:
            raise CommandError("E-UI-0020", f"unknown section shape {value!r}")
        if section == "flaps" and keys[-1] == "mode" and keys[0] == "attach" and value not in ATTACH_MODES:
            raise CommandError("E-UI-0021", f"unknown attachment mode {value!r}")
        if section == "flaps" and keys == ["free_edge", "shape"] and value not in EDGE_SHAPES:
            raise CommandError("E-UI-0022", f"unknown edge shape {value!r}")
        if keys == ["fabric_id"] and value in FABRIC_PRESETS:
            self._ensure_fabric(value)  # choosing a preset adds it to the document
        if section == "fabrics" and keys[0] == "preset":
            if value not in FABRIC_PRESETS:
                raise CommandError("E-UI-0002", f"unknown fabric preset {value!r}")
            ent.update(copy.deepcopy(FABRIC_PRESETS[value]))
            ent["preset"] = value
            return None
        tgt = ent
        for k in keys[:-1]:
            if not isinstance(tgt.get(k), dict):
                raise CommandError("E-UI-0011", f"{ref} has no field {path!r}")
            tgt = tgt[k]
        if keys[-1] not in tgt:
            raise CommandError("E-UI-0011", f"{ref} has no field {path!r}")
        old = tgt[keys[-1]]
        if isinstance(old, (int, float)) and not isinstance(old, bool) and value is not None:
            value = float(value)
        tgt[keys[-1]] = value
        if section == "ribs":
            derive_rib(ent)
        return None

    @mutating
    def cmd_set_plan(self, rib: str, plan: list[list[float]]) -> None:
        """Move spine points in plan view (2D drag)."""
        _, _, ent = self._get(f"ribs/{rib}")
        old = ent["ui"]["points"]
        ent["ui"]["points"] = [[float(p[0]), float(p[1]), *old[min(i, len(old) - 1)][2:]] for i, p in enumerate(plan)]
        derive_rib(ent)

    @mutating
    def cmd_set_points(self, rib: str, points: list[list[float]]) -> None:
        """Advanced spine editor: full control-point list [[x, y, z, r], ...] (z used in 'free' mode)."""
        _, _, ent = self._get(f"ribs/{rib}")
        if len(points) < 2 or any(len(p) != 4 for p in points):
            raise CommandError("E-UI-0018", "points must be a list of [x, y, z, r] with at least 2 entries")
        ent["ui"]["points"] = [[float(v) for v in p] for p in points]
        derive_rib(ent)

    @mutating
    def cmd_delete(self, ref: str) -> list[str]:
        """Delete an entity and everything that depends on it (cascade); returns deleted refs."""
        section, eid, ent = self._get(ref)
        d = self.design
        gone = [ref]
        if section == "ribs":
            del d["ribs"][eid]
            cid = ent["chamber_id"]
            ch = d["chambers"].get(cid)
            if ch is not None:
                ch["members"] = [m for m in ch["members"] if m != f"ribs/{eid}"]
                if not ch["members"]:
                    gone += _delete_chamber(d, cid)
            for fid in [f for f, fl in d["flaps"].items() if eid in (fl["a"]["rib"], fl["b"]["rib"])]:
                del d["flaps"][fid]
                gone.append(f"flaps/{fid}")
        elif section == "chambers":
            for rid in [r for r, rb in d["ribs"].items() if rb["chamber_id"] == eid]:
                gone += self.cmd_delete(f"ribs/{rid}")
            if eid in d["chambers"]:
                gone += _delete_chamber(d, eid)
        else:
            del d[section][eid]
        return list(dict.fromkeys(gone))

    def cmd_undo(self) -> bool:
        if not self._undo:
            return False
        self._redo.append(self.design)
        self.design = self._undo.pop()
        self._changed()
        return True

    def cmd_redo(self) -> bool:
        if not self._redo:
            return False
        self._undo.append(self.design)
        self.design = self._redo.pop()
        self._changed()
        return True

    def cmd_get_design(self) -> dict[str, Any]:
        return self.design

    @mutating
    def cmd_load_design(self, design: dict[str, Any]) -> str:
        if not isinstance(design, dict) or "ribs" not in design:
            raise CommandError("E-UI-0012", "not a Pneuma design")
        base = empty_design()
        base.update(copy.deepcopy(design))
        normalize(base)
        self.design = base
        return content_hash(self.design)

    @mutating
    def cmd_new(self, template: str = "empty") -> str:
        self.design = empty_design()
        if template != "empty":
            build = TEMPLATES.get(template)
            if build is None:
                raise CommandError("E-UI-0013", f"unknown template {template!r}")
            build(self)
        return template

    def cmd_set_controls(self, values: dict[str, float]) -> None:
        """Live controls (C6 names). Not part of undo: they are runtime, not design."""
        for k, v in values.items():
            if not isinstance(k, str) or not k.replace(".", "").replace("_", "").isalnum():
                raise CommandError("E-UI-0014", f"bad control name {k!r}")
            self.controls[k] = float(v)

    def cmd_validate(self) -> list[dict[str, Any]]:
        return self.issues()



for _name, _fn in list(vars(_Commands).items()):
    if _name.startswith("cmd_"):
        setattr(CommandStore, _name, _fn)


# ---------------------------------------------------------------------------
# Templates (A10.9). Stand-ins for A01 builders.
# ---------------------------------------------------------------------------
def _tpl_balloon(s: CommandStore) -> None:
    s.cmd_add_chamber(plan=[[-0.4, 0.0], [0.4, 0.0]], radius=0.3, name="Balloon")


def _tpl_multi_chamber_arch(s: CommandStore) -> None:
    """U7: three arched airbeams joined by two fabric flaps."""
    ids = []
    for i, y in enumerate((-1.0, 0.0, 1.0)):
        r = s.cmd_add_chamber(plan=[[-1.6, y], [0.0, y], [1.6, y]], radius=0.12,
                                          arch_height=1.4, name=f"Arch {i + 1}", target=2500.0 + 500.0 * (i == 1))
        ids.append(r)
    s.cmd_add_flap(a=ids[0]["rib"], b=ids[1]["rib"], span_a=[0.08, 0.92])
    s.cmd_add_flap(a=ids[1]["rib"], b=ids[2]["rib"], span_a=[0.08, 0.92])
    s.cmd_add_valve(a=ids[0]["chamber"], b=ids[1]["chamber"], kind="check")


def _tpl_drop_stitch(s: CommandStore) -> None:
    for i, y in enumerate((-0.45, -0.15, 0.15, 0.45)):
        s.cmd_add_chamber(plan=[[-1.0, y], [1.0, y]], radius=0.14, name=f"Cell {i + 1}", pump=(i == 0))
    ribs = list(s.design["ribs"])
    chs = list(s.design["chambers"])
    for i in range(3):
        s.cmd_add_valve(a=chs[i], b=chs[i + 1])
        s.cmd_add_flap(a=ribs[i], b=ribs[i + 1], span_a=[0.02, 0.98])


def _tpl_curved_canopy(s: CommandStore) -> None:
    """Advanced showcase: free 3D curved beams, tapered radius, elliptic/pillow sections,
    a flap tacked at points with scalloped free edges."""
    def beam(y_mid, y_end, name, shape, aspect):
        pts = [[-1.7, y_end, 0.09, 0.09], [-0.9, y_mid * 0.8, 0.95, 0.12], [0.0, y_mid, 1.35, 0.15],
               [0.9, y_mid * 0.8, 0.95, 0.12], [1.7, y_end, 0.09, 0.09]]
        return s.cmd_add_chamber(points=pts, smooth=True, name=name, section={"shape": shape, "aspect": aspect})
    a = beam(-1.0, -1.4, "Front arch", "ellipse", 1.4)
    b = beam(0.9, 1.4, "Back arch", "pillow", 1.6)
    s.cmd_add_flap(a=a["rib"], b=b["rib"], span_a=[0.12, 0.88], ease=0.04,
                   attach={"mode": "points", "count": 6}, free_edge={"shape": "scallop", "depth": 0.2},
                   side_a=0.6, side_b=0.6)
    s.cmd_add_chamber(plan=[[-1.6, -0.15], [-0.6, 0.35], [0.6, -0.35], [1.6, 0.15]], radius=0.07, smooth=True,
                      name="Ground S", section={"shape": "rounded_rect", "aspect": 2.0, "corner": 0.3})


TEMPLATES: dict[str, Callable[[CommandStore], None]] = {
    "curved_canopy": _tpl_curved_canopy,
    "balloon": _tpl_balloon,
    "multi_chamber_arch": _tpl_multi_chamber_arch,
    "drop_stitch_raft": _tpl_drop_stitch,
}


COMMANDS = sorted(n[4:] for n in dir(CommandStore) if n.startswith("cmd_"))
