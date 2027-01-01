#!/usr/bin/env python3
"""Standalone uninstaller for GunwrightModManager.

Shows a checklist of removable components (manager files, user data, loader
runtime, Mod API / Mod Hub plugins, game-side management records) and removes only the
items the user selects.  Uses only the Python standard library.
"""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

APP_NAME = "GunwrightModManager"
APP_DIR_NAME = "GunwrightModManager"
UNINSTALLER_NAME = "GunwrightModManagerUninstaller.exe"
MB_OK = 0x00000000
MB_ICONINFORMATION = 0x00000040

ITEM_DEFINITIONS: tuple[tuple[str, str, str, bool], ...] = (
    (
        "manager",
        "管理器程序文件",
        "GunwrightModManager.exe、卸载器本身及对应的 .sha256（退出后自动删除）",
        True,
    ),
    (
        "appdata",
        "管理器配置、缓存与日志",
        "%LOCALAPPDATA%\\GunwrightModManager（config.json、缓存、日志、登录凭据）",
        True,
    ),
    (
        "game_state",
        "游戏目录中的管理器记录",
        "游戏目录\\GunwrightModManager（installed.json、manager-path.txt 等）",
        True,
    ),
    (
        "modhub",
        "游戏目录中的 Gunwright Mod API 与 Mod Hub 插件",
        "BepInEx\\plugins\\GunwrightModAPI.dll、GunwrightModAPI.Core.dll、GunwrightModAPI.Contracts.dll、GunwrightModHub.dll（及其禁用文件）",
        False,
    ),
    (
        "loader",
        "游戏目录中的加载器运行时（BepInEx / .NET / Doorstop）",
        "winhttp.dll、doorstop_config.ini、.doorstop_version、BepInEx、dotnet；"
        "会连同 BepInEx 里所有模组与配置一起删除",
        False,
    ),
)
ITEM_KEYS = tuple(item[0] for item in ITEM_DEFINITIONS)
DEFAULT_SELECTION = frozenset(
    key for key, _label, _detail, checked in ITEM_DEFINITIONS if checked
)


def default_app_dir() -> Path:
    local = os.environ.get("LOCALAPPDATA")
    return Path(local) / APP_DIR_NAME if local else Path.home() / ".gunwright-mod-manager"


def _message(title: str, text: str, flags: int = MB_OK) -> int:
    if os.name == "nt":
        try:
            return int(ctypes.windll.user32.MessageBoxW(None, text, title, flags))
        except Exception:  # noqa: BLE001 - fall back to console output
            pass
    try:
        print(f"{title}\n{text}")
    except Exception:  # noqa: BLE001
        pass
    return 1


def _read_game_path(app_dir: Path) -> Path | None:
    config = app_dir / "config.json"
    try:
        payload = json.loads(config.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, ValueError):
        return None
    if not isinstance(payload, dict):
        return None
    raw = str(payload.get("game_path") or "").strip()
    if not raw:
        return None
    path = Path(raw)
    return path if path.is_dir() else None


def _manager_executable(explicit: str | None) -> Path | None:
    if explicit:
        return Path(explicit).expanduser().resolve()
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve()
    return None


def _uninstaller_executable() -> Path | None:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve()
    return None


def _rmtree(path: Path) -> str:
    if not path.exists() and not path.is_symlink():
        return ""
    last_error = ""
    for _ in range(3):
        try:
            if path.is_symlink() or path.is_file():
                path.unlink()
            else:
                shutil.rmtree(path, ignore_errors=False)
            return ""
        except OSError as exc:
            last_error = f"{path}: {exc}"
            time.sleep(0.4)
    return last_error


def _unlink(path: Path) -> str:
    try:
        if path.exists() or path.is_symlink():
            path.unlink()
        return ""
    except OSError as exc:
        return f"{path}: {exc}"


def normalize_selection(selection: set[str] | list[str] | tuple[str, ...] | str | None) -> set[str]:
    if selection is None:
        return set(DEFAULT_SELECTION)
    if isinstance(selection, str):
        raw = [part.strip() for part in selection.split(",")]
    else:
        raw = [str(part).strip() for part in selection]
    chosen = {key for key in raw if key}
    unknown = chosen - set(ITEM_KEYS)
    if unknown:
        raise ValueError(f"unknown uninstall item(s): {', '.join(sorted(unknown))}")
    return chosen


