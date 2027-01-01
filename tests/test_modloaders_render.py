"""在 Node 里真实执行加载器页的渲染逻辑。

覆盖每张卡的构成：名字、已装/最新版本、状态芯片、动作按钮、页面链接，以及依赖 / 推荐 /
「提供」三块（可安装类型 → 安装目录），还有两个写操作的接口接线。没有 node 时自动跳过。
"""

from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HARNESS = Path(__file__).resolve().parent / "fixtures" / "client_ui" / "render_modloaders_harness.js"
CLIENT_UI = Path(__file__).resolve().parent.parent / "gunwright_mod_manager" / "presentation" / "client_ui"
NODE = shutil.which("node")


def modloader(
        loader_id: str = "lavagang.melonloader",
        *,
        installed: bool = False,
        installed_version: str = "",
        latest_version: str = "0.7.3",
        update_available: bool = False,
        compatible: str = "compatible",
        files: int = 0,
) -> dict:
    return {
        "id": loader_id,
        "name": loader_id.rsplit(".", 1)[-1],
        "display_name": {"en": loader_id, "zh": loader_id},
        "description": {"en": "A mod loader.", "zh": "一个模组加载器。"},
        "repository": "LavaGang/MelonLoader",
        "page_url": "https://github.com/LavaGang/MelonLoader",
        "category": "utility",
        "tags": ["modloader"],
        "installed": installed,
        "installed_version": installed_version,
        "latest_version": latest_version,
        "update_available": update_available,
        "compatible": compatible,
        "supply": [
            {"type": "melonloader:core", "directory": "{Gunwright}"},
            {"type": "melonloader:mod", "directory": "{Gunwright}/Mods"},
        ],
        "dependencies": [{"id": "gunwright.mod-api", "version": ">=0.4.0", "when": "*"}],
        "companions": [{"id": "hans21223.gunwright-mod-loader", "version": "*"}],
        "recommendations": ["local.gunwright.buildertools"],
        "files": files,
    }


def environment(*, installed: bool = True, versions: list[str] | None = None) -> dict:
    return {
        "gunwright": {
            "state": "ok",
            "version": "0.2.53.2",
            "versions": versions if versions is not None else ["demo0.2.53.2", "6000.5.9f1"],
        },
        "loaders": {
            "lavagang.melonloader": {
                "installed": installed,
                "version": "0.7.3" if installed else None,
                "latest_version": "0.7.3",
                "used_version": "0.7.3",
            },
        },
        "environment": {"state": "ok", "entry": None, "loader": "", "table_source": "registry"},
        "revision": 1,
    }


def texts(node) -> list[str]:
    found = [node["text"]] if node.get("text") else []
    for child in node.get("children") or []:
        found.extend(texts(child))
    return found


def flatten(node) -> list[dict]:
    found = [node]
    for child in node.get("children") or []:
        found.extend(flatten(child))
    return found


def find(node, predicate):
    for candidate in flatten(node):
        if predicate(candidate):
            return candidate
    return None


