"""`{UserData}` 根的实际位置：Gunwright 的用户数据目录（Unity 的 `persistentDataPath`）。

Windows 下是 `%USERPROFILE%\\AppData\\LocalLow\\DefaultCompany\\Gunwright Beta`（游戏存档、蓝图、
日志都在这里）。`LocalLow` 与 `%LOCALAPPDATA%`（`...\\AppData\\Local`）同级，所以从
`LOCALAPPDATA` 往上退一级再拼公司与产品名；环境变量缺失时退回 `~/AppData/LocalLow`。
解析结果进程内只算一次。其他平台（开发机或 CI）退回 `~/.local/share/GunwrightBeta`。
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

USER_DATA_COMPANY = "DefaultCompany"
USER_DATA_PRODUCT = "Gunwright Beta"


@lru_cache(maxsize=1)
def user_data_directory() -> Path:
    """Gunwright 的用户数据目录；解析不出来就报错，不猜一个位置出来。"""
    if os.name != "nt":
        return Path.home() / ".local" / "share" / "GunwrightBeta"
    local = os.environ.get("LOCALAPPDATA", "").strip()
    if local:
        base = Path(local).parent / "LocalLow"
    else:
        home = os.environ.get("USERPROFILE", "").strip()
        base = (Path(home) if home else Path.home()) / "AppData" / "LocalLow"
    return base / USER_DATA_COMPANY / USER_DATA_PRODUCT