def build_plan(
        app_dir: Path,
        exe_path: Path | None,
        uninstaller_path: Path | None,
        game_dir: Path | None,
        *,
        selection: set[str] | list[str] | tuple[str, ...] | str | None = None,
        remove_game_integration: bool = False,
) -> dict[str, list[str]]:
    chosen = normalize_selection(selection)
    if remove_game_integration:
        chosen |= {"loader", "modhub", "game_state"}

    directories: list[str] = []
    files: list[str] = []
    deferred: list[str] = []

    if "appdata" in chosen:
        directories.append(str(app_dir))
    if "manager" in chosen:
        if exe_path is not None:
            deferred.extend([str(exe_path), f"{exe_path}.sha256"])
        if uninstaller_path is not None:
            deferred.extend([str(uninstaller_path), f"{uninstaller_path}.sha256"])

    if game_dir is not None:
        if "game_state" in chosen:
            directories.append(str(game_dir / "GunwrightModManager"))
        if "modhub" in chosen:
            plugin_dir = game_dir / "BepInEx" / "plugins"
            for name in (
                "GunwrightModAPI.Core.dll",
                "GunwrightModAPI.Contracts.dll",
                "GunwrightModAPI.dll",
                "GunwrightModHub.dll",
            ):
                files.extend([
                    str(plugin_dir / name),
                    str(plugin_dir / f"{name}.disable"),
                    str(plugin_dir / f"{name}.disabled"),
                ])
        if "loader" in chosen:
            for name in ("BepInEx", "dotnet"):
                directories.append(str(game_dir / name))
            for name in ("winhttp.dll", "doorstop_config.ini", ".doorstop_version"):
                files.append(str(game_dir / name))

    seen: set[str] = set()
    deferred = [item for item in deferred if not (item in seen or seen.add(item))]
    return {"directories": directories, "files": files, "deferred": deferred}


def execute_plan(plan: dict[str, list[str]]) -> dict[str, list[str]]:
    errors: list[str] = []
    removed: list[str] = []
    for raw in plan.get("files", []):
        path = Path(raw)
        existed = path.exists() or path.is_symlink()
        error = _unlink(path)
        if error:
            errors.append(error)
        elif existed and not path.exists():
            removed.append(raw)
    for raw in plan.get("directories", []):
        path = Path(raw)
        existed = path.exists() or path.is_symlink()
        error = _rmtree(path)
        if error:
            errors.append(error)
        elif existed and not path.exists():
            removed.append(raw)
    return {"removed": removed, "errors": errors}


def _schedule_self_delete(paths: list[str]) -> bool:
    if os.name != "nt" or not paths:
        return False
    targets = [item for item in paths if item]
    temp_dir = Path(tempfile.gettempdir())
    temp_dir.mkdir(parents=True, exist_ok=True)
    batch = temp_dir / f"gwmm-uninstall-{os.getpid()}.cmd"
    lines = [
        "@echo off",
        "setlocal",
        "ping -n 4 127.0.0.1 >nul",
    ]
    for target in targets:
        lines.append(f'del /f /q "{target}" >nul 2>&1')
    lines.append('(goto) 2>nul & del /f /q "%~f0" >nul 2>&1')
    try:
        batch.write_text("\r\n".join(lines) + "\r\n", encoding="utf-8")
        flags = 0
        if hasattr(subprocess, "DETACHED_PROCESS"):
            flags |= subprocess.DETACHED_PROCESS
        if hasattr(subprocess, "CREATE_NO_WINDOW"):
            flags |= subprocess.CREATE_NO_WINDOW
        subprocess.Popen(
            ["cmd.exe", "/c", str(batch)],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=True,
            creationflags=flags,
        )
        return True
    except OSError:
        return False


