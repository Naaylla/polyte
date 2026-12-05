from __future__ import annotations

import json
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable


@dataclass(frozen=True)
class Workspace:
    output_dir: Path

    @property
    def work_dir(self) -> Path:
        return self.output_dir / "work"

    @property
    def source_dir(self) -> Path:
        return self.work_dir / "source"

    @property
    def images_dir(self) -> Path:
        return self.work_dir / "images"

    @property
    def colmap_dir(self) -> Path:
        return self.work_dir / "colmap"

    @property
    def sparse_dir(self) -> Path:
        return self.colmap_dir / "sparse"

    @property
    def dense_dir(self) -> Path:
        return self.colmap_dir / "dense"

    @property
    def openmvs_dir(self) -> Path:
        return self.work_dir / "openmvs"

    @property
    def stages_dir(self) -> Path:
        return self.work_dir / ".stages"

    def ensure(self) -> None:
        for directory in (
            self.output_dir,
            self.work_dir,
            self.source_dir,
            self.images_dir,
            self.colmap_dir,
            self.sparse_dir,
            self.dense_dir,
            self.openmvs_dir,
            self.stages_dir,
        ):
            directory.mkdir(parents=True, exist_ok=True)

    def marker_path(self, name: str) -> Path:
        return self.stages_dir / f"{name}.json"

    def is_stage_done(
        self,
        name: str,
        required_paths: Iterable[Path] = (),
        signature: Any = None,
    ) -> bool:
        marker = self.marker_path(name)
        if not marker.is_file():
            return False
        for required in required_paths:
            if not required.exists():
                return False
        if signature is None:
            return True
        try:
            payload = json.loads(marker.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return False
        return payload.get("signature") == signature

    def mark_stage(self, name: str, signature: Any = None) -> None:
        self.stages_dir.mkdir(parents=True, exist_ok=True)
        payload = {"stage": name, "signature": signature}
        self.marker_path(name).write_text(
            json.dumps(payload, indent=2, sort_keys=True),
            encoding="utf-8",
        )

    def clear_stage(self, name: str) -> None:
        marker = self.marker_path(name)
        if marker.exists():
            marker.unlink()

    def reset_work(self) -> None:
        if self.work_dir.exists():
            shutil.rmtree(self.work_dir)
        self.ensure()
