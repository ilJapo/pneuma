"""Design document (CONTRACTS C2, phase-1 subset). Pure Python + numpy, JSON-serialisable.

Phase-1 simplifications (ASSUMPTIONS, to be reconciled with A01/A02):
- Chambers are built from ``Tube`` entities (the contract's ``Rib``): a closed tube along a spine.
- ``Flap`` is a shortcut for "a Panel + two Seams": a fabric strip whose two long edges are
  stitched (non-conforming stitches, as in nedo) to longitudinal lines of two tubes.
- ``Anchor`` pins a whole tube ring (start/end/parameter) to its initial position.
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
    radius: float
    caps: Literal["dome", "flat"] = "dome"
    segments: int | None = None  # per ring; default from tier
    grain: Literal["axial", "hoop"] = "axial"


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
    id: str
    tube: str
    at: float | Literal["start", "end"] = "start"   # cylindrical-part fraction or end


@dataclass
class Scenario:
    gravity: tuple = (0.0, 0.0, -9.81)
    atmosphere: float = P_ATM
    ground: bool = True
    ground_z: float = 0.0
    friction: float = 0.6


_KINDS = {"fabrics": Fabric, "tubes": Tube, "flaps": Flap, "chambers": Chamber, "pumps": Pump,
          "valves": Valve, "leaks": Leak, "anchors": Anchor}


@dataclass
class Design:
    version: str = "0.1"
    units: str = "SI"
    fabrics: dict = field(default_factory=dict)
    tubes: dict = field(default_factory=dict)
    flaps: dict = field(default_factory=dict)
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
        for t in self.tubes.values():
            if t.fabric not in self.fabrics:
                issues.append(f"E-DOC-0001 tube {t.id}: unknown fabric {t.fabric}")
            if t.chamber not in self.chambers:
                issues.append(f"E-DOC-0002 tube {t.id}: unknown chamber {t.chamber}")
            if len(t.spine) < 2 or t.radius <= 0:
                issues.append(f"E-DOC-0003 tube {t.id}: spine needs >=2 points and radius>0")
        for f in self.flaps.values():
            for ref in (f.a, f.b):
                if ref not in self.tubes:
                    issues.append(f"E-DOC-0004 flap {f.id}: unknown tube {ref}")
        for c in self.chambers:
            if not any(t.chamber == c for t in self.tubes.values()):
                issues.append(f"E-DOC-0005 chamber {c}: no tube encloses it")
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
                getattr(des, key)[k] = cls(**{n: v[n] for n in v if n in names})
        return des
