from __future__ import annotations

from pathlib import Path

from polyte_process.console import info, warning
from polyte_process.photogrammetry.tooling import (
    ToolExecutionError,
    is_cuda_error,
    run_command,
)


class OpenMvsError(RuntimeError):
    pass


class OpenMvsRunner:
    def __init__(
        self,
        executables: dict[str, Path],
        use_gpu: bool,
        log=info,
    ):
        self.executables = executables
        self.cuda_active = use_gpu
        self.log = log

    @property
    def should_refine(self) -> bool:
        return self.cuda_active

    def _run_with_cuda_fallback(self, builder):
        command = builder(self.cuda_active)
        try:
            return run_command(command, log=self.log)
        except ToolExecutionError as error:
            if self.cuda_active and is_cuda_error(error.output):
                warning(
                    "OpenMVS could not use CUDA. Retrying this stage on CPU."
                )
                self.cuda_active = False
                return run_command(builder(False), log=self.log)
            raise

    def interface(self, dense_dir: Path, openmvs_dir: Path) -> Path:
        openmvs_dir.mkdir(parents=True, exist_ok=True)
        output = openmvs_dir / "scene.mvs"
        self.log("OpenMVS interface from COLMAP")
        self._run_with_cuda_fallback(
            lambda _cuda: [
                str(self.executables["InterfaceCOLMAP"]),
                "-i",
                str(dense_dir),
                "-o",
                str(output),
                "-w",
                str(openmvs_dir),
            ]
        )
        if not output.is_file():
            raise OpenMvsError("OpenMVS did not create scene.mvs.")
        return output

    def densify(self, scene_mvs: Path, openmvs_dir: Path) -> Path:
        output = openmvs_dir / "scene_dense.mvs"
        self.log("OpenMVS densifying the point cloud")
        self._run_with_cuda_fallback(
            lambda cuda: [
                str(self.executables["DensifyPointCloud"]),
                "-i",
                str(scene_mvs),
                "-o",
                str(output),
                "-w",
                str(openmvs_dir),
                "--archive-type",
                "-1",
            ]
            + ([] if cuda else ["--cuda-device", "-1"])
        )
        if not output.is_file():
            raise OpenMvsError("OpenMVS did not create scene_dense.mvs.")
        return output

    def reconstruct(self, dense_mvs: Path, openmvs_dir: Path) -> Path:
        output = openmvs_dir / "scene_mesh.mvs"
        self.log("OpenMVS reconstructing the mesh")
        self._run_with_cuda_fallback(
            lambda cuda: [
                str(self.executables["ReconstructMesh"]),
                "-i",
                str(dense_mvs),
                "-o",
                str(output),
                "-w",
                str(openmvs_dir),
            ]
            + ([] if cuda else ["--cuda-device", "-1"])
        )
        if not output.is_file():
            raise OpenMvsError("OpenMVS did not create scene_mesh.mvs.")
        return output

    def refine(self, mesh_mvs: Path, openmvs_dir: Path) -> Path | None:
        if not self.cuda_active:
            return None
        output = openmvs_dir / "scene_mesh_refined.mvs"
        self.log("OpenMVS refining the mesh")
        try:
            self._run_with_cuda_fallback(
                lambda cuda: [
                    str(self.executables["RefineMesh"]),
                    "-i",
                    str(mesh_mvs),
                    "-o",
                    str(output),
                    "-w",
                    str(openmvs_dir),
                    "--resolution-level",
                    "1",
                ]
                + ([] if cuda else ["--cuda-device", "-1"])
            )
        except ToolExecutionError as error:
            if is_cuda_error(error.output):
                warning("RefineMesh failed on CUDA. Continuing without refinement.")
                self.cuda_active = False
                return None
            raise
        if not output.is_file():
            warning("RefineMesh did not produce a refined mesh. Continuing without it.")
            return None
        return output

    def texture(self, input_mvs: Path, openmvs_dir: Path) -> Path:
        output = openmvs_dir / "textured.obj"
        self.log("OpenMVS texturing the mesh")
        self._run_with_cuda_fallback(
            lambda _cuda: [
                str(self.executables["TextureMesh"]),
                "-i",
                str(input_mvs),
                "-o",
                str(output),
                "-w",
                str(openmvs_dir),
                "--export-type",
                "obj",
            ]
        )
        if output.is_file():
            return output
        candidates = sorted(
            openmvs_dir.glob("*.obj"),
            key=lambda path: path.stat().st_mtime,
            reverse=True,
        )
        if candidates:
            return candidates[0]
        raise OpenMvsError("OpenMVS did not produce a textured OBJ.")
