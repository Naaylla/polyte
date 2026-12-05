from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PIL import Image

from polyte_process.console import info, warning
from polyte_process.mesh.mesh_data import MeshData

MATERIAL_NAME = "polyte_material"


@dataclass(frozen=True)
class WrittenModel:
    obj_path: Path
    mtl_path: Path
    texture_path: Path
    has_texture: bool


def write_textured_obj(
    mesh: MeshData,
    output_dir: Path,
    basename: str = "model",
    texture_source: Path | None = None,
    log=info,
) -> WrittenModel:
    if mesh.triangle_count == 0:
        raise ValueError("Cannot write an OBJ with no triangles.")
    output_dir.mkdir(parents=True, exist_ok=True)

    obj_path = output_dir / f"{basename}.obj"
    mtl_path = output_dir / f"{basename}.mtl"
    texture_path = output_dir / f"{basename}_texture.png"

    has_uvs = mesh.uvs is not None
    texture_written = _write_texture(texture_source, texture_path, log)
    map_texture = has_uvs and texture_written

    _write_mtl(mtl_path, basename, map_texture)
    _write_obj(obj_path, basename, mesh, map_texture)

    log(f"Wrote {obj_path}")
    log(f"Wrote {mtl_path}")
    if texture_written:
        log(f"Wrote {texture_path}")
    return WrittenModel(
        obj_path=obj_path,
        mtl_path=mtl_path,
        texture_path=texture_path,
        has_texture=texture_written,
    )


def _write_texture(
    texture_source: Path | None,
    destination: Path,
    log,
) -> bool:
    if texture_source is not None:
        source = Path(texture_source)
        if source.is_file():
            with Image.open(source) as opened:
                if opened.mode in ("RGBA", "LA"):
                    texture = opened.convert("RGBA")
                else:
                    texture = opened.convert("RGB")
                texture.save(destination, format="PNG", optimize=True)
            return True
        warning(f"Texture file is missing: {source}")

    warning("No texture image was found. Writing a neutral placeholder texture.")
    Image.new("RGB", (4, 4), (200, 200, 200)).save(destination, format="PNG")
    return False


def _write_mtl(mtl_path: Path, basename: str, map_texture: bool) -> None:
    lines = [
        "# Polyte material",
        f"newmtl {MATERIAL_NAME}",
        "Ka 1.000 1.000 1.000",
        "Kd 1.000 1.000 1.000",
        "Ks 0.000 0.000 0.000",
        "d 1.0",
        "illum 1",
    ]
    if map_texture:
        lines.append(f"map_Kd {basename}_texture.png")
    _write_lines(mtl_path, lines)


def _write_obj(
    obj_path: Path,
    basename: str,
    mesh: MeshData,
    map_texture: bool,
) -> None:
    lines = [
        "# Polyte low-poly scan",
        f"mtllib {basename}.mtl",
        f"o {basename}",
    ]
    for x, y, z in mesh.positions:
        lines.append(f"v {x:.6f} {y:.6f} {z:.6f}")
    if map_texture and mesh.uvs is not None:
        for u, v in mesh.uvs:
            lines.append(f"vt {u:.6f} {v:.6f}")
    lines.append(f"usemtl {MATERIAL_NAME}")
    lines.append("s off")
    for first, second, third in mesh.faces:
        if map_texture:
            lines.append(
                f"f {first + 1}/{first + 1} "
                f"{second + 1}/{second + 1} "
                f"{third + 1}/{third + 1}"
            )
        else:
            lines.append(f"f {first + 1} {second + 1} {third + 1}")
    _write_lines(obj_path, lines)


def _write_lines(path: Path, lines: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(lines))
        handle.write("\n")