def choose_items_dialog(game_dir: Path | None, app_dir: Path) -> set[str] | None:
    """Show a checklist of uninstallable components. Returns None when cancelled."""
    try:
        import tkinter as tk
        from tkinter import messagebox
    except Exception:  # noqa: BLE001 - fall back to console selection
        return _choose_items_console(game_dir, app_dir)

    root = tk.Tk()
    root.title("卸载 GunwrightModManager")
    root.resizable(False, False)
    try:
        root.tk.call("tk", "scaling", 1.25)
    except Exception:  # noqa: BLE001
        pass
    root.configure(bg="#f4f1ea")
    try:
        root.option_add("*Font", ("Microsoft YaHei UI", 10))
    except Exception:  # noqa: BLE001
        pass

    frame = tk.Frame(root, bg="#f4f1ea", padx=20, pady=16)
    frame.pack(fill="both", expand=True)
    tk.Label(
        frame,
        text="请勾选要卸载的内容：",
        font=("Microsoft YaHei UI", 12, "bold"),
        bg="#f4f1ea",
        anchor="w",
    ).pack(fill="x", pady=(0, 10))

    location = f"游戏目录：{game_dir}" if game_dir else "游戏目录：未检测到（需先在管理器设置中配置路径）"
    tk.Label(
        frame,
        text=location,
        wraplength=560,
        justify="left",
        bg="#f4f1ea",
        fg="#555555",
        anchor="w",
    ).pack(fill="x", pady=(0, 12))

    variables: dict[str, tk.BooleanVar] = {}
    for key, label, detail, checked in ITEM_DEFINITIONS:
        variable = tk.BooleanVar(value=checked)
        variables[key] = variable
        row = tk.Frame(frame, bg="#f4f1ea")
        row.pack(fill="x", pady=(4, 6))
        check = tk.Checkbutton(
            row,
            text=label,
            variable=variable,
            bg="#f4f1ea",
            activebackground="#f4f1ea",
            anchor="w",
            padx=0,
        )
        check.pack(fill="x")
        tk.Label(
            row,
            text=detail,
            wraplength=520,
            justify="left",
            bg="#f4f1ea",
            fg="#777777",
            anchor="w",
        ).pack(fill="x", padx=(22, 0), pady=(1, 0))

    tk.Label(
        frame,
        text="提示：勾选「加载器运行时」会连带删除 BepInEx 下的所有模组与配置；只卸载管理器时保持未勾选即可。",
        wraplength=560,
        justify="left",
        bg="#f4f1ea",
        fg="#a05a00",
        anchor="w",
    ).pack(fill="x", pady=(10, 10))

    result: dict[str, set[str] | None] = {"selection": None}

    def confirm() -> None:
        selected = {key for key, variable in variables.items() if variable.get()}
        if not selected:
            messagebox.showinfo("卸载 GunwrightModManager", "请至少勾选一项要卸载的内容。", parent=root)
            return
        if "loader" in selected:
            warning = (
                "勾选的「加载器运行时」会删除游戏目录里的 BepInEx、dotnet、winhttp.dll 等文件，"
                "并连同 BepInEx 下的所有模组与配置一起删除。\n\n确定继续吗？"
            )
            if not messagebox.askyesno("确认删除加载器", warning, icon="warning", parent=root):
                return
        result["selection"] = selected
        root.destroy()

    def cancel() -> None:
        result["selection"] = None
        root.destroy()

    buttons = tk.Frame(frame, bg="#f4f1ea")
    buttons.pack(fill="x", pady=(4, 0))
    tk.Button(buttons, text="取消", width=10, command=cancel).pack(side="right", padx=(8, 0))
    tk.Button(
        buttons,
        text="卸载所选内容",
        width=14,
        bg="#d96b1f",
        fg="white",
        activebackground="#b95817",
        activeforeground="white",
        relief="flat",
        command=confirm,
    ).pack(side="right")

    root.protocol("WM_DELETE_WINDOW", cancel)
    root.update_idletasks()
    width = max(600, root.winfo_reqwidth())
    height = root.winfo_reqheight()
    x = (root.winfo_screenwidth() - width) // 2
    y = (root.winfo_screenheight() - height) // 3
    root.geometry(f"{width}x{height}+{x}+{y}")
    root.mainloop()
    return result["selection"]


def _choose_items_console(game_dir: Path | None, app_dir: Path) -> set[str] | None:
    print("请通过列表选择卸载内容（输入用空格分隔的编号）：")
    print(f"游戏目录：{game_dir or '未检测到'}")
    for index, (key, label, detail, checked) in enumerate(ITEM_DEFINITIONS, start=1):
        mark = "[x]" if checked else "[ ]"
        print(f"{index}. {mark} {label} — {detail}")
    try:
        answer = input("> ").strip()
    except (EOFError, OSError):
        return None
    if not answer:
        return None
    chosen: set[str] = set()
    for token in answer.replace(",", " ").split():
        if token.isdigit():
            number = int(token)
            if 1 <= number <= len(ITEM_DEFINITIONS):
                chosen.add(ITEM_DEFINITIONS[number - 1][0])
    return chosen or None


