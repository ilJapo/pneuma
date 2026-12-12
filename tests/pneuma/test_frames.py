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
    assert np.array_equal(to_solver((0.0, 0.0, -9.81)), [0.0, -9.81, 0.0])
    assert np.array_equal(from_solver((0.0, -9.81, 0.0)), [0.0, 0.0, -9.81])


def test_rotation_is_proper():
    assert abs(np.linalg.det(R_TO_SOLVER) - 1.0) < 1e-15
    assert np.allclose(R_TO_SOLVER @ R_TO_SOLVER.T, np.eye(3))


def test_vector_roundtrip_1000_random():
    rng = np.random.default_rng(0)
    pts = rng.normal(size=(1000, 3))
    assert np.array_equal(from_solver(to_solver(pts)), pts)
    for v in pts[:50]:
        assert np.array_equal(from_solver(to_solver(tuple(v))), v)


def test_output_is_float64_whatever_the_input():
    # behaviour of the core's original implementation, which the UI bridge and the mesh compiler rely on
    x = np.arange(12, dtype=np.float32).reshape(4, 3)
    assert to_solver(x).dtype == np.float64 and from_solver(x).dtype == np.float64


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

    for bad in ((1.0, 2.0), np.zeros((4, 2))):
        with pytest.raises((ValueError, IndexError)):
            to_solver(bad)
    with pytest.raises(ValueError):
        mat_to_solver(np.zeros((2, 2)))
