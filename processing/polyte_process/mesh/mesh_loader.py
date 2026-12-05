from __future__ import annotations

from pathlib import Path

import numpy as np

from polyte_process.mesh.mesh_data import MeshData

TEXTURE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".webp", ".bmp")


class ObjParseError(ValueError):
    pass


def load_obj(path: Path) -> MeshData:
    obj_path = Path(path).expanduser().resolve()
    if not obj_path.is_file():
        raise FileNotFoundError(f"OBJ file does not exist: {obj_path}")

    positions: list[tuple[float, float, float]] = []
    texture_coords: list[tuple[float, float]] = []
    unified_positions: list[tuple[float, float, float]] = []
    unified_uvs: list[tuple[float, float]] = []
    unified_lookup: dict[tuple[int, int], int] = {}
    triangles: list[tuple[int, int, int]] = []
    material_libraries: list[str] = []

    with obj_path.open("r", encoding="utf-8", errors="replace") as handle:
        for raw_line in handle:
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split()
            keyword = parts[0]
            if keyword == "v" and len(parts) >= 4:
                positions.append(
                    (float(parts[1]), float(parts[2]), float(parts[3]))
                )
            elif keyword == "vt" and len(parts) >= 3:
                texture_coords.append((float(parts[1]), float(parts[2])))
            elif keyword == "f" and len(parts) >= 4:
                corners: list[tuple[int, int]] = []
                for token in parts[1:]:
                    position_index, uv_index = _parse_corner(
                        token,
                        len(positions),
                        len(texture_coords),
                    )
                    corners.append((position_index, uv_index))
                for index in range(1, len(corners) - 1):
                    triangle: list[int] = []
                    for position_index, uv_index in (
                        corners[0],
                        corners[index],
                        corners[index + 1],
                    ):
                        key = (position_index, uv_index)
                        unified = unified_lookup.get(key)
                        if unified is None:
                            unified = len(unified_positions)
                            unified_lookup[key] = unified
                            unified_positions.append(positions[position_index])
                            if uv_index >= 0:
                                unified_uvs.append(texture_coords[uv_index])
                            else:
                                unified_uvs.append((0.0, 0.0))
                        triangle.append(unified)
                    if len(set(triangle)) == 3:
                        triangles.append((triangle[0], triangle[1], triangle[2]))
            elif keyword == "mtllib":
                material_libraries.extend(parts[1:])

    if not triangles:
        raise ObjParseError(f"No triangles found in OBJ: {obj_path}")

    has_uvs = any(
        uv_index >= 0 for uv_index in (key[1] for key in unified_lookup)
    )
    mesh = MeshData(
        positions=np.asarray(unified_positions, dtype=np.float64),
        faces=np.asarray(triangles, dtype=np.int64),
        uvs=(
            np.asarray(unified_uvs, dtype=np.float64)
            if has_uvs
            else None
        ),
        texture_path=_resolve_texture(obj_path, material_libraries),
    )
    return mesh.compact()


def _parse_corner(
    token: str,
    position_count: int,
    uv_count: int,
) -> tuple[int, int]:
    pieces = token.split("/")
    if not pieces or not pieces[0]:
        raise ObjParseError(f"Invalid face corner: {token}")
    position_index = _parse_index(pieces[0], position_count, "vertex")
    uv_index = -1
    if len(pieces) > 1 and pieces[1]:
        uv_index = _parse_index(pieces[1], uv_count, "texture coordinate")
    return position_index, uv_index


def _parse_index(raw: str, count: int, label: str) -> int:
    try:
        value = int(raw)
    except ValueError as error:
        raise ObjParseError(f"Invalid {label} index: {raw}") from error
    if value > 0:
        index = value - 1
    elif value < 0:
        index = count + value
    else:
        raise ObjParseError(f"Invalid {label} index: {raw}")
    if index < 0 or index >= count:
        raise ObjParseError(f"{label.capitalize()} index out of range: {raw}")
    return index


def _resolve_texture(obj_path: Path, material_libraries: list[str]) -> Path | None:
    directories = [obj_path.parent]
    material_paths: list[Path] = []
    for library in material_libraries:
        candidate = Path(library.replace("\\", "/"))
        if not candidate.is_absolute():
            candidate = obj_path.parent / candidate
        if candidate.is_file():
            material_paths.append(candidate)
            if candidate.parent not in directories:
                directories.append(candidate.parent)
    if not material_paths:
        default_material = obj_path.with_suffix(".mtl")
        if default_material.is_file():
            material_paths.append(default_material)

    for material_path in material_paths:
        texture = _texture_from_mtl(material_path)
        if texture is not None:
            return texture

    for directory in directories:
        texture = _find_texture_file(directory)
        if texture is not None:
            return texture
    return None


def _texture_from_mtl(material_path: Path) -> Path | None:
    try:
        lines = material_path.read_text(
            encoding="utf-8",
            errors="replace",
        ).splitlines()
    except OSError:
        return None
    for raw_line in lines:
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if not parts:
            continue
        if parts[0].lower() != "map_kd" or len(parts) < 2:
            continue
        candidate = _texture_candidate(parts[1:], material_path.parent)
        if candidate is not None:
            return candidate
    return None


def _texture_candidate(tokens: list[str], base_dir: Path) -> Path | None:
    cleaned = [token.strip('"') for token in tokens]
    for index in range(len(cleaned) - 1, -1, -1):
        token = cleaned[index].replace("\\", "/")
        if not token or token.startswith("-"):
            continue
        if Path(token).suffix.lower() not in TEXTURE_EXTENSIONS:
            continue
        for start in range(index, -1, -1):
            joined = " ".join(cleaned[start : index + 1]).replace("\\", "/")
            candidate = Path(joined)
            if not candidate.is_absolute():
                candidate = base_dir / candidate
            if candidate.is_file():
                return candidate
    return None


def _find_texture_file(directory: Path) -> Path | None:
    candidates = [
        path
        for path in directory.iterdir()
        if path.is_file() and path.suffix.lower() in TEXTURE_EXTENSIONS
    ]
    if not candidates:
        return None
    preferred = [
        path
        for path in candidates
        if any(
            marker in path.name.lower()
            for marker in ("texture", "map_kd", "material", "diffuse", "albedo")
        )
    ]
    pool = preferred or candidates
    pool.sort(key=lambda path: (len(path.name), path.name.lower()))
    return pool[0]
