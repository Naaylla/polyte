from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

from polyte_process.console import info

COLMAP_INSTALL_HELP = """
COLMAP was not found.

Install COLMAP for Windows:
  1. Download a COLMAP Windows release with CUDA support from
     https://github.com/colmap/colmap/releases
  2. Extract it, for example to C:\\Tools\\COLMAP
  3. Point Polyte at it:
       $env:COLMAP_PATH = "C:\\Tools\\COLMAP\\bin\\colmap.exe"
     or add C:\\Tools\\COLMAP\\bin to PATH.
""".strip()

OPENMVS_INSTALL_HELP = """
OpenMVS was not found.

OpenMVS needs these executables: InterfaceCOLMAP, DensifyPointCloud,
ReconstructMesh, RefineMesh and TextureMesh.

Install OpenMVS:
  - Build it from https://github.com/cdcseacave/openMVS with CMake and CUDA,
    or install the vcpkg port:
       vcpkg install openmvs:x64-windows
  - Make sure the folder that contains the .exe files is on PATH, or set:
       $env:OPENMVS_PATH = "C:\\Tools\\OpenMVS\\bin"
""".strip()

OPENMVS_TOOL_NAMES = (
    "InterfaceCOLMAP",
    "DensifyPointCloud",
    "ReconstructMesh",
    "RefineMesh",
    "TextureMesh",
)


class ToolNotFoundError(RuntimeError):
    pass


class ToolExecutionError(RuntimeError):
    def __init__(self, message: str, command: list[str], output: str, returncode: int):
        super().__init__(message)
        self.command = command
        self.output = output
        self.returncode = returncode


def _executable_names(base_name: str) -> list[str]:
    if os.name == "nt":
        return [f"{base_name}.exe", f"{base_name}.bat", f"{base_name}.cmd", base_name]
    return [base_name]


def _search_directory(directory: Path, base_name: str) -> Path | None:
    search_roots = [
        directory,
        directory / "bin",
        directory / "Release",
        directory / "Debug",
        directory / "x64" / "Release",
        directory / "x64" / "Debug",
        directory / "install" / "bin",
        directory / "vcpkg_installed" / "x64-windows" / "bin",
        directory / "vcpkg_installed" / "x64-windows" / "tools" / "openmvs",
    ]
    for root in search_roots:
        if not root.is_dir():
            continue
        for name in _executable_names(base_name):
            candidate = root / name
            if candidate.is_file():
                return candidate
    for name in _executable_names(base_name):
        for candidate in directory.rglob(name):
            if candidate.is_file():
                return candidate
    return None


def _from_path(base_name: str) -> Path | None:
    for name in _executable_names(base_name):
        found = shutil.which(name)
        if found:
            return Path(found)
    return None


def locate_colmap() -> Path:
    configured = os.environ.get("COLMAP_PATH", "").strip().strip('"')
    if configured:
        candidate = Path(configured).expanduser()
        if candidate.is_file():
            if candidate.suffix.lower() in {".bat", ".cmd"}:
                sibling = candidate.parent / "bin" / "colmap.exe"
                if sibling.is_file():
                    return sibling
            return candidate
        if candidate.is_dir():
            found = _search_directory(candidate, "colmap")
            if found:
                return found
            found = _search_directory(candidate, "COLMAP")
            if found:
                return found
    for name in ("colmap", "COLMAP"):
        found = _from_path(name)
        if found:
            return found
    raise ToolNotFoundError(COLMAP_INSTALL_HELP)


def locate_openmvs() -> dict[str, Path]:
    configured = os.environ.get("OPENMVS_PATH", "").strip().strip('"')
    search_root: Path | None = None
    if configured:
        candidate = Path(configured).expanduser()
        search_root = candidate if candidate.is_dir() else candidate.parent

    located: dict[str, Path] = {}
    for tool_name in OPENMVS_TOOL_NAMES:
        found: Path | None = None
        if search_root is not None and search_root.is_dir():
            found = _search_directory(search_root, tool_name)
        if found is None:
            found = _from_path(tool_name)
        if found is not None:
            located[tool_name] = found

    missing = [name for name in OPENMVS_TOOL_NAMES if name not in located]
    if missing:
        raise ToolNotFoundError(
            f"{OPENMVS_INSTALL_HELP}\n\nMissing executables: {', '.join(missing)}"
        )
    return located


def _prepare_command(command: list[str]) -> list[str]:
    prepared = [str(part) for part in command]
    if not prepared:
        return prepared
    if os.name == "nt" and Path(prepared[0]).suffix.lower() in {".bat", ".cmd"}:
        return ["cmd.exe", "/d", "/c", *prepared]
    return prepared


def run_command(
    command: list[str],
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    log=info,
) -> subprocess.CompletedProcess[str]:
    rendered = subprocess.list2cmdline([str(part) for part in command])
    log(f"  $ {rendered}")
    merged_env = os.environ.copy()
    if env:
        merged_env.update(env)
    creation_flags = 0
    if os.name == "nt":
        creation_flags = subprocess.CREATE_NO_WINDOW
    prepared = _prepare_command(command)
    process = subprocess.Popen(
        prepared,
        cwd=str(cwd) if cwd is not None else None,
        env=merged_env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=creation_flags,
    )
    collected: list[str] = []
    assert process.stdout is not None
    for raw_line in process.stdout:
        line = raw_line.rstrip()
        if not line:
            continue
        log(f"    {line}")
        collected.append(line)
        if len(collected) > 400:
            collected.pop(0)
    returncode = process.wait()
    output = "\n".join(collected)
    if returncode != 0:
        tail = "\n".join(collected[-40:])
        raise ToolExecutionError(
            f"Command failed with exit code {returncode}:\n{rendered}\n\n{tail}",
            command=[str(part) for part in command],
            output=output,
            returncode=returncode,
        )
    return subprocess.CompletedProcess(
        args=[str(part) for part in command],
        returncode=returncode,
        stdout=output,
        stderr="",
    )


def is_unknown_option_error(output: str) -> bool:
    lowered = output.lower()
    markers = (
        "unknown option",
        "unrecognised option",
        "unrecognized option",
        "invalid option",
        "unknown flag",
        "not recognized",
    )
    return any(marker in lowered for marker in markers)


def is_cuda_error(output: str) -> bool:
    lowered = output.lower()
    if "cuda" not in lowered:
        return False
    markers = ("error", "failed", "not available", "no cuda", "unable")
    return any(marker in lowered for marker in markers)


def python_version_note() -> str:
    return f"Python {sys.version.split()[0]}"
