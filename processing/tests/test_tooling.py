import os
from pathlib import Path

import pytest

from polyte_process.photogrammetry import tooling


@pytest.mark.skipif(os.name != "nt", reason="Windows batch execution")
def test_batch_launcher_runs_through_cmd() -> None:
    prepared = tooling._prepare_command([r"C:\Tools\COLMAP\colmap.bat", "help"])
    assert prepared[:3] == ["cmd.exe", "/d", "/c"]
    assert prepared[3].endswith("colmap.bat")


def test_colmap_batch_path_prefers_sibling_executable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    launcher = tmp_path / "colmap.bat"
    launcher.write_text("@echo off\n", encoding="utf-8")
    executable = tmp_path / "bin" / "colmap.exe"
    executable.parent.mkdir()
    executable.write_text("", encoding="utf-8")
    monkeypatch.setenv("COLMAP_PATH", str(launcher))
    assert tooling.locate_colmap() == executable


def test_colmap_batch_path_falls_back_to_launcher(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    launcher = tmp_path / "colmap.bat"
    launcher.write_text("@echo off\n", encoding="utf-8")
    monkeypatch.setenv("COLMAP_PATH", str(launcher))
    assert tooling.locate_colmap() == launcher
