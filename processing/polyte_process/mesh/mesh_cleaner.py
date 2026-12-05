from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from polyte_process.mesh.mesh_data import MeshData


class MeshCleanupError(RuntimeError):
    pass


@dataclass(frozen=True)
class CleanupStats:
    input_vertices: int
    input_faces: int
    merged_vertices: int
    non_degenerate_faces: int
    output_faces: int
    output_vertices: int


def clean_mesh(mesh: MeshData) -> tuple[MeshData, CleanupStats]:
    input_vertices = mesh.vertex_count
    input_faces = mesh.triangle_count

    merged = merge_duplicate_vertices(mesh)
    non_degenerate = drop_degenerate_triangles(merged)
    largest = keep_largest_connected_component(non_degenerate)

    stats = CleanupStats(
        input_vertices=input_vertices,
        input_faces=input_faces,
        merged_vertices=merged.vertex_count,
        non_degenerate_faces=non_degenerate.triangle_count,
        output_faces=largest.triangle_count,
        output_vertices=largest.vertex_count,
    )
    return largest, stats


def merge_duplicate_vertices(mesh: MeshData) -> MeshData:
    if mesh.vertex_count == 0:
        return mesh.copy()
    scale = 1_000_000.0
    keys = np.round(mesh.positions * scale).astype(np.int64)
    if mesh.uvs is not None:
        uv_keys = np.round(mesh.uvs * scale).astype(np.int64)
        keys = np.hstack((keys, uv_keys))
    _unique_keys, first_indices, inverse = np.unique(
        keys,
        axis=0,
        return_index=True,
        return_inverse=True,
    )
    inverse = inverse.reshape(-1)
    remapped_faces = inverse[mesh.faces]
    return MeshData(
        positions=mesh.positions[first_indices],
        faces=remapped_faces,
        uvs=None if mesh.uvs is None else mesh.uvs[first_indices],
        texture_path=mesh.texture_path,
    ).compact()


def drop_degenerate_triangles(
    mesh: MeshData,
    area_epsilon: float = 1e-14,
) -> MeshData:
    if mesh.triangle_count == 0:
        raise MeshCleanupError("Mesh has no triangles.")
    faces = mesh.faces
    distinct = (
        (faces[:, 0] != faces[:, 1])
        & (faces[:, 1] != faces[:, 2])
        & (faces[:, 2] != faces[:, 0])
    )
    corners = mesh.positions[faces]
    edge_one = corners[:, 1] - corners[:, 0]
    edge_two = corners[:, 2] - corners[:, 0]
    cross = np.cross(edge_one, edge_two)
    area_squared = np.einsum("ij,ij->i", cross, cross)
    keep = distinct & np.isfinite(area_squared) & (area_squared > area_epsilon)
    if not keep.any():
        raise MeshCleanupError("All triangles are degenerate.")
    return MeshData(
        positions=mesh.positions,
        faces=faces[keep],
        uvs=mesh.uvs,
        texture_path=mesh.texture_path,
    ).compact()


def keep_largest_connected_component(mesh: MeshData) -> MeshData:
    if mesh.triangle_count == 0:
        raise MeshCleanupError("Mesh has no triangles.")
    parents = np.arange(mesh.vertex_count, dtype=np.int64)

    def find(vertex: int) -> int:
        root = vertex
        while parents[root] != root:
            root = parents[root]
        while parents[vertex] != root:
            parents[vertex], vertex = root, parents[vertex]
        return root

    def union(first: int, second: int) -> None:
        first_root = find(first)
        second_root = find(second)
        if first_root != second_root:
            parents[second_root] = first_root

    for face in mesh.faces:
        union(int(face[0]), int(face[1]))
        union(int(face[1]), int(face[2]))

    face_roots = np.array(
        [find(int(face[0])) for face in mesh.faces],
        dtype=np.int64,
    )
    roots, counts = np.unique(face_roots, return_counts=True)
    if len(roots) <= 1:
        return mesh.copy()
    best_root = roots[int(np.argmax(counts))]
    kept_faces = mesh.faces[face_roots == best_root]
    return MeshData(
        positions=mesh.positions,
        faces=kept_faces,
        uvs=mesh.uvs,
        texture_path=mesh.texture_path,
    ).compact()
