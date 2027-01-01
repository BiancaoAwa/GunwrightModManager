"""Locate a local Gunwright installation directory.

The preferred marker is ``GunwrightDemo.exe``. When a selected path is one level
too high, the resolver checks its parent (one level up) and scans two levels of
subdirectories (two levels down). Weak markers accept the Unity data directory
or the bundled package metadata when the launcher has been renamed.
"""

from __future__ import annotations

import os
import re
import sys
from collections import deque
from pathlib import Path

GAME_EXECUTABLE = "GunwrightDemo.exe"
GAME_DATA_DIR = "GunwrightDemo_Data"
GAME_PACKAGE_MARKER = "Gunwright-package.json"
GAME_PATH_ENV = "GUNWRIGHT_GAME_PATH"
MAX_UP_LEVELS = 1
MAX_DOWN_LEVELS = 2
MAX_SEARCH_DIRECTORIES = 512
_SKIP_DESCENT = frozenset({
    ".git",
    "bepinex",
    "d3d12",
    "dotnet",
    "gunwrightdemo_data",
    "gunwrightmodmanager",
    "node_modules",
    "$recycle.bin",
    "system volume information",
})


def _child_entries(directory: Path) -> list[Path]:
    try:
        return list(directory.iterdir())
    except OSError:
        return []


def _normalized_stem(name: str) -> str:
    return "".join(character for character in Path(name).stem.casefold() if character.isalnum())


def _match_strength(directory: Path) -> int:
    try:
        if not directory.is_dir():
            return 0
    except OSError:
        return 0
    entries = _child_entries(directory)
    if not entries:
        return 0
    for entry in entries:
        try:
            if entry.is_file() and entry.name.casefold() == GAME_EXECUTABLE.casefold():
                return 2
        except OSError:
            continue
    for entry in entries:
        try:
            name = entry.name.casefold()
            if entry.is_dir() and name == GAME_DATA_DIR.casefold():
                return 1
            if entry.is_file() and name == GAME_PACKAGE_MARKER.casefold():
                return 1
            if entry.is_file() and entry.suffix.casefold() == ".exe":
                stem = _normalized_stem(entry.name)
                if stem == "gunwrightbeta" or stem == "gunwright" or stem.startswith("gunwrightdemo"):
                    return 1
        except OSError:
            continue
    return 0


def is_game_directory(candidate: Path | str) -> bool:
    """Return whether *candidate* has a strong or weak Gunwright directory marker."""
    try:
        return _match_strength(Path(candidate).expanduser()) > 0
    except (OSError, ValueError):
        return False


def _descendant_directories(root: Path, max_depth: int) -> list[Path]:
    descendants: list[Path] = []
    queue: deque[tuple[Path, int]] = deque([(root, 0)])
    seen = {os.path.normcase(os.path.abspath(str(root)))}
    while queue and len(descendants) < MAX_SEARCH_DIRECTORIES:
        current, depth = queue.popleft()
        if depth >= max_depth:
            continue
        children: list[Path] = []
        for entry in _child_entries(current):
            try:
                if not entry.is_dir() or entry.is_symlink():
                    continue
                if entry.name.casefold() in _SKIP_DESCENT or entry.name.startswith("."):
                    continue
                key = os.path.normcase(os.path.abspath(str(entry)))
                if key in seen:
                    continue
                seen.add(key)
                children.append(entry)
            except OSError:
                continue
        children.sort(key=lambda entry: (
            0 if "gunwright" in entry.name.casefold() else 1,
            entry.name.casefold(),
        ))
        for child in children:
            if len(descendants) >= MAX_SEARCH_DIRECTORIES:
                break
            descendants.append(child)
            queue.append((child, depth + 1))
    return descendants


def _path_key(path: Path) -> str:
    return os.path.normcase(os.path.abspath(str(path)))


def resolve_game_directory(
        value: Path | str = "",
        *,
        max_up: int = MAX_UP_LEVELS,
        max_down: int = MAX_DOWN_LEVELS,
) -> str:
    """Resolve a selected file/directory to the Gunwright game directory.

    Search order is the base directory, at most one parent directory, then up to
    two levels of subdirectories. Exact launcher matches win over weak matches.
    Returns the normalized base path when no candidate matches.
    """
    text = str(value or "").strip().strip('"')
    if not text:
        return ""
    path = Path(text).expanduser()
    try:
        is_directory = path.is_dir()
        is_file = path.is_file()
    except OSError:
        is_directory = False
        is_file = False
    if is_file or (not is_directory and path.suffix.casefold() == ".exe"):
        base = path.parent
    else:
        base = path

    candidates: list[Path] = []
    seen: set[str] = set()

    def add(candidate: Path) -> None:
        key = _path_key(candidate)
        if key not in seen:
            seen.add(key)
            candidates.append(candidate)

    add(base)
    parent = base
    for _ in range(max(0, max_up)):
        parent = parent.parent
        if parent == parent.parent:
            break
        add(parent)
    for child in _descendant_directories(base, max(0, max_down)):
        add(child)

    weak: Path | None = None
    for candidate in candidates:
        strength = _match_strength(candidate)
        if strength == 2:
            try:
                return str(candidate.resolve())
            except OSError:
                return str(candidate)
        if strength == 1 and weak is None:
            weak = candidate
    if weak is not None:
        try:
            return str(weak.resolve())
        except OSError:
            return str(weak)
    return str(base)


