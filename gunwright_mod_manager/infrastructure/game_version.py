"""本机 Gunwright 版本：从游戏目录里的 Unity 资源和包清单读，不联网。

版本号是 Unity 序列化的 `PlayerSettings.bundleVersion`，藏在 `GunwrightDemo_Data/globalgamemanagers`
里，**不是** exe 的版本资源（那个写的是 Unity 自己的版本，例如 `6000.5.9f1`）。
Gunwright 的 beta 构建把它写成 `demo0.2.9` 这种带前缀的形式，这里去掉 `demo` 前缀归一成
`0.2.9`（`raw` 保留原文），版本区间比较用的就是归一后的三段版本。
`Gunwright-package.json` 也在根目录存了一份 `version`，两份都会读；加载器页需要看到
GW 实际存下来的全部版本号，因此同时收集 Unity 引擎版本等标记。
字段在文件头部（实测偏移 ~2 KB），所以只读前 1 MiB 就够。
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

VERSION_FILE = "globalgamemanagers"
VERSION_DIR = "GunwrightDemo_Data"
PACKAGE_MANIFEST = "Gunwright-package.json"
READ_LIMIT = 1 << 20

# 游戏启动时在 Player.log 里写一行构建标记：
# `GUNWRIGHT_BUILD_ID publicVersion=0.2.1 internalVersion=demo0.2.9 channel=public build=...`
# Public 版本号是给玩家看的公开版本，和内部 `demo0.2.9` 不同。
BUILD_ID_PATTERN = re.compile(
    r"GUNWRIGHT_BUILD_ID\b[^\r\n]*\bpublicVersion=([0-9A-Za-z._-]+)"
)

# 本机构建格式（`demo0.2.9`）。先试它：在真实文件里头部范围内只命中一次，且不会和 Unity 版本串混淆。
DEMO_PATTERN = re.compile(rb"demo(\d+(?:\.\d+){2,3})")
# 正式构建可能直接写 `0.3.0` / `1.4.2.0`；要求首段是 0 或 1，避免误抓 Unity 版本 `6000.x.y` 之类的片段。
GENERIC_PATTERN = re.compile(rb"(?<![\d.])(?:0|1)\.\d+\.\d+(?:\.\d+)?(?![\d.])")
# Unity 引擎版本（`6000.5.9f1` 等），只用于列出 GW 目录里储存的全部版本号，不作游戏版本判定。
UNITY_PATTERN = re.compile(rb"(?<![\d.])\d{4}\.\d+\.\d+[abfpx]\d+(?![\w.])")

STATE_OK = "ok"
STATE_LEGACY = "legacy"
STATE_UNREADABLE = "unreadable"
STATE_UNCONFIGURED = "unconfigured"


@dataclass(frozen=True)
class GameVersion:
    """一次读取的结果；`state` 是给界面看的四态，`raw` 保留抓到的原文以便核对。"""

    state: str
    version: str = ""
    raw: str = ""
    source: str = ""
    detail: str = ""
    versions: tuple[str, ...] = field(default_factory=tuple)
    public_version: str = ""

    @staticmethod
    def unconfigured() -> "GameVersion":
        return GameVersion(STATE_UNCONFIGURED, detail="尚未配置 Gunwright 路径")

    def as_dict(self) -> dict[str, object]:
        return {
            "state": self.state,
            "version": self.version,
            "raw": self.raw,
            "source": self.source,
            "detail": self.detail,
            "versions": list(self.versions),
            "public_version": self.public_version,
        }


def _unique(values: list[str]) -> tuple[str, ...]:
    seen: set[str] = set()
    ordered: list[str] = []
    for value in values:
        text = str(value or "").strip()
        if not text or text in seen:
            continue
        seen.add(text)
        ordered.append(text)
    return tuple(ordered)


def _manifest_version(game_dir: Path) -> str:
    manifest = game_dir / PACKAGE_MANIFEST
    if not manifest.is_file():
        return ""
    try:
        payload = json.loads(manifest.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, ValueError):
        return ""
    if not isinstance(payload, dict):
        return ""
    return str(payload.get("version") or "").strip()


def _player_log_candidates() -> list[Path]:
    """Find Unity player logs written by Gunwright (usually under LocalLow)."""
    roots: list[Path] = []
    local_app_data = os.environ.get("LOCALAPPDATA", "").strip()
    if local_app_data:
        roots.append(Path(local_app_data) / "LocalLow")
    home = Path.home()
    roots.extend([
        home / "AppData" / "LocalLow",
        home / ".config" / "unity3d",
    ])
    candidates: list[Path] = []
    seen: set[Path] = set()
    for root in roots:
        if not root.is_dir():
            continue
        company_dirs: list[Path] = []
        default_company = root / "DefaultCompany"
        if default_company.is_dir():
            company_dirs.append(default_company)
        try:
            for child in root.iterdir():
                if child.is_dir() and child not in company_dirs and "gunwright" in child.name.lower():
                    company_dirs.append(child)
        except OSError:
            pass
        for base in company_dirs:
            try:
                children = list(base.iterdir())
            except OSError:
                continue
            for child in children:
                if not child.is_dir() or "gunwright" not in child.name.lower():
                    continue
                for name in ("Player.log", "Player-prev.log"):
                    path = child / name
                    if path not in seen and path.is_file():
                        seen.add(path)
                        candidates.append(path)
    candidates.sort(key=lambda item: (item.name == "Player.log", _mtime(item)), reverse=True)
    return candidates


def _mtime(path: Path) -> float:
    try:
        return path.stat().st_mtime
    except OSError:
        return 0.0


def read_public_version() -> str:
    """Read the latest ``publicVersion`` from Gunwright's Unity player log."""
    for path in _player_log_candidates():
        try:
            with path.open("rb") as handle:
                head = handle.read(READ_LIMIT)
        except OSError:
            continue
        text = head.decode("utf-8", "ignore")
        matches = BUILD_ID_PATTERN.findall(text)
        if matches:
            return matches[-1]
    return ""