def _labels(chosen: set[str]) -> list[str]:
    return [label for key, label, _detail, _checked in ITEM_DEFINITIONS if key in chosen]


def run(dry_run: bool = False,
        selection: set[str] | list[str] | tuple[str, ...] | str | None = None,
        remove_game_integration: bool | None = None,
        exe_override: str | None = None,
        app_dir_override: str | None = None,
        game_dir_override: str | None = None) -> dict[str, Any]:
    app_dir = Path(app_dir_override).expanduser() if app_dir_override else default_app_dir()
    exe_path = _manager_executable(exe_override)
    uninstaller_path = _uninstaller_executable()
    game_dir = Path(game_dir_override).expanduser() if game_dir_override else _read_game_path(app_dir)

    chosen: set[str] | None
    if selection is not None:
        chosen = normalize_selection(selection)
    elif remove_game_integration is not None:
        chosen = set(DEFAULT_SELECTION)
        if remove_game_integration:
            chosen |= {"loader", "modhub", "game_state"}
    elif dry_run:
        chosen = set(DEFAULT_SELECTION)
    else:
        chosen = choose_items_dialog(game_dir, app_dir)
        if chosen is None:
            return {"cancelled": True}

    plan = build_plan(
        app_dir,
        exe_path,
        uninstaller_path,
        game_dir,
        selection=chosen,
    )
    if dry_run:
        return {"dry_run": True, "selection": sorted(chosen), "labels": _labels(chosen),
                "plan": plan, "game_dir": str(game_dir) if game_dir else ""}

    result = execute_plan(plan)
    deferred = list(plan.get("deferred", []))
    scheduled = _schedule_self_delete(deferred) if deferred else False
    if deferred and not scheduled:
        for target in deferred:
            error = _unlink(Path(target))
            if error:
                result["errors"].append(error)
    result["deferred"] = deferred
    result["deferred_scheduled"] = scheduled
    result["selection"] = sorted(chosen)
    result["labels"] = _labels(chosen)

    lines = ["GunwrightModManager 所选内容的卸载已完成。", "", "已选择："]
    lines.extend(f"- {label}" for label in result["labels"])
    if result["removed"]:
        lines.append("")
        lines.append("已移除：")
        lines.extend(f"- {item}" for item in result["removed"][:12])
        if len(result["removed"]) > 12:
            lines.append(f"- 以及其余 {len(result['removed']) - 12} 项")
    if deferred:
        lines.append("")
        lines.append("管理器程序与卸载器本身将在退出后自动删除。")
    if result["errors"]:
        lines.append("")
        lines.append("以下项目未能删除（可能被占用）：")
        lines.extend(f"- {item}" for item in result["errors"][:8])
    _message("GunwrightModManager 卸载完成", "\n".join(lines), MB_OK | MB_ICONINFORMATION)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Uninstall GunwrightModManager")
    parser.add_argument("--dry-run", action="store_true", help="print the uninstall plan without changing files")
    parser.add_argument("--select", default=None,
                        help="comma-separated items: manager,appdata,game_state,modhub,loader")
    parser.add_argument("--keep-game", dest="game_integration", action="store_false", default=None,
                        help="keep loader/mod files in the game directory")
    parser.add_argument("--remove-game", dest="game_integration", action="store_true", default=None,
                        help="also remove loader/mod files from the game directory")
    parser.add_argument("--exe", default=None, help="manager executable path (for testing)")
    parser.add_argument("--app-dir", default=None, help="manager app data directory (for testing)")
    parser.add_argument("--game-dir", default=None, help="Gunwright game directory (for testing)")
    args = parser.parse_args(argv)
    result = run(
        dry_run=args.dry_run,
        selection=args.select,
        remove_game_integration=args.game_integration,
        exe_override=args.exe,
        app_dir_override=args.app_dir,
        game_dir_override=args.game_dir,
    )
    if args.dry_run:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if result.get("errors") else 0


if __name__ == "__main__":
    raise SystemExit(main())
