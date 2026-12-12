"""Pneuma contracts, release candidate ``1.0rc1`` (A00) -- **proposal, not yet adopted by the core**.

The simulation core in use today imports the *subset* in ``pneuma.contracts`` and the document model in
``pneuma.doc`` (Tube / Shell / Flap / Membrane). This module is the complete C1-C9 set A00 proposes,
tested on its own (``tests/pneuma/test_contracts.py`` and ``pneuma.testing.conformance``). Nothing in
``pneuma/``, ``pneuma_app/`` imports it yet; how to reconcile the two (adopt, port or merge) is the G0
decision described in ``docs/pneuma/G0-review.md`` and ``docs/pneuma/adr/0001-contracts-v1.md``.

Pneuma shared contracts (C1-C9 of docs/pneuma/CONTRACTS.md), as typed code.

Rules
-----
* **Numpy only.** No ``warp``, ``scipy``, ``torch`` or ``bpy`` import here (A00-T6).
* **SI units** everywhere (C1): m, kg, s, N, Pa, K, mol, rad. ``p_gauge`` and ``p_abs`` are
  always distinct in names. The *Design* is Z-up; arrays handed to the solver are Y-up
  (see ``pneuma.frames``).
* No physics lives here. Only data definitions, (de)serialisation and cheap validation.
* Changing a contract after gate G0 needs a request in ``docs/pneuma/requests/``, a version
  bump here and an ADR.

Status: ``VERSION`` is a release candidate until the human approves gate G0.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import math
import types
import typing
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol, Union, runtime_checkable

import numpy as np

from pneuma.errors import PneumaError

#: Contracts version. ``1.0rc1`` until gate G0 is approved by the human, then ``1.0``.
VERSION = "1.0rc1"
#: Design document schema version written by ``Design.to_json``.
DESIGN_VERSION = "1.0"
#: Pneuma Solver Protocol version (optional transport, C4).
PSP_VERSION = 0

# --- C1 constants ----------------------------------------------------------------------------
R_GAS = 8.314462618  # J/(mol K), CODATA 2018
M_AIR = 0.0289647  # kg/mol, dry air (value fixed in CONTRACTS C1)
P_ATM = 101_325.0  # Pa, standard atmosphere (default, C1)
G_STD = 9.81  # m/s^2 (default gravity magnitude, C1)
DEFAULT_DT = 1.0 / 300.0  # s, solver step (value nedo is trained with, C1)

Vec3 = tuple[float, float, float]
Vec2 = tuple[float, float]
Quat = tuple[float, float, float, float]  # (w, x, y, z), unit

#: Columns of ``ReadBuffers.chambers`` (Q9). Pressure is gauge; ``mdot`` is the net mass inflow
#: (kg/s) averaged over the last ``step`` (0 after ``load``/``reset``).
CHAMBER_COLUMNS = ("p_gauge", "V", "n", "T", "mdot")

#: Sentinel chamber name for the outside world in valves/leaks (Q-ports).
ATMOSPHERE = "atmosphere"


# =================================================================================================
# Small value types (Q3)
# =================================================================================================

EntityRef = str
"""``"<kind>/<id>"`` with kind in ``panels | ribs | welds``, e.g. ``"ribs/balloon"``."""

BodyRef = str
"""Id of a rigid body driven from outside (``Controls.body_transforms``)."""

ENTITY_KINDS = ("panels", "ribs", "welds")


def entity_ref(kind: str, id_: str) -> EntityRef:
    if kind not in ENTITY_KINDS:
        raise ValueError(f"entity kind must be one of {ENTITY_KINDS}, got {kind!r}")
    return f"{kind}/{id_}"


def split_ref(ref: EntityRef) -> tuple[str, str]:
    kind, sep, id_ = ref.partition("/")
    if not sep or kind not in ENTITY_KINDS or not id_:
        raise ValueError(f"malformed entity reference {ref!r}; expected '<kind>/<id>'")
    return kind, id_


@dataclass(frozen=True)
class EdgeRef:
    """A (sub-)range of an edge of an entity, parametrised by ``t in [t0, t1]``.

    ``kind``/``index``: ``outline`` = edge ``index`` of a panel outline (vertex ``index`` to
    ``index+1``, wrapping); ``ring`` = circumferential ring at spine point ``index`` of a rib;
    ``generatrix`` = line along the spine at circumferential segment ``index`` of a rib (used by
    flaps joined to a rib, A02.5b).
    """

    entity: EntityRef
    index: int
    kind: Literal["outline", "ring", "generatrix"] = "outline"
    t0: float = 0.0
    t1: float = 1.0


@dataclass(frozen=True)
class VertexRef:
    """Point on an entity in its own parametric coordinates.

    Panel: ``(u, v)`` = pattern-space coordinates in metres. Rib: ``u`` = arc length along the
    spine in metres, ``v`` = angle around the spine in radians.
    """

    entity: EntityRef
    u: float
    v: float = 0.0


@dataclass(frozen=True)
class Transform3D:
    """Rigid pose (Z-up Design frame): translation in m and unit quaternion ``(w, x, y, z)``."""

    position: Vec3 = (0.0, 0.0, 0.0)
    rotation: Quat = (1.0, 0.0, 0.0, 0.0)

    def to_matrix(self) -> np.ndarray:
        w, x, y, z = self.rotation
        n = math.sqrt(w * w + x * x + y * y + z * z)
        if n == 0.0:
            raise ValueError("zero quaternion")
        w, x, y, z = w / n, x / n, y / n, z / n
        m = np.eye(4)
        m[:3, :3] = [
            [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
            [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
            [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
        ]
        m[:3, 3] = self.position
        return m


@dataclass(frozen=True)
class WindSpec:
    """Steady wind (C6 channels ``wind.*``). Direction is in degrees about Z (Design frame)."""

    speed: float = 0.0  # m/s
    direction_deg: float = 0.0
    gust: float = 0.0  # 0-1
    turbulence: float = 0.0  # 0-1


@dataclass(frozen=True)
class Event:
    """Timed control change in a scenario: at ``time`` set ``control`` to ``value`` (ramped)."""

    time: float  # s
    control: str  # C6 name, e.g. "chamber.c0.target"
    value: float
    ramp: float = 0.0  # s, 0 = step


@dataclass(frozen=True)
class Gas:
    """Gas content of a chamber. Give ``n_mol`` or ``p_gauge_init`` (the latter wins if both)."""

    n_mol: float | None = None
    p_gauge_init: float | None = 0.0  # Pa gauge at the initial volume
    T_K: float = 293.15
    model: Literal["isothermal", "polytropic"] = "isothermal"
    gamma: float = 1.4  # heat-capacity ratio of air, used by the polytropic model


@dataclass(frozen=True)
class Issue:
    """A validation finding: a coded, actionable message pointing to an entity."""

    code: str  # E-... or W-...
    message: str
    where: str | None = None  # EntityRef or "<section>/<id>[.field]"
    hint: str | None = None

    @property
    def is_error(self) -> bool:
        return self.code.startswith("E")


# =================================================================================================
# C2 Design
# =================================================================================================


@dataclass(frozen=True)
class Fabric:
    id: str
    kind: Literal["woven", "film", "elastomer"]
    k_warp: float  # N/m (E*t along warp)
    k_weft: float  # N/m
    k_shear: float  # N/m
    name: str = ""
    bend_warp: float = 0.0  # N, hinge stiffness (0 = no explicit bending stiffness)
    bend_weft: float = 0.0
    bend_bias: float = 0.0
    buckling_ratio: float = 1.0  # compression stiffness multiplier (CLO style); <1 = tension field
    max_strain: float | None = None  # soft limiter, e.g. 0.03
    toe_strain: float = 0.0  # "crimp" region of reduced stiffness
    density: float = 0.2  # kg/m^2 (placeholder default, override with the data sheet)
    thickness: float = 0.0005  # m (display / clearance)
    damping: float = 0.0
    friction: float = 0.6
    gas_tight: bool = True
    source: str = "TODO(source)"  # data sheet / citation; "TODO" forbidden in release presets


@dataclass(frozen=True)
class Panel:
    """Flat fabric panel (2D pattern piece)."""

    id: str
    fabric_id: str
    outline: tuple[Vec2, ...]  # polygon in metres (Beziers are sampled upstream)
    holes: tuple[tuple[Vec2, ...], ...] = ()
    grain_angle: float = 0.0  # rad, warp direction in the panel plane
    placement: Transform3D = Transform3D()  # initial 3D pose (Z-up)
    layer: int = 0  # for stacked layers / welds
    mesh_hint: float | None = None  # desired edge length, m


@dataclass(frozen=True)
class Rib:
    """Structural inflatable tube (airbeam)."""

    id: str
    fabric_id: str
    chamber_id: str
    spine: tuple[Vec3, ...]  # sampled polyline (Z-up)
    radius: tuple[float, ...]  # r(s), one per spine point
    caps: Literal["flat", "dome", "none"] = "dome"
    segments: int | None = None  # segments per ring (default from the tier)
    grain: Literal["axial", "hoop", "bias45"] = "axial"  # Q4: which way warp runs on the tube


@dataclass(frozen=True)
class Seam:
    id: str
    a: EdgeRef
    b: EdgeRef
    kind: Literal["sew", "weld", "zip"] = "sew"
    ease: float = 0.0  # intentional length difference (b relative to a), m
    stiffness: float | None = None  # N/m, None = rigid
    slip: bool = False  # sliding seam (drop-stitch tethers)


@dataclass(frozen=True)
class Weld:
    """Weld line between two layers; defines chamber boundaries (Q2)."""

    id: str
    a: EdgeRef
    b: EdgeRef
    width: float = 0.0  # m (0 = line weld)
    chambers: tuple[str, ...] = ()  # chambers this weld separates/bounds


@dataclass(frozen=True)
class Chamber:
    id: str
    gas: Gas
    members: tuple[EntityRef, ...] = ()  # panels/ribs/welds that enclose it (A02 checks closure)
    name: str = ""


@dataclass(frozen=True)
class Pump:
    id: str
    chamber_id: str
    flow: float | None = None  # m^3/s free-flow volumetric rate
    p_max: float | None = None  # Pa gauge stall pressure
    curve: tuple[Vec2, ...] | None = None  # (p_gauge, flow) points


@dataclass(frozen=True)
class Valve:
    id: str
    a: str  # chamber id or "atmosphere"
    b: str
    a_eff: float  # effective orifice area, m^2
    kind: Literal["open", "check", "relief"] = "open"
    p_crack: float = 0.0  # Pa, opening differential for check/relief


@dataclass(frozen=True)
class Leak:
    id: str
    chamber_id: str
    a_eff: float  # m^2


@dataclass(frozen=True)
class Tether:
    id: str
    a: VertexRef
    b: VertexRef
    rest_length: float  # m
    k: float  # N/m
    tension_only: bool = True


@dataclass(frozen=True)
class Anchor:
    id: str
    ref: EdgeRef | VertexRef
    target: Vec3 | BodyRef  # world point (Z-up) or a driven body
    stiffness: float | None = None  # N/m, None = rigid


@dataclass(frozen=True)
class Collider:
    """Analytic collider. ``params`` by shape (Design frame, Z-up): plane ``normal, offset``;
    sphere ``center, radius``; box ``center, half_extents``; mesh ``path``."""

    id: str
    shape: Literal["plane", "sphere", "box", "mesh"]
    params: dict[str, Any] = field(default_factory=dict)
    friction: float = 0.6


@dataclass(frozen=True)
class Scenario:
    gravity: Vec3 = (0.0, 0.0, -G_STD)
    atmosphere: float = P_ATM  # Pa absolute
    wind: WindSpec | None = None
    events: tuple[Event, ...] = ()


@dataclass(frozen=True)
class Design:
    """The user's document: pure data, JSON-serialisable, no Blender references (C2).

    Dict fields map ``id -> entity`` and are to be treated as immutable (use patches/replace).
    """

    version: str = DESIGN_VERSION
    units: Literal["SI"] = "SI"
    fabrics: dict[str, Fabric] = field(default_factory=dict)
    panels: dict[str, Panel] = field(default_factory=dict)
    ribs: dict[str, Rib] = field(default_factory=dict)
    seams: dict[str, Seam] = field(default_factory=dict)
    welds: dict[str, Weld] = field(default_factory=dict)
    chambers: dict[str, Chamber] = field(default_factory=dict)
    pumps: dict[str, Pump] = field(default_factory=dict)
    valves: dict[str, Valve] = field(default_factory=dict)
    leaks: dict[str, Leak] = field(default_factory=dict)
    tethers: dict[str, Tether] = field(default_factory=dict)
    anchors: dict[str, Anchor] = field(default_factory=dict)
    colliders: dict[str, Collider] = field(default_factory=dict)
    scenario: Scenario = Scenario()

    # -- serialisation -----------------------------------------------------------------------
    def to_json(self, indent: int | None = None) -> str:
        """Canonical JSON (sorted keys). ``from_json(to_json(d)) == d``."""
        return _dumps(_encode(self), indent=indent)

    @staticmethod
    def from_json(s: str) -> Design:
        try:
            data = json.loads(s)
        except json.JSONDecodeError as exc:
            raise PneumaError("E-DOC-0904", detail=f"not valid JSON ({exc})") from exc
        if not isinstance(data, dict):
            raise PneumaError("E-DOC-0904", detail="top level must be an object")
        _check_doc_version(data.get("version", DESIGN_VERSION))
        design = _decode(Design, data, "design")
        assert isinstance(design, Design)
        return design

    def content_hash(self) -> str:
        """SHA-256 of the canonical JSON after a typed round trip (so ``2`` and ``2.0`` agree)."""
        normalised = _dumps(_encode(_decode(Design, json.loads(self.to_json()), "design")))
        return hashlib.sha256(normalised.encode("utf-8")).hexdigest()

    # -- validation --------------------------------------------------------------------------
    def validate(self) -> list[Issue]:
        """Structural validation: ids, references, ranges. Deeper checks live in A01/A02."""
        return _validate_design(self)


def _check_doc_version(version: Any) -> None:
    try:
        major = int(str(version).split(".")[0])
    except ValueError as exc:
        raise PneumaError("E-DOC-0904", detail=f"unreadable version {version!r}") from exc
    if major > int(DESIGN_VERSION.split(".")[0]):
        raise PneumaError(
            "E-DOC-0904",
            detail=f"document version {version} is newer than this program ({DESIGN_VERSION}); update Pneuma",
        )


def _validate_design(d: Design) -> list[Issue]:
    out: list[Issue] = []

    def err(code: str, where: str, **ctx: object) -> None:
        out.append(Issue(code, PneumaError(code, **ctx).message, where))

    sections: dict[str, dict[str, Any]] = {
        "fabrics": d.fabrics, "panels": d.panels, "ribs": d.ribs, "seams": d.seams,
        "welds": d.welds, "chambers": d.chambers, "pumps": d.pumps, "valves": d.valves,
        "leaks": d.leaks, "tethers": d.tethers, "anchors": d.anchors, "colliders": d.colliders,
    }  # fmt: skip
    for sec, items in sections.items():
        for key, item in items.items():
            if item.id != key:
                err("E-DOC-0902", f"{sec}/{key}", key=key, id=item.id)

    def ref_ok(ref: str) -> bool:
        try:
            kind, id_ = split_ref(ref)
        except ValueError:
            return False
        return id_ in sections[kind]

    def need(ok: bool, where: str, what: str) -> None:
        if not ok:
            err("E-DOC-0901", where, what=what)

    def positive(value: float | None, where: str, field_: str, *, allow_zero: bool = False) -> None:
        if value is None:
            return
        bad = value < 0 if allow_zero else value <= 0
        if bad or not math.isfinite(value):
            err("E-DOC-0903", where, field=field_, detail=f"{value} must be {'>= 0' if allow_zero else '> 0'}")

    for f in d.fabrics.values():
        w = f"fabrics/{f.id}"
        for name in ("k_warp", "k_weft", "k_shear", "density", "thickness"):
            positive(getattr(f, name), w, name)
        for name in ("bend_warp", "bend_weft", "bend_bias", "damping", "friction", "toe_strain"):
            positive(getattr(f, name), w, name, allow_zero=True)
        positive(f.max_strain, w, "max_strain")
        if not 0.0 <= f.buckling_ratio <= 1.0:
            err("E-DOC-0903", w, field="buckling_ratio", detail=f"{f.buckling_ratio} must be in [0, 1]")
        if f.source.startswith("TODO"):
            out.append(Issue("W-DOC-0901", PneumaError("W-DOC-0901", id=f.id).message, w))
    for p in d.panels.values():
        w = f"panels/{p.id}"
        need(p.fabric_id in d.fabrics, w, f"fabric {p.fabric_id!r}")
        if len(p.outline) < 3:
            err("E-DOC-0903", w, field="outline", detail="needs at least 3 points")
    for r in d.ribs.values():
        w = f"ribs/{r.id}"
        need(r.fabric_id in d.fabrics, w, f"fabric {r.fabric_id!r}")
        need(r.chamber_id in d.chambers, w, f"chamber {r.chamber_id!r}")
        if len(r.spine) < 2:
            err("E-DOC-0903", w, field="spine", detail="needs at least 2 points")
        if len(r.radius) != len(r.spine):
            err("E-DOC-0903", w, field="radius", detail=f"{len(r.radius)} values for {len(r.spine)} spine points")
        for rad in r.radius:
            positive(rad, w, "radius")
    for s in (*d.seams.values(), *d.welds.values()):
        w = f"{'seams' if isinstance(s, Seam) else 'welds'}/{s.id}"
        need(ref_ok(s.a.entity), w, f"entity {s.a.entity!r}")
        need(ref_ok(s.b.entity), w, f"entity {s.b.entity!r}")
    for c in d.chambers.values():
        w = f"chambers/{c.id}"
        if not c.members:
            err("E-DOC-0905", w, id=c.id)
        for m in c.members:
            need(ref_ok(m), w, f"member {m!r}")
        positive(c.gas.T_K, w, "gas.T_K")
        positive(c.gas.n_mol, w, "gas.n_mol", allow_zero=False)
    for pu in d.pumps.values():
        need(pu.chamber_id in d.chambers, f"pumps/{pu.id}", f"chamber {pu.chamber_id!r}")
    for lk in d.leaks.values():
        w = f"leaks/{lk.id}"
        need(lk.chamber_id in d.chambers, w, f"chamber {lk.chamber_id!r}")
        positive(lk.a_eff, w, "a_eff")
    for va in d.valves.values():
        w = f"valves/{va.id}"
        for end in (va.a, va.b):
            need(end == ATMOSPHERE or end in d.chambers, w, f"chamber {end!r}")
        positive(va.a_eff, w, "a_eff")
    for t in d.tethers.values():
        w = f"tethers/{t.id}"
        need(ref_ok(t.a.entity) and ref_ok(t.b.entity), w, "tether end entity")
        positive(t.rest_length, w, "rest_length")
        positive(t.k, w, "k")
    for a in d.anchors.values():
        need(ref_ok(a.ref.entity), f"anchors/{a.id}", f"entity {a.ref.entity!r}")
    return out


# =================================================================================================
# JSON codec (typed, generic over the dataclasses above)
# =================================================================================================


def _dumps(obj: Any, indent: int | None = None) -> str:
    try:
        if indent is None:
            return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False)
        return json.dumps(obj, sort_keys=True, indent=indent, allow_nan=False)
    except ValueError as exc:  # NaN / inf
        raise PneumaError("E-DOC-0903", field="(document)", detail=f"non-finite number ({exc})") from exc


def _encode(obj: Any) -> Any:
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        return {f.name: _encode(getattr(obj, f.name)) for f in dataclasses.fields(obj)}
    if isinstance(obj, dict):
        return {str(k): _encode(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_encode(v) for v in obj]
    if isinstance(obj, (bool, str)) or obj is None:
        return obj
    if isinstance(obj, (int, np.integer)):
        return int(obj)
    if isinstance(obj, (float, np.floating)):
        return float(obj)
    raise TypeError(f"cannot serialise {type(obj).__name__} in a Design")


_HINTS: dict[type, dict[str, Any]] = {}


def _hints(cls: type) -> dict[str, Any]:
    if cls not in _HINTS:
        _HINTS[cls] = typing.get_type_hints(cls)
    return _HINTS[cls]


def _fail(path: str, detail: str) -> PneumaError:
    return PneumaError("E-DOC-0904", detail=f"{path}: {detail}")


def _decode(tp: Any, data: Any, path: str) -> Any:  # noqa: C901 - one switch, kept flat on purpose
    origin = typing.get_origin(tp)
    args = typing.get_args(tp)
    if tp is Any:
        return _freeze(data)
    if origin is Union or origin is types.UnionType:
        options = [a for a in args if a is not type(None)]
        if data is None:
            if len(options) < len(args):
                return None
            raise _fail(path, "null is not allowed here")
        return _decode(options[0], data, path) if len(options) == 1 else _decode_union(options, data, path)
    if origin is Literal:
        if data not in args:
            raise _fail(path, f"{data!r} is not one of {list(args)}")
        return data
    if dataclasses.is_dataclass(tp):
        return _decode_dataclass(tp, data, path)
    if origin is dict:
        if not isinstance(data, dict):
            raise _fail(path, "expected an object")
        vt = args[1] if len(args) == 2 else Any
        out = {}
        for k, v in data.items():
            if (
                dataclasses.is_dataclass(vt)
                and isinstance(v, dict)
                and "id" in _hints(vt)
                and "id" not in v
            ):
                v = {**v, "id": k}  # the key is the id (compact JSON, as in CONTRACTS C2)
            out[str(k)] = _decode(vt, v, f"{path}.{k}")
        return out
    if origin in (tuple, list):
        if not isinstance(data, (list, tuple)):
            raise _fail(path, "expected an array")
        if origin is tuple and args and args[-1] is not Ellipsis:
            if len(data) != len(args):
                raise _fail(path, f"expected {len(args)} items, got {len(data)}")
            return tuple(_decode(a, v, f"{path}[{i}]") for i, (a, v) in enumerate(zip(args, data)))
        item = args[0] if args else Any
        return tuple(_decode(item, v, f"{path}[{i}]") for i, v in enumerate(data))
    if tp is bool:
        if not isinstance(data, bool):
            raise _fail(path, "expected true/false")
        return data
    if tp is int:
        if isinstance(data, bool) or not isinstance(data, int):
            raise _fail(path, "expected an integer")
        return data
    if tp is float:
        if isinstance(data, bool) or not isinstance(data, (int, float)):
            raise _fail(path, "expected a number")
        return float(data)
    if tp is str:
        if not isinstance(data, str):
            raise _fail(path, "expected a string")
        return data
    if tp is dict:
        return _freeze(data)
    raise TypeError(f"unsupported type in codec: {tp!r}")


def _decode_dataclass(tp: type, data: Any, path: str) -> Any:
    if not isinstance(data, dict):
        raise _fail(path, "expected an object")
    hints = _hints(tp)
    flds = {f.name: f for f in dataclasses.fields(tp)}
    unknown = sorted(set(data) - set(flds))
    if unknown:
        raise _fail(path, f"unknown field(s) {unknown} for {tp.__name__}")
    kwargs = {}
    for name, f in flds.items():
        if name in data:
            kwargs[name] = _decode(hints[name], data[name], f"{path}.{name}")
        elif f.default is dataclasses.MISSING and f.default_factory is dataclasses.MISSING:
            raise _fail(path, f"missing required field {name!r} of {tp.__name__}")
    return tp(**kwargs)


def _decode_union(options: list[Any], data: Any, path: str) -> Any:
    if isinstance(data, dict):
        for opt in options:
            if dataclasses.is_dataclass(opt):
                flds = dataclasses.fields(opt)
                names = {f.name for f in flds}
                required = {
                    f.name for f in flds
                    if f.default is dataclasses.MISSING and f.default_factory is dataclasses.MISSING
                }  # fmt: skip
                if required <= set(data) <= names:
                    return _decode_dataclass(opt, data, path)
    elif isinstance(data, (list, tuple)):
        for opt in options:
            if typing.get_origin(opt) in (tuple, list):
                return _decode(opt, data, path)
    elif isinstance(data, str):
        if str in options:
            return data
    elif isinstance(data, (int, float)) and not isinstance(data, bool):
        if float in options:
            return float(data)
    raise _fail(path, f"value does not match any of {[getattr(o, '__name__', str(o)) for o in options]}")


def _freeze(x: Any) -> Any:
    """JSON value -> immutable-ish python (lists become tuples) so round trips compare equal."""
    if isinstance(x, list):
        return tuple(_freeze(v) for v in x)
    if isinstance(x, dict):
        return {k: _freeze(v) for k, v in x.items()}
    return x


# =================================================================================================
# C8 Tier
# =================================================================================================


@dataclass(frozen=True)
class Tier:
    name: Literal["draft", "interactive", "reference"]
    target_fps: float  # 0 = offline
    max_vertices: int
    substeps: int
    iterations: int
    tol: float | None
    ring_segments: int
    edge_length_scale: float  # relative meshing coarseness (tuning knob, not physical)
    optimizer: Literal["vbd", "vbd-cheby", "nedo", "vbd+newton"]
    aero: Literal["off", "newtonian", "vsm", "bem"]
    gas: Literal["isothermal", "polytropic", "polytropic+pipes"]
    self_collision: bool


#: Starting values from PLAN §4.6 (*targets to validate*, not measurements; ranges -> midpoint).
#: ``edge_length_scale``, ``tol`` of "reference" and the vertex cap of "reference" are
#: TODO(calibrate): A13 recalibrates all of these with measurements and publishes an ADR.
TIERS: dict[str, Tier] = {
    "draft": Tier("draft", 60.0, 5_000, 2, 6, None, 8, 2.0, "vbd-cheby", "newtonian", "isothermal", False),
    "interactive": Tier("interactive", 30.0, 20_000, 5, 20, None, 14, 1.0, "vbd", "newtonian", "polytropic", False),
    "reference": Tier("reference", 0.0, 1_000_000, 5, 30, 1e-4, 24, 0.5, "vbd+newton", "vsm", "polytropic+pipes", False),
}  # fmt: skip


# =================================================================================================
# C3 SimModel (compiled arrays, SoA)
# =================================================================================================


@dataclass
class ChamberTable:
    """Per-chamber gas parameters, solver units. All arrays have shape ``(C,)``."""

    names: tuple[str, ...]
    n_mol: np.ndarray  # f64
    T_K: np.ndarray  # f64
    gamma: np.ndarray  # f64
    polytropic: np.ndarray  # bool
    p_atm: np.ndarray  # f64, Pa absolute


@dataclass
class PortTable:
    """Pumps, valves and leaks, flat, shape ``(P,)``. ``ch_b = -1`` means the atmosphere."""

    names: tuple[str, ...]
    kind: np.ndarray  # i8: 0 pump, 1 valve, 2 leak
    ch_a: np.ndarray  # i32
    ch_b: np.ndarray  # i32
    a_eff: np.ndarray  # f64, m^2 (valve/leak)
    flow: np.ndarray  # f64, m^3/s (pump), nan = unused
    p_max: np.ndarray  # f64, Pa gauge (pump), nan = unused
    p_crack: np.ndarray  # f64, Pa
    valve_kind: np.ndarray  # i8: 0 open, 1 check, 2 relief


@dataclass
class FabricTable:
    """Fabric parameters in solver units, shape ``(K,)`` each (``max_strain`` nan = none)."""

    names: tuple[str, ...]
    k_warp: np.ndarray
    k_weft: np.ndarray
    k_shear: np.ndarray
    bend_warp: np.ndarray
    bend_weft: np.ndarray
    bend_bias: np.ndarray
    buckling_ratio: np.ndarray
    max_strain: np.ndarray
    toe_strain: np.ndarray
    density: np.ndarray
    damping: np.ndarray
    friction: np.ndarray


@dataclass
class ColliderTable:
    """Analytic colliders (Y-up). ``params (K, 8)`` f32: plane ``(nx,ny,nz,d,0..)``,
    sphere ``(cx,cy,cz,r,0..)``, box ``(cx,cy,cz,hx,hy,hz,0,0)``. ``kind``: 0 plane, 1 sphere, 2 box."""

    names: tuple[str, ...]
    kind: np.ndarray  # i8
    params: np.ndarray  # (K, 8) f32
    friction: np.ndarray  # (K,) f32


# name -> (shape template, dtype). Dimensions: N vertices, F faces, H hinges, S stitches,
# T tethers, M chamber-face incidences; ints are literal sizes.
_SIMMODEL_SPEC: dict[str, tuple[tuple[Any, ...], Any]] = {
    "x0": (("N", 3), np.float32), "v0": (("N", 3), np.float32), "mass": (("N",), np.float32),
    "pinned": (("N",), np.bool_), "faces": (("F", 3), np.int32), "face_fabric": (("F",), np.int32),
    "face_grain": (("F", 2), np.float32), "face_dminv": (("F", 2, 2), np.float32),
    "face_area0": (("F",), np.float32), "face_rest2d": (("F", 3, 2), np.float32),
    "face_panel": (("F",), np.int32), "hinge_idx": (("H", 4), np.int32),
    "hinge_w": (("H",), np.float32), "hinge_rest": (("H",), np.float32),
    "stitch_idx": (("S", 3), np.int32), "stitch_r": (("S",), np.float32),
    "stitch_k": (("S",), np.float32), "tether_idx": (("T", 2), np.int32),
    "tether_l0": (("T",), np.float32), "tether_k": (("T",), np.float32),
    "tether_to": (("T",), np.bool_), "ch_face": (("M",), np.int32), "ch_id": (("M",), np.int32),
    "ch_sign": (("M",), np.int8),
}  # fmt: skip


@dataclass
class SimModel:
    """Compiled model (C3), produced by A02 ``compile_design``; arrays are solver-frame (Y-up).

    Q1: vertices of conforming seams/welds are **merged**; per-face rest coordinates
    (``face_rest2d``, ``face_panel``) replace the per-vertex ``rest2d``/``panel_id`` of the draft.
    ``ease`` lives in the rest edge lengths of each face. ``face_dminv`` is kept.
    """

    x0: np.ndarray
    v0: np.ndarray
    mass: np.ndarray
    pinned: np.ndarray
    faces: np.ndarray
    face_fabric: np.ndarray
    face_grain: np.ndarray
    face_dminv: np.ndarray
    face_area0: np.ndarray
    face_rest2d: np.ndarray  # (F,3,2): rest coordinates of each face corner, in its panel's 2D space
    face_panel: np.ndarray  # (F,) index into component_names
    hinge_idx: np.ndarray
    hinge_w: np.ndarray
    hinge_rest: np.ndarray
    stitch_idx: np.ndarray
    stitch_r: np.ndarray
    stitch_k: np.ndarray
    tether_idx: np.ndarray
    tether_l0: np.ndarray
    tether_k: np.ndarray
    tether_to: np.ndarray
    ch_face: np.ndarray  # incidence chamber-face with sign: V_c = sum sign * V_f
    ch_id: np.ndarray
    ch_sign: np.ndarray
    chambers: ChamberTable
    ports: PortTable
    fabrics: FabricTable
    colliders: ColliderTable
    component_names: tuple[str, ...] = ()  # EntityRef per ``face_panel`` index
    # Adjacency for per-vertex solvers (VBD); A02 always fills these, test fixtures may not.
    vert_row_ptr: np.ndarray | None = None
    vert_face: np.ndarray | None = None
    vert_hinge: np.ndarray | None = None
    vert_stitch: np.ndarray | None = None
    color: np.ndarray | None = None
    graph_nbr: np.ndarray | None = None
    graph_ptr: np.ndarray | None = None
    meta: dict[str, Any] = field(default_factory=dict)

    @property
    def n_vertices(self) -> int:
        return int(self.x0.shape[0])

    @property
    def n_faces(self) -> int:
        return int(self.faces.shape[0])

    @property
    def n_chambers(self) -> int:
        return len(self.chambers.names)

    def check_shapes(self) -> list[Issue]:
        """Cheap structural check of shapes, dtypes and index ranges (A02 adds geometry checks)."""
        issues: list[Issue] = []
        dims = {
            "N": self.x0.shape[0] if self.x0.ndim else -1,
            "F": self.faces.shape[0] if self.faces.ndim else -1,
            "H": self.hinge_idx.shape[0] if self.hinge_idx.ndim else -1,
            "S": self.stitch_idx.shape[0] if self.stitch_idx.ndim else -1,
            "T": self.tether_idx.shape[0] if self.tether_idx.ndim else -1,
            "M": self.ch_face.shape[0] if self.ch_face.ndim else -1,
        }

        def bad(name: str, detail: str) -> None:
            code = "E-MESH-0403"
            issues.append(Issue(code, PneumaError(code, field=name, detail=detail).message, f"simmodel.{name}"))

        for name, (shape, dtype) in _SIMMODEL_SPEC.items():
            arr = getattr(self, name)
            want = tuple(dims[s] if isinstance(s, str) else s for s in shape)
            if not isinstance(arr, np.ndarray) or arr.shape != want:
                bad(name, f"shape {getattr(arr, 'shape', None)} != {want}")
            elif arr.dtype != np.dtype(dtype):
                bad(name, f"dtype {arr.dtype} != {np.dtype(dtype)}")
        if not issues:
            n, c = dims["N"], self.n_chambers
            for name, hi in (("faces", n), ("hinge_idx", n), ("stitch_idx", n), ("tether_idx", n)):
                arr = getattr(self, name)
                if arr.size and (arr.min() < 0 or arr.max() >= hi):
                    bad(name, f"index out of range [0, {hi})")
            if self.ch_face.size and (self.ch_face.min() < 0 or self.ch_face.max() >= dims["F"]):
                bad("ch_face", "face index out of range")
            if self.ch_id.size and (self.ch_id.min() < 0 or self.ch_id.max() >= c):
                bad("ch_id", "chamber index out of range")
            if self.face_panel.size and self.component_names and self.face_panel.max() >= len(self.component_names):
                bad("face_panel", "index beyond component_names")
        return issues

    def require_adjacency(self) -> None:
        """Raise if the per-vertex adjacency needed by VBD is missing."""
        missing = [n for n in ("vert_row_ptr", "vert_face", "color") if getattr(self, n) is None]
        if missing:
            raise PneumaError("E-MESH-0403", field=",".join(missing), detail="adjacency/colouring not built (run A02 compile)")


@dataclass
class ModelMap:
    """Maps solver entities back to the Design for picking, colour maps, export, incremental edits."""

    entities: tuple[EntityRef, ...]
    vert_entity: np.ndarray  # (N,) i32 index into ``entities`` (-1 = shared by several)
    vert_uv: np.ndarray  # (N, 2) f32, parametric coordinates (as VertexRef)
    face_entity: np.ndarray  # (F,) i32
    face_uv: np.ndarray  # (F, 2) f32 face centre in parametric coordinates


# =================================================================================================
# C4 SolverBackend
# =================================================================================================


@dataclass(frozen=True)
class SolverConfig:
    tier: Tier = TIERS["interactive"]
    dt: float = DEFAULT_DT
    seed: int = 0
    device: str = "auto"
    backend: str = "vbd-warp"


@dataclass(frozen=True)
class StepStats:
    sim_time: float  # s
    wall_ms: float
    iterations: int
    residual: float
    max_strain: float  # max linear stretch over faces, 1.0 = rest
    #: per chamber id: relative distance of the chamber volume from the volume implied by the
    #: current target pressure at the current n, T (0 without target). A diagnostic, not a law.
    volume_error: dict[str, float] = field(default_factory=dict)


@dataclass(frozen=True)
class Caps:
    name: str
    device: str  # "cpu", "cuda:0", ...
    max_vertices: int
    features: tuple[str, ...] = ()  # e.g. "self_collision", "aero", "hessian", "graph_capture"


@dataclass
class StateSnapshot:
    """Restorable state of a backend (solver frame)."""

    positions: np.ndarray  # (N,3) f32
    velocities: np.ndarray  # (N,3) f32
    sim_time: float = 0.0
    chamber_n: np.ndarray | None = None  # (C,) f64 moles
    extra: dict[str, Any] = field(default_factory=dict)

    def copy(self) -> StateSnapshot:
        return StateSnapshot(
            self.positions.copy(),
            self.velocities.copy(),
            self.sim_time,
            None if self.chamber_n is None else self.chamber_n.copy(),
            dict(self.extra),
        )


@dataclass
class Controls:
    """What the outside world sets (Q5). C6 names in ``values``.

    Semantics: **latest wins per key**. A backend merges each new ``Controls`` into its current
    one with :meth:`merged_with`: keys of the newer ``values`` override, other keys are kept;
    ``pin_targets``/``body_transforms`` replace the old ones when not ``None``.
    """

    values: dict[str, float] = field(default_factory=dict)
    pin_targets: np.ndarray | None = None  # (N,3) f32 solver frame; only rows of pinned vertices are used
    body_transforms: dict[str, Transform3D] | None = None

    def merged_with(self, newer: Controls) -> Controls:
        return Controls(
            {**self.values, **newer.values},
            newer.pin_targets if newer.pin_targets is not None else self.pin_targets,
            newer.body_transforms if newer.body_transforms is not None else self.body_transforms,
        )


@dataclass
class ReadBuffers:
    """Caller-owned output buffers; ``SolverBackend.read`` fills them without allocating (Q9)."""

    positions: np.ndarray  # (N,3) f32
    velocities: np.ndarray | None = None  # (N,3) f32
    face_strain: np.ndarray | None = None  # (F,) f32, >= 1 = stretch
    face_tension: np.ndarray | None = None  # (F,2) f32, principal N/m
    chambers: np.ndarray | None = None  # (C, len(CHAMBER_COLUMNS)) f64

    @staticmethod
    def allocate(n_vertices: int, n_faces: int, n_chambers: int, *, velocities: bool = True,
                 strain: bool = True, tension: bool = True, chambers: bool = True) -> ReadBuffers:  # fmt: skip
        return ReadBuffers(
            np.zeros((n_vertices, 3), np.float32),
            np.zeros((n_vertices, 3), np.float32) if velocities else None,
            np.ones(n_faces, np.float32) if strain else None,
            np.zeros((n_faces, 2), np.float32) if tension else None,
            np.zeros((n_chambers, len(CHAMBER_COLUMNS)), np.float64) if chambers else None,
        )

    @staticmethod
    def for_model(model: SimModel, **kw: bool) -> ReadBuffers:
        return ReadBuffers.allocate(model.n_vertices, model.n_faces, model.n_chambers, **kw)


@runtime_checkable
class SolverBackend(Protocol):
    """Backend contract (C4). ``step(dt, substeps)``: ``dt`` is the **total** interval, split into
    ``substeps`` equal sub-steps (Q9). ``set_controls`` is thread-safe, latest wins per key (Q5)."""

    name: str

    def capabilities(self) -> Caps: ...
    def load(self, model: SimModel, cfg: SolverConfig) -> None: ...
    def reset(self, snapshot: StateSnapshot | None = None) -> None: ...
    def snapshot(self) -> StateSnapshot: ...  # Q11: needed by Session.snapshot/restore (A09.1)
    def set_controls(self, c: Controls) -> None: ...
    def step(self, dt: float, substeps: int = 1) -> StepStats: ...
    def read(self, out: ReadBuffers) -> None: ...
    def solve_equilibrium(self, tol: float, max_iters: int) -> StepStats: ...
    def close(self) -> None: ...


# =================================================================================================
# C5 EnergyTerm
# =================================================================================================


@runtime_checkable
class EnergyTerm(Protocol):
    """Energy plug-in (C5). Arrays are backend arrays (numpy, warp or torch) in the solver frame."""

    name: str

    def bind(self, model: SimModel, device: str) -> None: ...
    def value(self, x: Any) -> float: ...
    def grad_scatter(self, x: Any, grad: Any) -> None: ...  # grad += dE/dx
    def vertex_terms(self, x: Any, out_g: Any, out_H: Any) -> None: ...  # per-vertex g (3), H (3x3, PSD)
    def element_stress(self, x: Any, out_strain: Any, out_tension: Any) -> None: ...  # optional, for maps


# =================================================================================================
# C7 Golden scenes
# =================================================================================================


@dataclass(frozen=True)
class Expectation:
    """Expected metric: a value (or callable ``Design -> value``) and a relative tolerance per tier."""

    value: float | Callable[[Design], float]
    rel_tol: dict[str, float]  # tier name -> relative tolerance


@dataclass(frozen=True)
class GoldenScene:
    id: str  # "G01"
    build: Callable[[Tier], Design]
    run: Callable[[SolverBackend, Design, Tier], dict[str, float]]
    expected: dict[str, Expectation]


# =================================================================================================
# Q10 Session commands (API shared by UI, CLI, tests and the optional Blender front-end)
# =================================================================================================

#: command -> {argument: (json type, required)}. JSON types: string number integer boolean object array.
#: ``apply_patch`` carries ``ops``: a subset of RFC 6902 JSON Patch against the Design JSON
#: (``add``/``replace``/``remove`` with ``path`` like ``/fabrics/nylon/k_warp``); A01 produces and applies them.
COMMANDS: dict[str, dict[str, tuple[str, bool]]] = {
    "load": {"path": ("string", False), "design": ("object", False)},
    "save": {"path": ("string", True)},
    "apply_patch": {"ops": ("array", True)},
    "set_controls": {"values": ("object", True)},
    "run": {"fps": ("number", False)},
    "pause": {},
    "reset": {"snapshot": ("boolean", False)},
    "pick": {"origin": ("array", True), "direction": ("array", True)},
    "get_frame": {},
    "get_design": {},
    "undo": {},
    "redo": {},
}  # fmt: skip

_JSON_TYPES: dict[str, tuple[type, ...]] = {
    "string": (str,), "number": (int, float), "integer": (int,), "boolean": (bool,),
    "object": (dict,), "array": (list, tuple),
}  # fmt: skip


def validate_command(msg: Any) -> list[Issue]:
    """Validate one command message ``{"cmd": str, "args": {...}}`` against :data:`COMMANDS`."""
    if not isinstance(msg, dict) or not isinstance(msg.get("cmd"), str):
        return [Issue("E-CMD-0001", PneumaError("E-CMD-0001", detail="expected an object with a string 'cmd'").message)]
    cmd = msg["cmd"]
    if cmd not in COMMANDS:
        return [Issue("E-CMD-0002", PneumaError("E-CMD-0002", cmd=cmd, known=", ".join(sorted(COMMANDS))).message, cmd)]
    args = msg.get("args", {})
    if not isinstance(args, dict):
        return [Issue("E-CMD-0001", PneumaError("E-CMD-0001", detail="'args' must be an object").message, cmd)]
    schema = COMMANDS[cmd]
    issues: list[Issue] = []

    def add(detail: str) -> None:
        issues.append(Issue("E-CMD-0001", PneumaError("E-CMD-0001", detail=f"{cmd}: {detail}").message, cmd))

    for name, (jtype, required) in schema.items():
        if name not in args:
            if required:
                add(f"missing argument {name!r}")
            continue
        v = args[name]
        ok = isinstance(v, _JSON_TYPES[jtype]) and not (jtype != "boolean" and isinstance(v, bool))
        if not ok:
            add(f"argument {name!r} must be {jtype}")
    for name in args:
        if name not in schema:
            add(f"unknown argument {name!r}")
    if cmd == "load" and ("path" in args) == ("design" in args):
        add("give exactly one of 'path' or 'design'")
    return issues
