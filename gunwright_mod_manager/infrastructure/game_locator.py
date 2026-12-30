"""本机 Gunwright 安装目录的自动定位。

Gunwright 是独立发行的 Unity 构建（没有 Steam 清单），所以只认三种线索，按顺序：
环境变量 `GUNWRIGHT_GAME_PATH`、当前工作目录、正在运行的可执行文件所在目录
（打包后的 EXE）。目录里有 `GunwrightDemo.exe` 才算数。
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

GAME_EXECUTABLE = "GunwrightDemo.exe"
GAME_PATH_ENV = "GUNWRIGHT_GAME_PATH"


def _candidate_directories() -> list[Path]:
    candidates: list[Path] = []
    configured = os.environ.get(GAME_PATH_ENV, "").strip()
    if configured:
        candidates.append(Path(configured))
    candidates.append(Path.cwd())
    if getattr(sys, "frozen", False):
        candidates.append(Path(sys.executable).resolve().parent)
    return candidates


def _is_game_directory(candidate: Path) -> bool:
    try:
        return candidate.is_dir() and (candidate / GAME_EXECUTABLE).is_file()
    except OSError:
        return False


def detect_game_path() -> str:
    for candidate in _candidate_directories():
        if _is_game_directory(candidate):
            return str(candidate.resolve())
    return ""
