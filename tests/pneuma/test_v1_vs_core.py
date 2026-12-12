"""The v1 candidate must agree with the live core wherever they overlap (until G0 reconciles them)."""

import numpy as np
import pytest

import pneuma.contracts as core
import pneuma.contracts_v1 as v1
from pneuma.errors import PneumaError


@pytest.mark.parametrize("name", ["R_GAS", "M_AIR", "P_ATM", "CHAMBER_COLUMNS"])
def test_shared_constants_agree(name):
    assert getattr(core, name) == getattr(v1, name)


def test_default_step_matches_the_core():
    assert core.SolverConfig().dt == pytest.approx(v1.DEFAULT_DT)


def test_gravity_convention_agrees_with_frames():
    from pneuma.frames import to_solver

    assert np.array_equal(to_solver(v1.Scenario().gravity), [0.0, -v1.G_STD, 0.0])


def test_pneuma_error_accepts_the_cores_call_style():
    # pneuma/mesh/compile.py raises PneumaError("E-MESH-0001", "<text>") with two positional arguments
    e = PneumaError("E-MESH-0001", "tube t0: zero-length spine needs dome caps")
    assert e.code == "E-MESH-0001" and str(e) == "E-MESH-0001: tube t0: zero-length spine needs dome caps"
    assert PneumaError("E-DOC-0000", "a; b").code == "E-DOC-0000"
