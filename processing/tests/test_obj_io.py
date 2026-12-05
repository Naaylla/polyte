from __future__ import annotations

import numpy as np
from PIL import Image

from polyte_process.io.obj_writer import write_textured_obj
from polyte_process.mesh.mesh_loader import load_obj
from tests.mesh_factory import make_grid_mesh


def test_obj_writer_and_loader_round_trip(tmp_path) -> None:
    mesh = make_grid_mesh(segments=3)
    texture = tmp_path / "source_texture.png"
    Image.new("RGB", (8, 8), (20, 120, 200)).save(texture)

    written = write_textured_obj(
        mesh,
        tmp_path,
        basename="model",
        texture_source=texture,
        log=lambda _message: None,
    )
    assert written.obj_path.is_file()
    assert written.mtl_path.is_file()
    assert written.texture_path.is_file()

    loaded = load_obj(written.obj_path)
    assert loaded.vertex_count == mesh.vertex_count
    assert loaded.triangle_count == mesh.triangle_count
    assert loaded.uvs is not None
    assert loaded.texture_path is not None
    assert loaded.texture_path.name == "model_texture.png"
    expected = sorted(tuple(np.round(point, 5)) for point in mesh.positions)
    actual = sorted(tuple(np.round(point, 5)) for point in loaded.positions)
    assert actual == expected
