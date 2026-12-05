from __future__ import annotations

import shutil
import zipfile
from pathlib import Path

from polyte_process.console import info

IMAGE_EXTENSIONS = {
    ".jpg",
    ".jpeg",
    ".png",
    ".webp",
    ".bmp",
    ".tif",
    ".tiff",
}


def collect_images(directory: Path, exclude_dir: Path | None = None) -> list[Path]:
    excluded = exclude_dir.resolve() if exclude_dir is not None else None
    images: list[Path] = []
    for candidate in directory.rglob("*"):
        if not candidate.is_file():
            continue
        if candidate.suffix.lower() not in IMAGE_EXTENSIONS:
            continue
        if excluded is not None:
            try:
                candidate.resolve().relative_to(excluded)
                continue
            except ValueError:
                pass
        if candidate.name.startswith("."):
            continue
        images.append(candidate)
    images.sort(key=lambda path: str(path.relative_to(directory)).lower())
    return images


def materialize_input(input_path: Path, destination: Path) -> Path:
    resolved = input_path.expanduser().resolve()
    if resolved.is_dir():
        info(f"Using photo folder: {resolved}")
        return resolved
    if not resolved.is_file():
        raise FileNotFoundError(f"Input does not exist: {resolved}")
    if resolved.suffix.lower() != ".zip":
        raise ValueError(
            f"Input must be a folder of photos or a .zip archive, got: {resolved}"
        )

    existing = collect_images(destination) if destination.exists() else []
    if existing:
        info(f"Reusing {len(existing)} previously extracted photos")
        return destination

    if destination.exists():
        shutil.rmtree(destination)
    destination.mkdir(parents=True, exist_ok=True)

    info(f"Extracting archive: {resolved.name}")
    with zipfile.ZipFile(resolved) as archive:
        for member in archive.infolist():
            if member.is_dir():
                continue
            member_name = member.filename.replace("\\", "/")
            if member_name.startswith("__MACOSX/"):
                continue
            member_path = Path(member_name)
            if member_path.name.startswith("."):
                continue
            if member_path.suffix.lower() not in IMAGE_EXTENSIONS:
                continue
            target = (destination / member_path).resolve()
            try:
                target.relative_to(destination.resolve())
            except ValueError as error:
                raise ValueError(
                    f"Refusing unsafe archive entry: {member.filename}"
                ) from error
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(member) as source, target.open("wb") as sink:
                shutil.copyfileobj(source, sink)

    extracted = collect_images(destination)
    if not extracted:
        raise ValueError(f"No supported images found in archive: {resolved}")
    info(f"Extracted {len(extracted)} photos")
    return destination
