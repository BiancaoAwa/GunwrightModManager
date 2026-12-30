"""本机 Gunwright 版本：从游戏目录里的 Unity 资源读，不联网。

版本号是 Unity 序列化的 `PlayerSettings.bundleVersion`，藏在 `GunwrightDemo_Data/globalgamemanagers`
里，**不是** exe 的版本资源（那个写的是 Unity 自己的版本，例如 `6000.5.9f1`）。
Gunwright 的 beta 构建把它写成 `demo0.2.9` 这种带前缀的形式，这里去掉 `demo` 前缀归一成
`0.2.9`（`raw` 保留原文），版本区间比较用的就是归一后的三段版本。
字段在文件头部（实测偏移 ~2 KB），所以只读前 1 MiB 就够。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

VERSION_FILE = "globalgamemanagers"
VERSION_DIR = "GunwrightDemo_Data"
READ_LIMIT = 1 << 20

# 本机构建格式（`demo0.2.9`）。先试它：在真实文件里头部范围内只命中一次，且不会和 Unity 版本串混淆。
DEMO_PATTERN = re.compile(rb"demo(\d+(?:\.\d+){2,3})")
# 正式构建可能直接写 `0.3.0` / `1.4.2.0`；要求首段是 0 或 1，避免误抓 Unity 版本 `6000.x.y` 之类的片段。
GENERIC_PATTERN = re.compile(rb"(?<![\d.])(?:0|1)\.\d+\.\d+(?:\.\d+)?(?![\d.])")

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

    @staticmethod
    def unconfigured() -> "GameVersion":
        return GameVersion(STATE_UNCONFIGURED, detail="尚未配置 Gunwright 路径")

    def as_dict(self) -> dict[str, str]:
        return {
            "state": self.state,
            "version": self.version,
            "raw": self.raw,
            "source": self.source,
            "detail": self.detail,
        }


def read_game_version(game_dir: Path) -> GameVersion:
    """读游戏版本；读不到不是异常，而是 `unreadable` 状态。"""
    path = Path(game_dir).expanduser() / VERSION_DIR / VERSION_FILE
    source = f"{VERSION_DIR}/{VERSION_FILE}"
    try:
        with path.open("rb") as handle:
            head = handle.read(READ_LIMIT)
    except OSError as exc:
        return GameVersion(STATE_UNREADABLE, source=source, detail=f"读不到 {source}：{exc.strerror or exc}")

    demo = DEMO_PATTERN.search(head)
    if demo is not None:
        raw = demo.group().decode("ascii", "replace")
        version = demo.group(1).decode("ascii", "replace")
        return GameVersion(STATE_OK, version=version, raw=raw, source=source)

    generic = GENERIC_PATTERN.search(head)
    if generic is not None:
        text = generic.group().decode("ascii", "replace")
        return GameVersion(STATE_OK, version=text, raw=text, source=source)

    return GameVersion(STATE_UNREADABLE, source=source, detail=f"{source} 里没有版本号")
