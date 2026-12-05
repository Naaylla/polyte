from __future__ import annotations

import numpy as np

from polyte_process.mesh.mesh_data import MeshData


def recenter_mesh(mesh: MeshData) -> MeshData:
    if mesh.vertex_count == 0:
        raise ValueError("Cannot recenter an empty mesh.")
    minimum = mesh.positions.min(axis=0)
    maximum = mesh.positions.max(axis=0)
    center_x = (minimum[0] + maximum[0]) / 2.0
    center_z = (minimum[2] + maximum[2]) / 2.0
    offset = np.array([center_x, minimum[1], center_z], dtype=np.float64)
    return MeshData(
        positions=mesh.positions - offset,
        faces=mesh.faces,
        uvs=mesh.uvs,
        texture_path=mesh.texture_path,
    )
