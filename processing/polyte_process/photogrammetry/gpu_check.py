from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass


@dataclass(frozen=True)
class GpuInfo:
    available: bool
    name: str | None


def detect_nvidia_gpu() -> GpuInfo:
    creation_flags = 0
    if os.name == "nt":
        creation_flags = subprocess.CREATE_NO_WINDOW
    try:
        completed = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=name",
                "--format=csv,noheader",
            ],
            capture_output=True,
            text=True,
            timeout=15,
            creationflags=creation_flags,
        )
    except (FileNotFoundError, subprocess.SubprocessError):
        return GpuInfo(available=False, name=None)
    if completed.returncode != 0:
        return GpuInfo(available=False, name=None)
    lines = [
        line.strip()
        for line in completed.stdout.splitlines()
        if line.strip() and "not found" not in line.lower()
    ]
    if not lines:
        return GpuInfo(available=False, name=None)
    return GpuInfo(available=True, name=lines[0])
