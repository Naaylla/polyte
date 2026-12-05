from __future__ import annotations

import numpy as np

from polyte_process.mesh.mesh_data import MeshData


def make_grid_mesh(segments: int = 20) -> MeshData:
    coordinates = np.linspace(0.0, 1.0, segments + 1)
    positions: list[tuple[float, float, float]] = []
    uvs: list[tuple[float, float]] = []
    for row in range(segments + 1):
        z = coordinates[row]
        for column in range(segments + 1):
            x = coordinates[column]
            height = 0.15 * np.sin(np.pi * x) * np.cos(np.pi * z)
            positions.append((x, height, z))
            uvs.append((x, z))

    faces: list[tuple[int, int, int]] = []
    stride = segments + 1
    for row in range(segments):
        for column in range(segments):
            first = row * stride + column
            second = first + 1
            third = first + stride
            fourth = third + 1
            faces.append((first, third, second))
            faces.append((second, third, fourth))

    return MeshData(
        positions=np.asarray(positions, dtype=np.float64),
        faces=np.asarray(faces, dtype=np.int64),
        uvs=np.asarray(uvs, dtype=np.float64),
    )


def make_duplicate_mesh() -> MeshData:
    positions = np.array(
        [
            [0.0, 0.0, 0.0],
            [1.0, 0.0, 0.0],
            [0.0, 1.0, 0.0],
            [1.0, 1.0, 0.0],
            [0.0, 0.0, 0.0],
        ],
        dtype=np.float64,
    )
    uvs = np.array(
        [
            [0.0, 0.0],
            [1.0, 0.0],
            [0.0, 1.0],
            [1.0, 1.0],
            [0.0, 0.0],
        ],
        dtype=np.float64,
    )
    faces = np.array([[0, 1, 2], [4, 3, 1]], dtype=np.int64)
    return MeshData(positions=positions, faces=faces, uvs=uvs)


def make_degenerate_mesh() -> MeshData:
    positions = np.array(
        [
            [0.0, 0.0, 0.0],
            [1.0, 0.0, 0.0],
            [0.0, 1.0, 0.0],
            [2.0, 0.0, 0.0],
        ],
        dtype=np.float64,
    )
    uvs = np.array(
        [[0.0, 0.0], [1.0, 0.0], [0.0, 1.0], [1.0, 0.0]],
        dtype=np.float64,
    )
    faces = np.array(
        [[0, 1, 2], [0, 0, 1], [0, 1, 3]],
        dtype=np.int64,
    )
    return MeshData(positions=positions, faces=faces, uvs=uvs)


def make_two_component_mesh() -> tuple[MeshData, int]:
    grid = make_grid_mesh(segments=4)
    main_face_count = grid.triangle_count
    offset = len(grid.positions)
    extra_positions = np.array(
        [
            [5.0, 0.0, 5.0],
            [6.0, 0.0, 5.0],
            [5.0, 1.0, 5.0],
        ],
        dtype=np.float64,
    )
    extra_uvs = np.array(
        [[0.0, 0.0], [1.0, 0.0], [0.0, 1.0]],
        dtype=np.float64,
    )
    extra_faces = np.array(
        [[offset, offset + 1, offset + 2]],
        dtype=np.int64,
    )
    positions = np.vstack((grid.positions, extra_positions))
    uvs = np.vstack((grid.uvs, extra_uvs))
    faces = np.vstack((grid.faces, extra_faces))
    return (
        MeshData(positions=positions, faces=faces, uvs=uvs),
        main_face_count,
    )
