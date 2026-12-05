from __future__ import annotations


def info(message: str) -> None:
    print(message, flush=True)


def stage(index: int, total: int, message: str) -> None:
    print(f"[{index}/{total}] {message}", flush=True)


def warning(message: str) -> None:
    print(f"WARNING: {message}", flush=True)


def success(message: str) -> None:
    print(f"DONE: {message}", flush=True)
