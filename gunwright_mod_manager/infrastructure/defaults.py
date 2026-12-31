from __future__ import annotations

import os
from pathlib import Path

# 索引目录：客户端从这里分别取 packages.json、environment.json 与 diagnosis.json。
HOSTED_REGISTRY_URL = "https://biancaoawa.github.io/GunwrightRegistry"
DEFAULT_INDEX_URL = HOSTED_REGISTRY_URL

# 管理器自己的发布就放在注册表仓库里：tag `v<版本>`，资产是各平台的单文件（`GunwrightModManager.exe`、
# `GunwrightModManager-linux-x64`）与各自的 `.sha256`。
MANAGER_REPOSITORY = "BiancaoAwa/GunwrightModManager"


def default_app_dir() -> Path:
    local = os.environ.get("LOCALAPPDATA")
    return Path(local) / "GunwrightModManager" if local else Path.home() / ".gunwright-mod-manager"