def _gunwright_children(parent: Path) -> list[Path]:
    if not parent.is_dir():
        return []
    matches: list[Path] = []
    for entry in _child_entries(parent):
        try:
            if not entry.is_dir() or entry.is_symlink():
                continue
            if "gunwright" in entry.name.casefold():
                matches.append(entry)
        except OSError:
            continue
    matches.sort(key=lambda entry: entry.name.casefold())
    return matches


def _steam_library_roots() -> list[Path]:
    """Return Steam ``steamapps/common`` directories from registry and VDF files."""
    steam_dirs: list[Path] = []
    if os.name == "nt":
        try:
            import winreg

            for hive, subkey in (
                    (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam"),
                    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam"),
                    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam"),
            ):
                for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
                    try:
                        with winreg.OpenKey(hive, subkey, 0, winreg.KEY_READ | view) as key:
                            for value_name in ("SteamPath", "InstallPath"):
                                try:
                                    value, _ = winreg.QueryValueEx(key, value_name)
                                except OSError:
                                    continue
                                text = str(value or "").strip()
                                if text:
                                    steam_dirs.append(Path(text))
                    except OSError:
                        continue
        except (ImportError, OSError, AttributeError):
            pass

    for env_name in ("ProgramFiles(x86)", "ProgramFiles"):
        base = os.environ.get(env_name, "").strip()
        if base:
            steam_dirs.append(Path(base) / "Steam")

    library_roots: list[Path] = []
    seen_steam: set[str] = set()
    seen_library: set[str] = set()
    queue = list(steam_dirs)
    while queue:
        steam_dir = queue.pop(0)
        key = _path_key(steam_dir)
        if key in seen_steam:
            continue
        seen_steam.add(key)
        vdf = steam_dir / "steamapps" / "libraryfolders.vdf"
        try:
            text = vdf.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            text = ""
        for match in re.finditer(r'"path"\s+"([^"]+)"', text, re.IGNORECASE):
            raw = match.group(1).replace("\\\\", "\\").strip()
            if raw:
                queue.append(Path(raw))
        # 旧格式的 libraryfolders.vdf：数字键直接指向库目录。
        for match in re.finditer(r'"\d+"\s+"([^"]+)"', text):
            raw = match.group(1).replace("\\\\", "\\").strip()
            if raw and (Path(raw) / "steamapps").is_dir():
                queue.append(Path(raw))
        common = steam_dir / "steamapps" / "common"
        common_key = _path_key(common)
        if common_key in seen_library:
            continue
        seen_library.add(common_key)
        if common.is_dir():
            library_roots.append(common)
    return library_roots


def _user_search_roots() -> list[Path]:
    roots: list[Path] = []
    home = Path(os.environ.get("USERPROFILE", "") or Path.home())
    for name in ("Desktop", "Downloads", "Documents", "Games", "Saved Games"):
        roots.append(home / name)
    local = os.environ.get("LOCALAPPDATA", "").strip()
    if local:
        roots.append(Path(local) / "Programs")
    roaming = os.environ.get("APPDATA", "").strip()
    if roaming:
        roots.append(Path(roaming).parent / "LocalLow")
    return roots


def _drive_search_roots() -> list[Path]:
    roots: list[Path] = []
    for letter in "CDEFGHIJKLMNOPQRSTUVWXYZ":
        drive = Path(f"{letter}:\\")
        try:
            if not drive.is_dir():
                continue
        except OSError:
            continue
        roots.extend([
            drive / "Gunwright",
            drive / "Games" / "Gunwright",
            drive / "SteamLibrary" / "steamapps" / "common" / "Gunwright",
            drive / "Program Files (x86)" / "Steam" / "steamapps" / "common" / "Gunwright",
        ])
    return roots


def _candidate_directories() -> list[Path]:
    candidates: list[Path] = []
    configured = os.environ.get(GAME_PATH_ENV, "").strip()
    if configured:
        candidates.append(Path(configured))
    candidates.append(Path.cwd())
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        candidates.append(exe_dir)
        candidates.append(exe_dir.parent)

    for common in _steam_library_roots():
        candidates.extend(_gunwright_children(common))
        candidates.append(common)
    for root in _user_search_roots():
        candidates.append(root)
        candidates.extend(_gunwright_children(root))
    for root in _drive_search_roots():
        candidates.append(root)
        candidates.extend(_gunwright_children(root))
    return candidates


def detect_game_path() -> str:
    seen: set[str] = set()
    for candidate in _candidate_directories():
        key = _path_key(candidate)
        if key in seen:
            continue
        seen.add(key)
        resolved = resolve_game_directory(candidate)
        if resolved and is_game_directory(resolved):
            return resolved
    return ""
