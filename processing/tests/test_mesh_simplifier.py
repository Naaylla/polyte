from __future__ import annotations

import numpy as np

from polyte_process.mesh.mesh_simplifier import simplify_mesh
from polyte_process.mesh.mesh_transformer import recenter_mesh
from tests.mesh_factory import make_grid_mesh


def test_simplify_reduces_to_target() -> None:
    mesh = make_grid_mesh(segments=20)
    assert mesh.triangle_count == 800
    simplified = simplify_mesh(mesh, 100, log=lambda _message: None)
    assert 0 < simplified.triangle_count <= 100
    assert simplified.vertex_count > 0
    assert simplified.uvs is not None
    assert len(simplified.uvs) == simplified.vertex_count
    assert np.isfinite(simplified.positions).all()
    assert np.isfinite(simplified.uvs).all()
    assert simplified.faces.min() >= 0
    assert simplified.faces.max() < simplified.vertex_count


def test_simplify_keeps_uv_range() -> None:
    mesh = make_grid_mesh(segments=12)
    simplified = simplify_mesh(mesh, 60, log=lambda _message: None)
    assert simplified.uvs is not None
    assert simplified.uvs.min() >= -1e-6
    assert simplified.uvs.max() <= 1.0 + 1e-6


def test_simplify_leaves_small_mesh_unchanged() -> None:
    mesh = make_grid_mesh(segments=2)
    simplified = simplify_mesh(mesh, 1000, log=lambda _message: None)
    assert simplified.triangle_count == mesh.triangle_count
    assert simplified.positions.shape == mesh.positions.shape


def test_recenter_puts_lowest_point_on_ground() -> None:
    mesh = make_grid_mesh(segments=4)
    shifted = mesh.copy()
    shifted.positions = shifted.positions + np.array([10.0, 3.0, -7.0])
    centered = recenter_mesh(shifted)
    minimum = centered.positions.min(axis=0)
    maximum = centered.positions.max(axis=0)
    assert abs(minimum[1]) < 1e-9
    assert abs((minimum[0] + maximum[0]) / 2.0) < 1e-9
    assert abs((minimum[2] + maximum[2]) / 2.0) < 1e-9
