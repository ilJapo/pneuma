"""Design document (CONTRACTS C2, phase-1 subset). Pure Python + numpy, JSON-serialisable.

Surface entities (each one encloses exactly one chamber):
- ``Tube`` (the contract's ``Rib``): closed tube along any curved spine, radius and section aspect
  can vary along the spine (``radius``/``aspect`` = one value or one value per spine point).
- ``Shell``: any closed triangle mesh = free-form chamber (see ``pneuma.shapes`` for ellipsoids,
  tori, surfaces of revolution, lofts through arbitrary sections, OBJ import).
Connecting fabric:
- ``Flap``: shortcut, a strip between longitudinal lines of two tubes.
- ``Membrane``: fabric strip between two curves drawn on any two surfaces (or a free edge), attached
  continuously along the curve or only at chosen points. Curves are given as 3D points and snapped
  to the surface. Attachments are barycentric point-on-triangle stitches.
ASSUMPTIONS (to be reconciled with A01/A02): Flap/Membrane are shortcuts for "Panel + Seams";
``Anchor`` pins a tube ring, or the vertices of any entity near a point.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field, fields
from typing import Literal

from ..contracts import P_ATM


@dataclass
class Fabric:
    id: str
    k_warp: float = 2.0e4        # N/m  (membrane stiffness E*t)
    k_weft: float = 2.0e4        # N/m
    k_shear: float = 1.0e4       # N/m  (k_shear = k/2 => isotropic, Poisson 0)
    bend: float = 1.0e-4         # N*m  hinge bending stiffness (discrete-shells weighting)
    density: float = 0.15        # kg/m^2
    buckling_ratio: float = 0.1  # stiffness multiplier under compression (<1 = tension-field-like)
    source: str = "TODO(source)"


@dataclass
class Tube:
    id: str
    fabric: str
    chamber: str
    spine: list                  # [[x,y,z], ...] Z-up, metres
    radius: float | list         # one value, or one per spine point (interpolated along the spine)
    caps: Literal["dome", "flat"] = "dome"
    segments: int | None = None  # per ring; default from tier
    grain: Literal["axial", "hoop"] = "axial"
    aspect: float | list = 1.0   # section height/width (1 = circle), one value or one per spine point


@dataclass
class Shell:
    """Free-form chamber: a closed triangle mesh (Z-up). Orientation is fixed automatically."""
    id: str
    fabric: str
    chamber: str
    vertices: list               # [[x,y,z], ...]
    faces: list                  # [[i,j,k], ...]
    grain: tuple = (1.0, 0.0, 0.0)   # warp direction, projected on each face
    max_edge: float | None = None    # subdivide until edges are shorter (scaled by the tier)


@dataclass
class Membrane:
    """Fabric strip between curve_a (on surface ``a``) and curve_b (on surface ``b``, or a free
    edge when ``b`` is None). Curves are polylines through the given points, snapped to the surface.
    attach_*: "continuous" or a list of parameters in [0,1] along the curve (point attachments)."""
    id: str
    fabric: str
    a: str
    curve_a: list
    b: str | None = None
    curve_b: list | None = None
    attach_a: str | list = "continuous"
    attach_b: str | list = "continuous"
    ease: float = 0.0
    stitch_stiffness: float | None = None


@dataclass
class Flap:
    id: str
    fabric: str
    a: str                       # tube id
    b: str                       # tube id
    range_a: tuple = (0.0, 1.0)  # fraction of the cylindrical part of tube a covered by the seam
    range_b: tuple = (0.0, 1.0)
    angle_a: float | None = None # radians around tube a's spine; None = facing tube b
    angle_b: float | None = None
    ease: float = 0.0            # extra rest width fraction (>0 slack, <0 pre-tension)
    stitch_stiffness: float | None = None  # N/m per stitch; None = 2 x max fabric k


@dataclass
class Chamber:
    id: str
    p_gauge_init: float = 0.0    # Pa
    T_K: float = 293.15
    model: Literal["isothermal"] = "isothermal"


@dataclass
class Pump:
    id: str
    chamber: str
    flow: float | None = 0.002   # m^3/s of free air; None = ideal regulator
    p_max: float = 3000.0        # Pa gauge (default target)


@dataclass
class Valve:
    id: str
    a: str
    b: str
    a_eff: float = 1.0e-4        # m^2 effective orifice area
    kind: Literal["open", "check"] = "open"
    p_crack: float = 0.0


@dataclass
class Leak:
    id: str
    chamber: str
    a_eff: float = 1.0e-6


@dataclass
class Anchor:
    """Pins vertices to their initial position. For a tube: a whole ring at ``at`` (start/end or a
    fraction of the cylindrical part). With ``point``: the vertices of ``entity`` within ``radius``
    of the point (the nearest one if radius is 0)."""
    id: str
    entity: str
    at: float | Literal["start", "end"] = "start"
    point: list | None = None
    radius: float = 0.0


@dataclass
class Scenario:
    gravity: tuple = (0.0, 0.0, -9.81)
    atmosphere: float = P_ATM
    ground: bool = True
    ground_z: float = 0.0
    friction: float = 0.6


_KINDS = {"fabrics": Fabric, "tubes": Tube, "shells": Shell, "flaps": Flap, "membranes": Membrane,
          "chambers": Chamber, "pumps": Pump, "valves": Valve, "leaks": Leak, "anchors": Anchor}


@dataclass
class Design:
    version: str = "0.1"
    units: str = "SI"
    fabrics: dict = field(default_factory=dict)
    tubes: dict = field(default_factory=dict)
    shells: dict = field(default_factory=dict)
    flaps: dict = field(default_factory=dict)
    membranes: dict = field(default_factory=dict)
    chambers: dict = field(default_factory=dict)
    pumps: dict = field(default_factory=dict)
    valves: dict = field(default_factory=dict)
    leaks: dict = field(default_factory=dict)
    anchors: dict = field(default_factory=dict)
    scenario: Scenario = field(default_factory=Scenario)

    def add(self, obj):
        for key, cls in _KINDS.items():
            if isinstance(obj, cls):
                getattr(self, key)[obj.id] = obj
                return obj
        raise TypeError(type(obj))

    def validate(self) -> list[str]:
        issues = []
        ids = set()
        for key in ("tubes", "shells", "flaps", "membranes"):
            for k in getattr(self, key):
                if k in ids:
                    issues.append(f"E-DOC-0008 duplicate entity id {k}")
                ids.add(k)
        for t in list(self.tubes.values()) + list(self.shells.values()):
            if t.fabric not in self.fabrics:
                issues.append(f"E-DOC-0001 {t.id}: unknown fabric {t.fabric}")
            if t.chamber not in self.chambers:
                issues.append(f"E-DOC-0002 {t.id}: unknown chamber {t.chamber}")
        for t in self.tubes.values():
            r = t.radius if isinstance(t.radius, (list, tuple)) else [t.radius]
            if len(t.spine) < 2 or min(r) <= 0:
                issues.append(f"E-DOC-0003 tube {t.id}: spine needs >=2 points and radius>0")
            if isinstance(t.radius, (list, tuple)) and len(t.radius) != len(t.spine):
                issues.append(f"E-DOC-0009 tube {t.id}: radius list must have one value per spine point")
        for s in self.shells.values():
            if len(s.vertices) < 4 or len(s.faces) < 4:
                issues.append(f"E-DOC-0010 shell {s.id}: needs a closed mesh")
        surfaces = set(self.tubes) | set(self.shells)
        for f in self.flaps.values():
            for ref in (f.a, f.b):
                if ref not in self.tubes:
                    issues.append(f"E-DOC-0004 flap {f.id}: unknown tube {ref}")
        for mb in self.membranes.values():
            if mb.fabric not in self.fabrics:
                issues.append(f"E-DOC-0001 {mb.id}: unknown fabric {mb.fabric}")
            if mb.a not in surfaces or (mb.b is not None and mb.b not in surfaces):
                issues.append(f"E-DOC-0011 membrane {mb.id}: a/b must be tubes or shells")
            if len(mb.curve_a) < 2 or not mb.curve_b or len(mb.curve_b) < 2:
                issues.append(f"E-DOC-0012 membrane {mb.id}: curve_a and curve_b need >= 2 points")
        for a in self.anchors.values():
            if a.entity not in ids:
                issues.append(f"E-DOC-0013 anchor {a.id}: unknown entity {a.entity}")
        for c in self.chambers:
            if not any(t.chamber == c for t in list(self.tubes.values()) + list(self.shells.values())):
                issues.append(f"E-DOC-0005 chamber {c}: no tube or shell encloses it")
        for p in self.pumps.values():
            if p.chamber not in self.chambers:
                issues.append(f"E-DOC-0006 pump {p.id}: unknown chamber {p.chamber}")
        for v in self.valves.values():
            for ref in (v.a, v.b):
                if ref not in self.chambers:
                    issues.append(f"E-DOC-0007 valve {v.id}: unknown chamber {ref}")
        return issues

    def to_json(self) -> str:
        d = {"version": self.version, "units": self.units, "scenario": asdict(self.scenario)}
        for key in _KINDS:
            d[key] = {k: asdict(v) for k, v in getattr(self, key).items()}
        return json.dumps(d, indent=1)

    @staticmethod
    def from_json(s: str) -> "Design":
        d = json.loads(s)
        des = Design(version=d.get("version", "0.1"), units=d.get("units", "SI"))
        if "scenario" in d:
            des.scenario = Scenario(**d["scenario"])
        for key, cls in _KINDS.items():
            names = {f.name for f in fields(cls)}
            for k, v in d.get(key, {}).items():
                v = dict(v)
                v.setdefault("id", k)
                if cls is Anchor and "tube" in v:          # v0.1 files
                    v.setdefault("entity", v.pop("tube"))
                getattr(des, key)[k] = cls(**{n: v[n] for n in v if n in names})
        return des
