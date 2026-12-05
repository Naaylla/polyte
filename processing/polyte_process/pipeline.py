from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from polyte_process.console import info, stage, warning
from polyte_process.io.archive_reader import collect_images, materialize_input
from polyte_process.io.image_resizer import resize_images
from polyte_process.io.obj_writer import write_textured_obj
from polyte_process.mesh.mesh_cleaner import clean_mesh
from polyte_process.mesh.mesh_loader import load_obj
from polyte_process.mesh.mesh_simplifier import simplify_mesh
from polyte_process.mesh.mesh_transformer import recenter_mesh
from polyte_process.photogrammetry.colmap_runner import (
    ColmapError,
    ColmapRunner,
    select_sparse_model,
)
from polyte_process.photogrammetry.gpu_check import GpuInfo, detect_nvidia_gpu
from polyte_process.photogrammetry.openmvs_runner import OpenMvsRunner
from polyte_process.photogrammetry.tooling import locate_colmap, locate_openmvs
from polyte_process.workspace import Workspace

TOTAL_STAGES = 9


class PipelineError(RuntimeError):
    pass


@dataclass(frozen=True)
class PipelineResult:
    obj_path: Path
    mtl_path: Path
    texture_path: Path
    photo_count: int
    triangles_before: int
    triangles_after: int
    work_dir: Path


