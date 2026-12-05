from __future__ import annotations

import re
import shutil
from pathlib import Path

from polyte_process.console import info
from polyte_process.photogrammetry.tooling import (
    ToolExecutionError,
    is_cuda_error,
    is_unknown_option_error,
    run_command,
)


class ColmapError(RuntimeError):
    pass


class ColmapRunner:
    def __init__(
        self,
        executable: Path,
        use_gpu: bool,
        max_image_size: int = 2000,
        log=info,
    ):
        self.executable = executable
        self.use_gpu = use_gpu
        self.max_image_size = max_image_size
        self.log = log
        self._option_style = self._detect_option_style()

    def _detect_option_style(self) -> str:
        try:
            completed = run_command(
                [str(self.executable), "-h"],
                log=lambda _message: None,
            )
            output = completed.stdout
        except ToolExecutionError as error:
            output = error.output
        except OSError:
            return "modern"
        match = re.search(r"COLMAP\s+(\d+)\.(\d+)", output)
        if match:
            major = int(match.group(1))
            minor = int(match.group(2))
            if (major, minor) < (3, 9):
                return "legacy"
        return "modern"

    def _flag(self, style: str, modern: str, legacy: str) -> str:
        return modern if style == "modern" else legacy

    def _run_stage(self, label: str, builder, cleanup=None):
        styles = [self._option_style]
        alternate = "legacy" if self._option_style == "modern" else "modern"
        styles.append(alternate)
        gpu_values = [self.use_gpu]
        if self.use_gpu:
            gpu_values.append(False)

        last_error: ToolExecutionError | None = None
        first_attempt = True
        for style in styles:
            for gpu_enabled in gpu_values:
                if not first_attempt and cleanup is not None:
                    cleanup()
                first_attempt = False
                command = builder(style, gpu_enabled)
                try:
                    completed = run_command(command, log=self.log)
                    self._option_style = style
                    self.use_gpu = gpu_enabled
                    return completed
                except ToolExecutionError as error:
                    last_error = error
                    if is_unknown_option_error(error.output):
                        continue
                    if gpu_enabled and is_cuda_error(error.output):
                        self.use_gpu = False
                        continue
                    raise

        if last_error is not None:
            raise last_error
        raise ColmapError(f"COLMAP stage failed without a usable command: {label}")

    def run_sparse(
        self,
        images_dir: Path,
        colmap_dir: Path,
        photo_count: int,
    ) -> Path:
        colmap_dir.mkdir(parents=True, exist_ok=True)
        database = colmap_dir / "database.db"
        sparse = colmap_dir / "sparse"
        sparse.mkdir(parents=True, exist_ok=True)

        self.log(f"COLMAP feature extraction on {photo_count} photos")
        self._run_stage(
            "feature extraction",
            lambda style, gpu_enabled: [
                str(self.executable),
                "feature_extractor",
                "--database_path",
                str(database),
                "--image_path",
                str(images_dir),
                "--ImageReader.single_camera",
                "1",
                "--ImageReader.camera_model",
                "OPENCV",
                self._flag(
                    style,
                    "--FeatureExtraction.use_gpu",
                    "--SiftExtraction.use_gpu",
                ),
                "1" if gpu_enabled else "0",
                self._flag(
                    style,
                    "--FeatureExtraction.max_image_size",
                    "--SiftExtraction.max_image_size",
                ),
                str(self.max_image_size),
            ],
            cleanup=lambda: self._reset_database(database),
        )

        if not database.is_file():
            raise ColmapError("COLMAP did not create a feature database.")

        if photo_count < 150:
            matcher = "exhaustive_matcher"
            self.log("COLMAP exhaustive matching")
        else:
            matcher = "sequential_matcher"
            self.log("COLMAP sequential matching")

        def build_matcher(style: str, gpu_enabled: bool) -> list[str]:
            command = [
                str(self.executable),
                matcher,
                "--database_path",
                str(database),
                self._flag(
                    style,
                    "--FeatureMatching.use_gpu",
                    "--SiftMatching.use_gpu",
                ),
                "1" if gpu_enabled else "0",
            ]
            if matcher == "sequential_matcher":
                command.extend(
                    [
                        "--SequentialMatching.overlap",
                        "10",
                        "--SequentialMatching.loop_detection",
                        "1",
                    ]
                )
            return command

        self._run_stage("feature matching", build_matcher)

        if sparse.exists():
            shutil.rmtree(sparse)
        sparse.mkdir(parents=True, exist_ok=True)

        self.log("COLMAP mapping camera poses")
        completed = run_command(
            [
                str(self.executable),
                "mapper",
                "--database_path",
                str(database),
                "--image_path",
                str(images_dir),
                "--output_path",
                str(sparse),
            ],
            log=self.log,
        )
        if completed.returncode != 0:
            raise ColmapError("COLMAP mapper failed.")

        return select_sparse_model(sparse)

    def run_dense(
        self,
        images_dir: Path,
        colmap_dir: Path,
        sparse_model: Path,
    ) -> Path:
        dense = colmap_dir / "dense"
        if dense.exists():
            shutil.rmtree(dense)
        dense.mkdir(parents=True, exist_ok=True)

        self.log("COLMAP image undistortion")
        run_command(
            [
                str(self.executable),
                "image_undistorter",
                "--image_path",
                str(images_dir),
                "--input_path",
                str(sparse_model),
                "--output_path",
                str(dense),
                "--output_type",
                "COLMAP",
                "--max_image_size",
                str(self.max_image_size),
            ],
            log=self.log,
        )

        if not (dense / "images").is_dir() or not (dense / "sparse").is_dir():
            raise ColmapError("COLMAP did not produce a dense working folder.")
        return dense

    @staticmethod
    def _reset_database(database: Path) -> None:
        for candidate in (
            database,
            database.with_name(database.name + "-wal"),
            database.with_name(database.name + "-shm"),
        ):
            if candidate.exists():
                candidate.unlink()


def select_sparse_model(sparse_dir: Path) -> Path:
    candidates = [
        directory
        for directory in sorted(sparse_dir.iterdir())
        if directory.is_dir()
        and (
            (directory / "images.bin").is_file()
            or (directory / "images.txt").is_file()
        )
    ]
    if not candidates:
        raise ColmapError(
            "COLMAP mapper did not produce a sparse model. The photos may "
            "not overlap enough or may be too blurry."
        )
    preferred = sparse_dir / "0"
    if preferred in candidates:
        return preferred

    def model_size(directory: Path) -> int:
        for name in ("images.bin", "images.txt"):
            candidate = directory / name
            if candidate.is_file():
                return candidate.stat().st_size
        return 0

    return max(candidates, key=model_size)
