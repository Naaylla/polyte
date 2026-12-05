from __future__ import annotations

import argparse
import sys
from pathlib import Path

from polyte_process.console import info, success
from polyte_process.mesh.mesh_cleaner import MeshCleanupError
from polyte_process.mesh.mesh_loader import ObjParseError
from polyte_process.photogrammetry.colmap_runner import ColmapError
from polyte_process.photogrammetry.openmvs_runner import OpenMvsError
from polyte_process.photogrammetry.tooling import (
    ToolExecutionError,
    ToolNotFoundError,
    python_version_note,
)
from polyte_process.pipeline import Pipeline, PipelineError


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="polyte_process",
        description=(
            "Turn a folder or ZIP of photos into a textured low-poly OBJ "
            "using COLMAP and OpenMVS."
        ),
        epilog=(
            "Example:\n"
            "  python -m polyte_process photos output --triangles 1000\n\n"
            "Set COLMAP_PATH and OPENMVS_PATH when the tools are not on PATH."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "input",
        type=Path,
        help="Folder of photos or a ZIP archive.",
    )
    parser.add_argument(
        "output",
        type=Path,
        help="Folder that receives model.obj, model.mtl and model_texture.png.",
    )
    parser.add_argument(
        "--triangles",
        type=int,
        default=1000,
        help="Target triangle count after simplification (default: 1000).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    arguments = parser.parse_args(argv)

    info("Polyte processing tool")
    info(f"Input:  {arguments.input}")
    info(f"Output: {arguments.output}")
    info(f"Target: {arguments.triangles} triangles")
    info(f"Runtime: {python_version_note()}")
    info("")

    pipeline = Pipeline(
        input_path=arguments.input,
        output_dir=arguments.output,
        target_triangles=arguments.triangles,
    )
    try:
        result = pipeline.run()
    except KeyboardInterrupt:
        info("")
        info("Interrupted. Finished stages were kept; run the same command to resume.")
        return 130
    except (
        PipelineError,
        ToolNotFoundError,
        ToolExecutionError,
        ColmapError,
        OpenMvsError,
        ObjParseError,
        MeshCleanupError,
        FileNotFoundError,
        ValueError,
        OSError,
    ) as error:
        print(f"ERROR: {error}", file=sys.stderr, flush=True)
        return 1

    info("")
    success(f"Textured OBJ: {result.obj_path}")
    info(f"Material:     {result.mtl_path}")
    info(f"Texture:      {result.texture_path}")
    info(f"Photos:       {result.photo_count}")
    info(
        f"Triangles:    {result.triangles_before} before cleaning, "
        f"{result.triangles_after} in the final OBJ"
    )
    info(f"Work folder:  {result.work_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
