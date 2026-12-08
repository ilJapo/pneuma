"""Ready-made designs used by tests, benchmarks and the CLI demo."""
from __future__ import annotations

import math

import numpy as np

from .doc import Anchor, Chamber, Design, Fabric, Flap, Leak, Membrane, Pump, Tube, Valve


def sphere(radius=0.2, k=2.0e4, p_gauge=2000.0, segments=24) -> Design:
    d = Design()
    d.scenario.ground = False
    d.scenario.gravity = (0.0, 0.0, 0.0)
    d.add(Fabric("film", k_warp=k, k_weft=k, k_shear=k / 2, buckling_ratio=1.0, bend=1e-6))
    d.add(Chamber("c0", p_gauge_init=p_gauge))
    d.add(Tube("ball", "film", "c0", spine=[[0, 0, 0], [0, 0, 0]], radius=radius, segments=segments))
    d.add(Pump("reg", "c0", flow=None, p_max=p_gauge))
    return d


def cylinder(radius=0.1, length=1.0, k=2.0e4, p_gauge=2000.0, segments=24) -> Design:
    d = Design()
    d.scenario.ground = False
    d.scenario.gravity = (0.0, 0.0, 0.0)
    d.add(Fabric("film", k_warp=k, k_weft=k, k_shear=k / 2, buckling_ratio=1.0, bend=1e-6))
    d.add(Chamber("c0", p_gauge_init=p_gauge))
    d.add(Tube("tube", "film", "c0", spine=[[0, 0, 0], [length, 0, 0]], radius=radius, segments=segments))
    d.add(Pump("reg", "c0", flow=None, p_max=p_gauge))
    return d


def arch_spine(span, height, y, n=24, z0=0.0):
    """Half-ellipse arch in the XZ plane at offset y (Z-up), feet at height z0."""
    t = np.linspace(math.pi, 0.0, n)
    return [[0.5 * span * math.cos(a), y, z0 + height * math.sin(a)] for a in t]


def arch_shelter(n_arches=3, span=2.0, height=1.2, spacing=0.8, radius=0.07,
                 p_target=4000.0, fabric_k=3.0e4, p_init=100.0, ease=-0.03) -> Design:
    """Guide case U7/U1: N arched air beams (one chamber each, chained by valves, pump on the
    first) connected by fabric flaps. Ends anchored to the ground.

    Material numbers are placeholders (TODO(source)): a light coated nylon-ish film."""
    d = Design()
    d.add(Fabric("beam", k_warp=fabric_k, k_weft=fabric_k, k_shear=fabric_k / 2, density=0.15,
                 bend=2e-4, buckling_ratio=0.05))
    d.add(Fabric("skin", k_warp=fabric_k / 3, k_weft=fabric_k / 3, k_shear=fabric_k / 10, density=0.08,
                 bend=5e-5, buckling_ratio=0.02))
    ys = [(i - (n_arches - 1) / 2) * spacing for i in range(n_arches)]
    for i, y in enumerate(ys):
        c = f"c{i}"
        d.add(Chamber(c, p_gauge_init=p_init))
        d.add(Tube(f"arch{i}", "beam", c, spine=arch_spine(span, height, y, z0=1.05 * radius),
                   radius=radius))   # end domes rest on the ground
        d.add(Anchor(f"a{i}s", f"arch{i}", "start"))
        d.add(Anchor(f"a{i}e", f"arch{i}", "end"))
        if i:
            d.add(Valve(f"v{i - 1}{i}", f"c{i - 1}", c, a_eff=2e-5))
            d.add(Flap(f"flap{i - 1}{i}", "skin", f"arch{i - 1}", f"arch{i}", range_a=(0.08, 0.92),
                       range_b=(0.08, 0.92), ease=ease))
    d.add(Pump("blower", "c0", flow=0.004, p_max=p_target))
    d.add(Leak("pinhole", f"c{n_arches - 1}", a_eff=2e-7))
    return d


def freeform_pavilion(p_target=3500.0, fabric_k=3.0e4, segments=None) -> Design:
    """Free-form guide case (Advanced mode): a torus ring on the ground, an arch whose radius
    varies along the spine (thick feet, thin crown), and two fabric sails between arch and ring:
    one sewn continuously, the other tied to the arch only at 5 points. Pump on the ring, valve
    ring -> arch. Materials are placeholders (TODO(source))."""
    from .shapes import shell, torus
    d = Design()
    d.add(Fabric("beam", k_warp=fabric_k, k_weft=fabric_k, k_shear=fabric_k / 2, density=0.15,
                 bend=2e-4, buckling_ratio=0.05))
    d.add(Fabric("skin", k_warp=fabric_k / 3, k_weft=fabric_k / 3, k_shear=fabric_k / 10, density=0.08,
                 bend=5e-5, buckling_ratio=0.02))
    R, r = 1.0, 0.12
    d.add(Chamber("ring", p_gauge_init=100.0))
    d.add(Chamber("arch", p_gauge_init=100.0))
    d.add(shell("ring", "beam", "ring", torus((0, 0, r), R, r, n_major=48, n_minor=12)))
    radii = [0.10, 0.085, 0.065, 0.06, 0.065, 0.085, 0.10]
    t = np.linspace(math.pi, 0.0, len(radii) * 4 - 3)
    spine = [[R * math.cos(a), 0.0, 2 * r + 0.10 + 1.3 * math.sin(a)] for a in t]
    rad = np.interp(np.linspace(0, 1, len(t)), np.linspace(0, 1, len(radii)), radii).tolist()
    d.add(Tube("arch", "beam", "arch", spine=spine, radius=rad, segments=segments))
    d.add(Anchor("arch_foot0", "arch", "start"))
    d.add(Anchor("arch_foot1", "arch", "end"))
    for k, ang in enumerate((0, 90, 180, 270)):
        a = math.radians(ang)
        d.add(Anchor(f"ring_peg{k}", "ring", point=[R * math.cos(a), R * math.sin(a), 0.0], radius=0.05))
    sp = np.asarray(spine)
    rr = np.asarray(rad)

    def arch_side(sign, lo=0.18, hi=0.82, n=12):
        idx = np.linspace(lo, hi, n) * (len(sp) - 1)
        P = np.stack([np.interp(idx, np.arange(len(sp)), sp[:, j]) for j in range(3)], 1)
        P[:, 1] += sign * np.interp(idx, np.arange(len(rr)), rr)
        return P.tolist()

    def ring_side(sign, a0=165, a1=15, n=24):
        a = np.radians(np.linspace(a0, a1, n))
        return np.stack([(R + 0.6 * r) * np.cos(a), sign * (R + 0.6 * r) * np.sin(a), np.full(n, 1.8 * r)], 1).tolist()

    d.add(Membrane("sail_sewn", "skin", "arch", arch_side(+1), "ring", ring_side(+1), ease=-0.02))
    d.add(Membrane("sail_tied", "skin", "arch", arch_side(-1), "ring", ring_side(-1),
                   attach_a=[0.0, 0.25, 0.5, 0.75, 1.0], ease=-0.02))
    d.add(Pump("blower", "ring", flow=0.004, p_max=p_target))
    d.add(Valve("ring_to_arch", "ring", "arch", a_eff=2e-5))
    return d
