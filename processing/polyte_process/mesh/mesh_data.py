from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np


@dataclass
class MeshData:
    positions: np.ndarray
    faces: np.ndarray
    uvs: np.ndarray | None = None
    texture_path: Path | None = field(default=None)

    def __post_init__(self) -> None:
        self.positions = np.asarray(self.positions, dtype=np.float64)
        self.faces = np.asarray(self.faces, dtype=np.int64)
        if self.uvs is not None:
            self.uvs = np.asarray(self.uvs, dtype=np.float64)
        if self.texture_path is not None:
            self.texture_path = Path(self.texture_path)
        self.validate()

    def validate(self) -> None:
        if self.positions.ndim != 2 or self.positions.shape[1] != 3:
            raise ValueError("Mesh positions must be an N x 3 array.")
        if self.faces.ndim != 2 or self.faces.shape[1] != 3:
            raise ValueError("Mesh faces must be an F x 3 array.")
        if self.faces.size > 0:
            if self.faces.min() < 0:
                raise ValueError("Mesh faces contain negative indices.")
            if self.faces.max() >= len(self.positions):
                raise ValueError("Mesh faces reference missing vertices.")
        if self.uvs is not None:
            if self.uvs.ndim != 2 or self.uvs.shape[1] != 2:
                raise ValueError("Mesh UVs must be an N x 2 array.")
            if len(self.uvs) != len(self.positions):
                raise ValueError("Mesh UV count must match the vertex count.")
        if not np.isfinite(self.positions).all():
            raise ValueError("Mesh positions contain non-finite values.")

    @property
    def triangle_count(self) -> int:
        return int(len(self.faces))

    @property
    def vertex_count(self) -> int:
        return int(len(self.positions))

    def copy(self) -> "MeshData":
        return MeshData(
            positions=self.positions.copy(),
            faces=self.faces.copy(),
            uvs=None if self.uvs is None else self.uvs.copy(),
            texture_path=self.texture_path,
        )

    def compact(self) -> "MeshData":
        if len(self.faces) == 0:
            return MeshData(
                positions=np.zeros((0, 3), dtype=np.float64),
                faces=np.zeros((0, 3), dtype=np.int64),
                uvs=None
                if self.uvs is None
                else np.zeros((0, 2), dtype=np.float64),
                texture_path=self.texture_path,
            )
        used = np.unique(self.faces.reshape(-1))
        remap = np.full(len(self.positions), -1, dtype=np.int64)
        remap[used] = np.arange(len(used), dtype=np.int64)
        return MeshData(
            positions=self.positions[used],
            faces=remap[self.faces],
            uvs=None if self.uvs is None else self.uvs[used],
            texture_path=self.texture_path,
        )
