from ..infrastructure.defaults import MANAGER_REPOSITORY

MANAGER_REPOSITORY_URL = f"https://github.com/{MANAGER_REPOSITORY}"
# 这个分支没有独立的注册表官网：注册表入口先指到仓库，配好索引地址后由界面自己显示。
REGISTRY_WEBSITE_URL = MANAGER_REPOSITORY_URL
