from __future__ import annotations

import numpy as np

from polyte_process.mesh.mesh_cleaner import (
    clean_mesh,
    drop_degenerate_triangles,
    keep_largest_connected_component,
    merge_duplicate_vertices,
)
from tests.mesh_factory import (
    make_degenerate_mesh,
    make_duplicate_mesh,
    make_grid_mesh,
    make_two_component_mesh,
)


def test_merge_duplicate_vertices() -> None:
    mesh = make_duplicate_mesh()
    merged = merge_duplicate_vertices(mesh)
    assert merged.vertex_count == 4
    assert merged.triangle_count == 2
    assert merged.uvs is not None
    assert len(merged.uvs) == merged.vertex_count


def test_drop_degenerate_triangles() -> None:
    mesh = make_degenerate_mesh()
    cleaned = drop_degenerate_triangles(mesh)
    assert cleaned.triangle_count == 1
    assert cleaned.faces[0].tolist() == [0, 1, 2]


def test_keep_largest_connected_component() -> None:
    mesh, main_face_count = make_two_component_mesh()
    largest = keep_largest_connected_component(mesh)
    assert largest.triangle_count == main_face_count
    assert largest.positions[:, 0].max() < 5.0


def test_clean_mesh_reports_counts() -> None:
    mesh = make_grid_mesh(segments=6)
    cleaned, stats = clean_mesh(mesh)
    assert cleaned.triangle_count > 0
    assert stats.input_faces == mesh.triangle_count
    assert stats.output_faces == cleaned.triangle_count
    assert stats.output_vertices == cleaned.vertex_count
    assert np.isfinite(cleaned.positions).all()
