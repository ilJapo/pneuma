"""A00-T4: axis conversion round trips, proper rotation, gravity."""

import numpy as np

from pneuma.frames import (
    R_TO_SOLVER,
    from_solver,
    mat_from_solver,
    mat_to_solver,
    to_solver,
    transform_to_solver,
)


def test_gravity_maps_to_minus_y():
    assert to_solver((0.0, 0.0, -9.81)) == (0.0, -9.81, 0.0)
    assert from_solver((0.0, -9.81, 0.0)) == (0.0, 0.0, -9.81)


def test_rotation_is_proper():
    assert abs(np.linalg.det(R_TO_SOLVER) - 1.0) < 1e-15
    assert np.allclose(R_TO_SOLVER @ R_TO_SOLVER.T, np.eye(3))


def test_vector_roundtrip_1000_random():
    rng = np.random.default_rng(0)
    pts = rng.normal(size=(1000, 3))
    assert np.array_equal(from_solver(to_solver(pts)), pts)
    for v in pts[:50]:
        assert from_solver(to_solver(tuple(v))) == tuple(v)


def test_dtype_preserved():
    x = np.arange(12, dtype=np.float32).reshape(4, 3)
    assert to_solver(x).dtype == np.float32


def test_handedness_preserved():
    # x cross y = z must hold in the new frame too (a mirror would break it).
    ex, ey, ez = (np.array(to_solver(np.eye(3)[i])) for i in range(3))
    assert np.allclose(np.cross(ex, ey), ez)


def test_matrix_roundtrip_and_rotation_stays_rotation():
    rng = np.random.default_rng(1)
    q, _ = np.linalg.qr(rng.normal(size=(3, 3)))
    if np.linalg.det(q) < 0:
        q[:, 0] *= -1
    m = mat_to_solver(q)
    assert np.allclose(m @ m.T, np.eye(3)) and abs(np.linalg.det(m) - 1) < 1e-12
    assert np.allclose(mat_from_solver(m), q)
    # consistency with vectors: (R q R^T)(R v) = R (q v)
    v = rng.normal(size=3)
    assert np.allclose(m @ to_solver(v), to_solver(q @ v))


def test_transform_to_solver():
    t = np.eye(4)
    t[:3, 3] = (1.0, 2.0, 3.0)
    out = transform_to_solver(t)
    assert np.allclose(out[:3, 3], to_solver((1.0, 2.0, 3.0)))


def test_bad_shapes_raise():
    import pytest

    with pytest.raises(ValueError):
        to_solver((1.0, 2.0))
    with pytest.raises(ValueError):
        to_solver(np.zeros((4, 2)))
