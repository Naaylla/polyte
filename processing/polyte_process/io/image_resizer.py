from __future__ import annotations

import shutil
from pathlib import Path

from PIL import Image, ImageOps

from polyte_process.console import info
from polyte_process.io.archive_reader import collect_images

Image.MAX_IMAGE_PIXELS = 200_000_000


def resize_images(
    source_dir: Path,
    destination_dir: Path,
    max_side: int = 2000,
    log=info,
    exclude_dir: Path | None = None,
) -> list[Path]:
    images = collect_images(
        source_dir,
        exclude_dir=exclude_dir if exclude_dir is not None else destination_dir,
    )
    if not images:
        raise ValueError(f"No supported photos found in: {source_dir}")

    if destination_dir.exists():
        shutil.rmtree(destination_dir)
    destination_dir.mkdir(parents=True, exist_ok=True)

    log(f"Resizing {len(images)} photos to a maximum side of {max_side}px")
    resized: list[Path] = []
    total = len(images)
    for index, image_path in enumerate(images, start=1):
        target = destination_dir / f"image_{index:04d}.jpg"
        with Image.open(image_path) as opened:
            image = ImageOps.exif_transpose(opened)
            image = _flatten_to_rgb(image)
            image.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
            image.save(target, format="JPEG", quality=95, optimize=True, progressive=True)
        resized.append(target)
        if index == 1 or index % 10 == 0 or index == total:
            log(f"  resized {index}/{total}")

    log(f"Prepared {len(resized)} working photos")
    return resized


def _flatten_to_rgb(image: Image.Image) -> Image.Image:
    has_alpha = image.mode in ("RGBA", "LA") or "transparency" in image.info
    if has_alpha:
        rgba = image.convert("RGBA")
        background = Image.new("RGB", rgba.size, (255, 255, 255))
        background.paste(rgba, mask=rgba.getchannel("A"))
        return background
    return image.convert("RGB")
