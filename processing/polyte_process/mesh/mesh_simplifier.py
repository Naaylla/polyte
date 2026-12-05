from __future__ import annotations

import numpy as np

from polyte_process.console import info
from polyte_process.mesh.mesh_cleaner import (
    MeshCleanupError,
    drop_degenerate_triangles,
)
from polyte_process.mesh.mesh_data import MeshData


def simplify_mesh(
    mesh: MeshData,
    target_triangles: int,
    log=info,
) -> MeshData:
    if target_triangles < 4:
        raise ValueError("Target triangle count must be at least 4.")
    if mesh.triangle_count <= target_triangles:
        return mesh.copy()

    log(
        f"Simplifying mesh from {mesh.triangle_count} "
        f"to {target_triangles} triangles"
    )

    optimized = _simplify_with_meshoptimizer(mesh, target_triangles)
    if optimized is not None and 0 < optimized.triangle_count <= target_triangles:
        log(f"  meshoptimizer produced {optimized.triangle_count} triangles")
        return optimized

    log("  meshoptimizer was unavailable or missed the target; using the built-in simplifier")
    clustered = _cluster_to_target(mesh, target_triangles)
    if clustered is None or clustered.triangle_count == 0:
        log("  built-in simplifier could not reduce the mesh; keeping the cleaned mesh")
        return mesh.copy()
    log(f"  built-in simplifier produced {clustered.triangle_count} triangles")
    return clustered


def _simplify_with_meshoptimizer(
    mesh: MeshData,
    target_triangles: int,
) -> MeshData | None:
    try:
        from meshoptimizer import simplify_with_attributes
    except Exception:
        return None

    try:
        indices = np.ascontiguousarray(
            mesh.faces.reshape(-1),
            dtype=np.uint32,
        )
        positions = np.ascontiguousarray(mesh.positions, dtype=np.float32)
        if mesh.uvs is None:
            uvs = np.zeros((mesh.vertex_count, 2), dtype=np.float32)
        else:
            uvs = np.ascontiguousarray(mesh.uvs, dtype=np.float32)
        weights = np.array([1.0, 1.0], dtype=np.float32)
        destination = np.zeros_like(indices)
        count = simplify_with_attributes(
            destination,
            indices,
            positions,
            uvs,
            weights,
            target_index_count=target_triangles * 3,
            target_error=1.0,
            options=0,
        )
        count = int(count)
        if count <= 0 or count % 3 != 0:
            return None
        new_faces = destination[:count].reshape(-1, 3).astype(np.int64)
        simplified = MeshData(
            positions=mesh.positions,
            faces=new_faces,
            uvs=mesh.uvs,
            texture_path=mesh.texture_path,
        ).compact()
        return drop_degenerate_triangles(simplified)
    except Exception:
        return None


def _cluster_to_target(
    mesh: MeshData,
    target_triangles: int,
) -> MeshData | None:
    low = 2
    high = 512
    best: MeshData | None = None
    while low <= high:
        resolution = (low + high) // 2
        candidate = _cluster_mesh(mesh, resolution)
        count = candidate.triangle_count
        if count == 0:
            low = resolution + 1
            continue
        if count <= target_triangles:
            if best is None or count > best.triangle_count:
                best = candidate
            low = resolution + 1
        else:
            high = resolution - 1
    return best


def _cluster_mesh(mesh: MeshData, resolution: int) -> MeshData:
    minimum = mesh.positions.min(axis=0)
    maximum = mesh.positions.max(axis=0)
    extent = float(np.max(maximum - minimum))
    if extent <= 0.0:
        return mesh.copy()

    normalized = (mesh.positions - minimum) / extent
    cells = np.floor(normalized * resolution).astype(np.int64)
    cells = np.clip(cells, 0, resolution - 1)
    _unique_cells, inverse = np.unique(
        cells,
        axis=0,
        return_inverse=True,
    )
    inverse = inverse.reshape(-1)
    cluster_count = int(inverse.max()) + 1

    counts = np.bincount(inverse, minlength=cluster_count).astype(np.float64)
    positions = np.zeros((cluster_count, 3), dtype=np.float64)
    np.add.at(positions, inverse, mesh.positions)
    positions /= counts[:, None]

    uvs: np.ndarray | None = None
    if mesh.uvs is not None:
        uvs = np.zeros((cluster_count, 2), dtype=np.float64)
        np.add.at(uvs, inverse, mesh.uvs)
        uvs /= counts[:, None]

    faces = inverse[mesh.faces]
    valid = (
        (faces[:, 0] != faces[:, 1])
        & (faces[:, 1] != faces[:, 2])
        & (faces[:, 2] != faces[:, 0])
    )
    if not valid.any():
        return MeshData(
            positions=np.zeros((0, 3), dtype=np.float64),
            faces=np.zeros((0, 3), dtype=np.int64),
            uvs=None if uvs is None else np.zeros((0, 2), dtype=np.float64),
            texture_path=mesh.texture_path,
        )
    clustered = MeshData(
        positions=positions,
        faces=faces[valid],
        uvs=uvs,
        texture_path=mesh.texture_path,
    ).compact()
    try:
        return drop_degenerate_triangles(clustered)
    except MeshCleanupError:
        return MeshData(
            positions=np.zeros((0, 3), dtype=np.float64),
            faces=np.zeros((0, 3), dtype=np.int64),
            uvs=None if uvs is None else np.zeros((0, 2), dtype=np.float64),
            texture_path=mesh.texture_path,
        )