def _stored_runtime_versions(game_dir: Path) -> list[str]:
    """Collect version files stored in the GW folder (Doorstop, bundled .NET)."""
    found: list[str] = []
    doorstop = game_dir / ".doorstop_version"
    try:
        raw = doorstop.read_text(encoding="utf-8", errors="ignore").strip()
    except OSError:
        raw = ""
    if raw and re.match(r"^\d+(?:\.\d+){1,3}$", raw):
        found.append(raw)
    dotnet = game_dir / "dotnet" / ".version"
    try:
        lines = dotnet.read_text(encoding="utf-8", errors="ignore").splitlines()
    except OSError:
        lines = []
    for line in lines:
        text = line.strip()
        if re.match(r"^\d+(?:\.\d+){1,3}$", text):
            found.append(text)
    return found


def _manager_version_markers(head: bytes) -> list[tuple[int, str, str, str]]:
    """Return (offset, kind, raw, normalized) for every version marker in the header."""
    markers: list[tuple[int, str, str, str]] = []
    occupied: list[tuple[int, int]] = []

    def overlaps(start: int, end: int) -> bool:
        return any(start < right and end > left for left, right in occupied)

    for match in DEMO_PATTERN.finditer(head):
        raw = match.group().decode("ascii", "replace")
        normalized = match.group(1).decode("ascii", "replace")
        markers.append((match.start(), "game", raw, normalized))
        occupied.append((match.start(), match.end()))
    for match in GENERIC_PATTERN.finditer(head):
        if overlaps(match.start(), match.end()):
            continue
        text = match.group().decode("ascii", "replace")
        markers.append((match.start(), "game", text, text))
        occupied.append((match.start(), match.end()))
    for match in UNITY_PATTERN.finditer(head):
        if overlaps(match.start(), match.end()):
            continue
        text = match.group().decode("ascii", "replace")
        markers.append((match.start(), "unity", text, text))
        occupied.append((match.start(), match.end()))
    markers.sort(key=lambda item: item[0])
    return markers


def read_game_version(game_dir: Path) -> GameVersion:
    """读游戏版本；读不到不是异常，而是 `unreadable` 状态。"""
    root = Path(game_dir).expanduser()
    path = root / VERSION_DIR / VERSION_FILE
    source = f"{VERSION_DIR}/{VERSION_FILE}"
    manifest_raw = _manifest_version(root)
    public_version = read_public_version()
    all_versions: list[str] = []
    if public_version:
        all_versions.append(f"public:{public_version}")
    if manifest_raw:
        all_versions.append(manifest_raw)
    all_versions.extend(_stored_runtime_versions(root))
    try:
        with path.open("rb") as handle:
            head = handle.read(READ_LIMIT)
    except OSError as exc:
        if manifest_raw:
            return GameVersion(
                STATE_OK,
                version=_normalize_manifest_version(manifest_raw),
                raw=manifest_raw,
                source=PACKAGE_MANIFEST,
                versions=_unique(all_versions),
                public_version=public_version,
            )
        return GameVersion(
            STATE_UNREADABLE,
            source=source,
            detail=f"读不到 {source}：{exc.strerror or exc}",
            versions=_unique(all_versions),
            public_version=public_version,
        )

    markers = _manager_version_markers(head)
    all_versions.extend(raw for _, _, raw, _ in markers)
    game_markers = [item for item in markers if item[1] == "game"]
    if game_markers:
        # 优先 demo 前缀（现有构建），否则取第一个普通版本号。
        chosen = next((item for item in game_markers if item[2].lower().startswith("demo")), game_markers[0])
        _, _, raw, normalized = chosen
        return GameVersion(
            STATE_OK,
            version=normalized,
            raw=raw,
            source=source,
            versions=_unique(all_versions),
            public_version=public_version,
        )
    if manifest_raw:
        return GameVersion(
            STATE_OK,
            version=_normalize_manifest_version(manifest_raw),
            raw=manifest_raw,
            source=PACKAGE_MANIFEST,
            versions=_unique(all_versions),
            public_version=public_version,
        )
    return GameVersion(
        STATE_UNREADABLE,
        source=source,
        detail=f"{source} 里没有版本号",
        versions=_unique(all_versions),
        public_version=public_version,
    )


def _normalize_manifest_version(raw: str) -> str:
    text = raw.strip()
    if text.lower().startswith("demo"):
        candidate = text[4:]
        if re.match(r"^\d+(?:\.\d+){2,3}$", candidate):
            return candidate
    return text