@unittest.skipIf(NODE is None, "node is not available")
class ModloadersRenderHarnessTests(unittest.TestCase):
    def _render(self, **payload) -> dict:
        payload.setdefault("packages", [])
        payload.setdefault("environment", environment())
        with tempfile.TemporaryDirectory() as directory:
            payload_path = Path(directory) / "payload.json"
            payload_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            completed = subprocess.run(
                [NODE, str(HARNESS), str(CLIENT_UI), str(payload_path)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=60,
            )
            self.assertEqual(completed.returncode, 0, (completed.stdout or "") + (completed.stderr or ""))
            return json.loads(completed.stdout or "{}")

    def test_a_card_shows_versions_chip_action_and_the_three_detail_blocks(self) -> None:
        result = self._render(modloaders=[modloader(
            installed=True, installed_version="0.7.2", latest_version="0.7.3",
            update_available=True, files=131,
        )])

        self.assertIsNone(result["error"])
        self.assertEqual(result["count"], "1 mod loaders")
        card = result["cards"][0]
        self.assertEqual(card["className"], "modloader-card")
        title = find(card, lambda node: node["className"] == "modloader-title")
        self.assertEqual(texts(title), ["lavagang.melonloader", "Update available"])
        chip = find(title, lambda node: node["className"].startswith("state-chip"))
        self.assertIn("update", chip["className"])
        versions = find(card, lambda node: node["className"] == "modloader-versions")
        self.assertIn("0.7.2", versions["text"])
        self.assertIn("0.7.3", versions["text"])
        self.assertIn("131 files", " ".join(texts(card)))
        self.assertEqual(
            [button["text"] for button in result["buttons"][0]],
            [],
            "加载器页只提供预览，不再提供下载、安装、卸载或仓库跳转",
        )

        sections = next(
            child for child in card["children"] if child["className"].startswith("detail-sections")
        )
        self.assertIsNotNone(find(sections, lambda node: node["text"] == "DEPENDENCIES"))
        self.assertIsNotNone(find(sections, lambda node: node["text"] == "RECOMMENDED MODS"))

    def test_the_supply_block_lists_each_type_with_its_install_directory(self) -> None:
        result = self._render(modloaders=[modloader()])

        card = result["cards"][0]
        block = find(card, lambda node: node["text"] == "PROVIDES")
        self.assertIsNotNone(block, "「提供」那一块要说清每种类型装到哪里")
        section = next(
            child for child in card["children"]
            if child["className"] == "dependency-section" and find(child, lambda node: node["text"] == "PROVIDES")
        )
        lines = [line for line in flatten(section) if line["className"] == "dependency-line"]
        self.assertEqual(
            [texts(line) for line in lines],
            [
                ["melonloader:core", "{Gunwright}"],
                ["melonloader:mod", "{Gunwright}/Mods"],
            ],
        )

    def test_dependencies_and_recommendations_are_rendered(self) -> None:
        result = self._render(modloaders=[modloader()])

        card = result["cards"][0]
        dependencies = find(card, lambda node: node["text"] == "DEPENDENCIES")
        self.assertIsNotNone(dependencies)
        self.assertIn("gunwright.mod-api", " ".join(texts(card)))
        self.assertIn(">=0.4.0", " ".join(texts(card)))
        self.assertIsNotNone(find(card, lambda node: node["text"] == "COMPANIONS"))
        self.assertIn("hans21223.gunwright-mod-loader", " ".join(texts(card)))
        self.assertIsNotNone(find(card, lambda node: node["text"] == "RECOMMENDED MODS"))
        self.assertIn("local.gunwright.buildertools", " ".join(texts(card)))

    def test_an_uninstalled_loader_only_shows_preview_and_incompatible_chip(self) -> None:
        result = self._render(modloaders=[modloader(compatible="incompatible")])

        chip = find(result["cards"][0], lambda node: node["className"].startswith("state-chip"))
        self.assertEqual(chip["text"], "Incompatible")
        self.assertEqual(result["buttons"][0], [], "只提供预览，不提供手动安装")

    def test_an_installed_up_to_date_loader_only_shows_preview(self) -> None:
        result = self._render(modloaders=[modloader(installed=True, installed_version="0.7.3")])

        chip = find(result["cards"][0], lambda node: node["className"].startswith("state-chip"))
        self.assertEqual(chip["text"], "Installed")
        self.assertEqual(result["buttons"][0], [], "只提供预览，不提供手动重装或卸载")

    def test_the_loader_page_lists_all_gw_versions(self) -> None:
        result = self._render(modloaders=[modloader()])

        self.assertFalse(result["gwVersions"]["hidden"])
        self.assertIn("demo0.2.53.2", result["gwVersions"]["text"])
        self.assertIn("6000.5.9f1", result["gwVersions"]["text"])

    def test_loader_actions_are_not_available(self) -> None:
        """加载器页只预览：没有安装/重装/卸载/仓库按钮，也不发手动变更命令。"""
        result = self._render(
            modloaders=[modloader(installed=True, installed_version="0.7.3")],
            click_primary=0,
            click_remove=0,
        )

        calls = [entry["args"] for entry in result["apiCalls"] if entry.get("kind") == "call"]
        self.assertNotIn("enqueue_install", [entry[0] for entry in calls])
        self.assertNotIn("remove_modloader", [entry[0] for entry in calls])
        self.assertEqual(result["buttons"][0], [])

    def test_the_sidebar_lists_installed_loaders(self) -> None:
        result = self._render(modloaders=[modloader()])

        self.assertEqual(result["sidebar"]["loaders"], ["lavagang.melonloader 0.7.3"])

    def test_the_sidebar_lists_no_loader_when_none_is_installed(self) -> None:
        result = self._render(modloaders=[modloader()], environment=environment(installed=False))

        self.assertEqual(result["sidebar"]["loaders"], [])

    def test_the_sidebar_catches_up_when_the_registry_loads(self) -> None:
        """启动先读一次环境（那时还没有注册表），注册表随目录加载后再读一次。

        两次读数之间 `revision` 不动，但加载器清单从空变成「装了 0.7.3」—— 左下角必须跟上。
        """
        before_registry = {
            "gunwright": {"state": "ok", "version": "0.2.53.2", "versions": ["demo0.2.53.2"]},
            "loaders": {},
            "environment": {"state": "unknown", "entry": None, "loader": "", "table_source": "missing"},
            "revision": 0,
        }
        after_registry = environment()
        after_registry["revision"] = 0

        result = self._render(
            modloaders=[modloader(installed=True, installed_version="0.7.3")],
            environment=None,
            environment_sequence=[before_registry, after_registry],
        )

        self.assertIsNone(result["error"])
        self.assertEqual(result["sidebar"]["loaders"], ["lavagang.melonloader 0.7.3"])

    def test_an_empty_catalog_says_so(self) -> None:
        result = self._render(modloaders=[])

        self.assertEqual(result["count"], "0 mod loaders")
        self.assertEqual(result["cards"][0]["className"], "empty-list")
        self.assertEqual(result["cards"][0]["children"][0]["text"], "The registry has no loader package")


if __name__ == "__main__":
    unittest.main()