class Pipeline:
    def __init__(
        self,
        input_path: Path,
        output_dir: Path,
        target_triangles: int = 1000,
        log=info,
    ):
        self.input_path = Path(input_path).expanduser()
        self.output_dir = Path(output_dir).expanduser()
        self.target_triangles = target_triangles
        self.log = log

    def run(self) -> PipelineResult:
        if self.target_triangles < 4:
            raise PipelineError("--triangles must be at least 4.")
        if not self.input_path.exists():
            raise PipelineError(f"Input does not exist: {self.input_path}")

        self.output_dir.mkdir(parents=True, exist_ok=True)
        workspace = Workspace(self.output_dir)
        self._apply_input_signature(workspace)
        workspace.ensure()

        images = self._prepare_photos(workspace)
        gpu = detect_nvidia_gpu()
        self._report_gpu(gpu)

        sparse_model = self._run_colmap_sparse(workspace, images, gpu)
        self._run_colmap_dense(workspace, images, sparse_model)
        self._run_openmvs(workspace, gpu)

        textured_obj = self._find_textured_obj(workspace)
        result = self._finalize(workspace, textured_obj, len(images))
        return result

    def _apply_input_signature(self, workspace: Workspace) -> None:
        signature = self._input_signature()
        signature_path = workspace.work_dir / "input_signature.json"
        if signature_path.is_file():
            try:
                previous = json.loads(signature_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                previous = None
            if previous != signature:
                info("Input photos changed since the last run. Resetting work files.")
                workspace.reset_work()
        workspace.ensure()
        signature_path.write_text(
            json.dumps(signature, indent=2, sort_keys=True),
            encoding="utf-8",
        )

    def _input_signature(self) -> dict[str, Any]:
        resolved = self.input_path.resolve()
        if resolved.is_file():
            return {
                "kind": "archive",
                "name": resolved.name,
                "size": resolved.stat().st_size,
            }
        images = collect_images(resolved, exclude_dir=self.output_dir)
        return {
            "kind": "folder",
            "name": resolved.name,
            "count": len(images),
            "items": [
                [
                    str(image.relative_to(resolved)),
                    image.stat().st_size,
                ]
                for image in images
            ],
        }

    def _prepare_photos(self, workspace: Workspace) -> list[Path]:
        stage(1, TOTAL_STAGES, "Preparing photos")
        source = materialize_input(self.input_path, workspace.source_dir)
        existing = collect_images(workspace.images_dir)
        if workspace.is_stage_done("prepare", [workspace.images_dir]) and existing:
            info(f"  {len(existing)} working photos already prepared")
        else:
            resize_images(
                source,
                workspace.images_dir,
                max_side=2000,
                log=self.log,
                exclude_dir=workspace.work_dir,
            )
            workspace.mark_stage("prepare")

        images = collect_images(workspace.images_dir)
        if len(images) < 2:
            raise PipelineError(
                "At least two photos are required for reconstruction. "
                f"Found {len(images)} in {self.input_path}."
            )
        if len(images) < 20:
            warning(
                f"Only {len(images)} photos were found. Use 60 to 100 overlapping "
                "photos for a reliable scan."
            )
        return images

    def _report_gpu(self, gpu: GpuInfo) -> None:
        if gpu.available:
            name = gpu.name or "NVIDIA GPU"
            info(f"NVIDIA GPU detected: {name}. CUDA will be used.")
        else:
            warning(
                "No NVIDIA GPU detected. COLMAP and OpenMVS will run on CPU. "
                "This will be much slower, and mesh refinement will be skipped."
            )

    def _run_colmap_sparse(
        self,
        workspace: Workspace,
        images: list[Path],
        gpu: GpuInfo,
    ) -> Path:
        stage(2, TOTAL_STAGES, "COLMAP sparse reconstruction")
        sparse_model: Path | None = None
        if workspace.is_stage_done("colmap_sparse"):
            try:
                sparse_model = select_sparse_model(workspace.sparse_dir)
                info("  sparse reconstruction already finished")
            except ColmapError:
                sparse_model = None

        if sparse_model is None:
            runner = ColmapRunner(
                locate_colmap(),
                use_gpu=gpu.available,
                log=self.log,
            )
            sparse_model = runner.run_sparse(
                workspace.images_dir,
                workspace.colmap_dir,
                len(images),
            )
            workspace.mark_stage("colmap_sparse", signature=str(sparse_model))
        return sparse_model

    def _run_colmap_dense(
        self,
        workspace: Workspace,
        images: list[Path],
        sparse_model: Path,
    ) -> None:
        stage(3, TOTAL_STAGES, "COLMAP dense reconstruction")
        required = [workspace.dense_dir / "images", workspace.dense_dir / "sparse"]
        if workspace.is_stage_done("colmap_dense", required):
            info("  dense reconstruction already finished")
            return
        runner = ColmapRunner(locate_colmap(), use_gpu=True, log=self.log)
        runner.run_dense(workspace.images_dir, workspace.colmap_dir, sparse_model)
        workspace.mark_stage("colmap_dense")

    def _run_openmvs(self, workspace: Workspace, gpu: GpuInfo) -> None:
        openmvs_dir = workspace.openmvs_dir
        runner: OpenMvsRunner | None = None

        def get_runner() -> OpenMvsRunner:
            nonlocal runner
            if runner is None:
                runner = OpenMvsRunner(
                    locate_openmvs(),
                    use_gpu=gpu.available,
                    log=self.log,
                )
            return runner

        stage(4, TOTAL_STAGES, "OpenMVS interface")
        scene_mvs = openmvs_dir / "scene.mvs"
        if workspace.is_stage_done("openmvs_interface", [scene_mvs]):
            info("  interface already finished")
        else:
            get_runner().interface(workspace.dense_dir, openmvs_dir)
            workspace.mark_stage("openmvs_interface")

        stage(5, TOTAL_STAGES, "OpenMVS dense point cloud")
        dense_mvs = openmvs_dir / "scene_dense.mvs"
        if workspace.is_stage_done("openmvs_dense", [dense_mvs]):
            info("  dense point cloud already finished")
        else:
            get_runner().densify(scene_mvs, openmvs_dir)
            workspace.mark_stage("openmvs_dense")

        stage(6, TOTAL_STAGES, "OpenMVS mesh reconstruction")
        mesh_mvs = openmvs_dir / "scene_mesh.mvs"
        if workspace.is_stage_done("openmvs_mesh", [mesh_mvs]):
            info("  mesh reconstruction already finished")
        else:
            get_runner().reconstruct(dense_mvs, openmvs_dir)
            workspace.mark_stage("openmvs_mesh")

        stage(7, TOTAL_STAGES, "OpenMVS mesh refinement")
        refined_mvs = openmvs_dir / "scene_mesh_refined.mvs"
        if not gpu.available:
            info("  skipped because no NVIDIA GPU was detected")
        elif workspace.is_stage_done("openmvs_refine", [refined_mvs]):
            info("  mesh refinement already finished")
        else:
            refined = get_runner().refine(mesh_mvs, openmvs_dir)
            if refined is None:
                info("  refinement was skipped")
            else:
                workspace.mark_stage("openmvs_refine")

        stage(8, TOTAL_STAGES, "OpenMVS texture mapping")
        textured_obj = openmvs_dir / "textured.obj"
        if workspace.is_stage_done("openmvs_texture", [textured_obj]):
            info("  texture mapping already finished")
        else:
            texture_input = (
                refined_mvs if refined_mvs.is_file() else mesh_mvs
            )
            get_runner().texture(texture_input, openmvs_dir)
            workspace.mark_stage("openmvs_texture")

    def _find_textured_obj(self, workspace: Workspace) -> Path:
        textured_obj = workspace.openmvs_dir / "textured.obj"
        if textured_obj.is_file():
            return textured_obj
        candidates = sorted(
            workspace.openmvs_dir.glob("*.obj"),
            key=lambda path: path.stat().st_mtime,
            reverse=True,
        )
        if not candidates:
            raise PipelineError(
                "No textured OBJ was found in the OpenMVS work folder. "
                "Delete the work folder and run the tool again."
            )
        return candidates[0]

    def _finalize(
        self,
        workspace: Workspace,
        textured_obj: Path,
        photo_count: int,
    ) -> PipelineResult:
        stage(9, TOTAL_STAGES, "Cleaning, simplifying and writing the OBJ")
        output_obj = self.output_dir / "model.obj"
        output_mtl = self.output_dir / "model.mtl"
        output_texture = self.output_dir / "model_texture.png"
        stats_path = workspace.work_dir / "final_stats.json"
        signature = {
            "triangles": self.target_triangles,
            "textured_obj": str(textured_obj),
            "textured_size": textured_obj.stat().st_size,
        }
        required = [output_obj, output_mtl, output_texture]

        if workspace.is_stage_done("finalize", required, signature=signature):
            if stats_path.is_file():
                try:
                    stats = json.loads(stats_path.read_text(encoding="utf-8"))
                    info("  final model already exists")
                    return PipelineResult(
                        obj_path=output_obj,
                        mtl_path=output_mtl,
                        texture_path=output_texture,
                        photo_count=photo_count,
                        triangles_before=int(stats["input_faces"]),
                        triangles_after=int(stats["final_faces"]),
                        work_dir=workspace.work_dir,
                    )
                except (OSError, ValueError, KeyError):
                    pass

        mesh = load_obj(textured_obj)
        info(
            f"  loaded {mesh.vertex_count} vertices and "
            f"{mesh.triangle_count} triangles"
        )
        cleaned, cleanup = clean_mesh(mesh)
        info(
            f"  cleaned to {cleanup.output_vertices} vertices and "
            f"{cleanup.output_faces} triangles "
            f"(largest component kept)"
        )
        simplified = simplify_mesh(cleaned, self.target_triangles, log=self.log)
        final = recenter_mesh(simplified)
        written = write_textured_obj(
            final,
            self.output_dir,
            basename="model",
            texture_source=mesh.texture_path,
            log=self.log,
        )
        info(f"  final mesh has {final.triangle_count} triangles")

        stats = {
            "input_vertices": cleanup.input_vertices,
            "input_faces": cleanup.input_faces,
            "merged_vertices": cleanup.merged_vertices,
            "non_degenerate_faces": cleanup.non_degenerate_faces,
            "cleaned_faces": cleanup.output_faces,
            "final_vertices": final.vertex_count,
            "final_faces": final.triangle_count,
            "target_triangles": self.target_triangles,
            "has_texture": written.has_texture,
        }
        stats_path.write_text(
            json.dumps(stats, indent=2, sort_keys=True),
            encoding="utf-8",
        )
        workspace.mark_stage("finalize", signature=signature)

        return PipelineResult(
            obj_path=written.obj_path,
            mtl_path=written.mtl_path,
            texture_path=written.texture_path,
            photo_count=photo_count,
            triangles_before=cleanup.input_faces,
            triangles_after=final.triangle_count,
            work_dir=workspace.work_dir,
        )
