"""Lumped (0D) gas network: chambers, pumps, valves, leaks (CONTRACTS C2/C6, PLAN §3.2).

State per chamber: amount of gas ``n`` [mol] at fixed temperature ``T`` (isothermal model; the
polytropic model is NOT implemented yet). Pressure comes from the current volume of the mesh:
``p_abs = n R T / V``. The network is advanced explicitly once per solver substep on the host
(float64, O(chambers)). Each transfer is clamped to the amount that would equalise the two
pressures, so stiff orifices never overshoot (efficiency over accuracy).

Orifice flow (air, gamma = 1.4), from RESEARCH.md §3 (verified there numerically):
  choked when p_d/p_u <= 0.5283:  mdot = 0.0404 * A * p_u / sqrt(T_u)
  subsonic:  mdot = A p_u sqrt( 2 gamma / ((gamma-1) R_s T_u) * (r^(2/gamma) - r^((gamma+1)/gamma)) )
"""
from __future__ import annotations

import math

import numpy as np

from ..contracts import GAMMA_AIR, M_AIR, R_GAS

R_SPECIFIC = R_GAS / M_AIR
CRIT = 0.5283


def orifice_mdot(a_eff, p_u, T_u, p_d, gamma=GAMMA_AIR):
    """Mass flow [kg/s] through an orifice from upstream (p_u, T_u) to downstream p_d (absolute Pa)."""
    if p_u <= p_d or a_eff <= 0:
        return 0.0
    r = p_d / p_u
    if r <= CRIT:
        return 0.0404 * a_eff * p_u / math.sqrt(T_u)
    term = 2 * gamma / ((gamma - 1) * R_SPECIFIC * T_u) * (r ** (2 / gamma) - r ** ((gamma + 1) / gamma))
    return a_eff * p_u * math.sqrt(max(term, 0.0))


class GasNetwork:
    def __init__(self, model):
        d = model.design
        self.names = list(model.chamber_names)
        self.index = {n: i for i, n in enumerate(self.names)}
        self.T = np.asarray(model.chamber_T, np.float64)
        self.p_atm = float(model.p_atm)
        V0 = model.chamber_volumes()
        self.n0 = (self.p_atm + np.asarray(model.chamber_p0)) * V0 / (R_GAS * self.T)
        self.n = self.n0.copy()
        self.V = V0.copy()
        self.mdot = np.zeros(len(self.names))
        self.pumps = list(d.pumps.values()) if d else []
        self.valves = list(d.valves.values()) if d else []
        self.leaks = list(d.leaks.values()) if d else []
        self.controls: dict = {}

    def reset(self):
        self.n = self.n0.copy()
        self.mdot[:] = 0

    # pressures -----------------------------------------------------------------------------
    def p_abs(self, V=None):
        V = self.V if V is None else V
        return self.n * R_GAS * self.T / V

    def p_gauge(self, V=None):
        return self.p_abs(V) - self.p_atm

    # explicit update -----------------------------------------------------------------------
    def advance(self, h, V):
        """Advance n by one substep of length h given current chamber volumes V."""
        self.V = np.asarray(V, np.float64)
        dn = np.zeros_like(self.n)
        RT = R_GAS * self.T
        p = self.p_abs()
        ctl = self.controls
        for pm in self.pumps:
            c = self.index[pm.chamber]
            target = ctl.get(f"chamber.{pm.chamber}.target", pm.p_max)
            scale = ctl.get(f"chamber.{pm.chamber}.pump", 1.0)
            n_target = (self.p_atm + target) * self.V[c] / RT[c]
            if pm.flow is None:                       # ideal regulator: exact target, both ways
                dn[c] += (n_target - self.n[c]) * min(scale, 1.0)
                continue
            if p[c] - self.p_atm < target and scale > 0:
                rate = scale * pm.flow * self.p_atm / RT[c]          # mol/s of free air
                dn[c] += min(rate * h, max(n_target - self.n[c], 0.0))
        for vl in self.valves:
            a, b = self.index[vl.a], self.index[vl.b]
            k = ctl.get(f"valve.{vl.id}.open", 1.0)
            if k <= 0:
                continue
            u, d = (a, b) if p[a] >= p[b] else (b, a)
            if vl.kind == "check" and (u != a or p[a] - p[b] <= vl.p_crack):
                continue
            mol = orifice_mdot(vl.a_eff * k, p[u], self.T[u], p[d]) / M_AIR * h
            n_eq = (self.n[u] * self.T[u] * self.V[d] - self.n[d] * self.T[d] * self.V[u]) / (
                self.T[u] * self.V[d] + self.T[d] * self.V[u])
            mol = min(mol, max(n_eq, 0.0))
            dn[u] -= mol
            dn[d] += mol
        for lk in self.leaks:
            c = self.index[lk.chamber]
            k = ctl.get(f"leak.{lk.id}.open", 1.0)
            mol = orifice_mdot(lk.a_eff * k, p[c], self.T[c], self.p_atm) / M_AIR * h
            mol = min(mol, max(self.n[c] - self.p_atm * self.V[c] / RT[c], 0.0))
            dn[c] -= mol
        self.n = np.maximum(self.n + dn, 1e-12)
        self.mdot = dn * M_AIR / h
        return self.n
