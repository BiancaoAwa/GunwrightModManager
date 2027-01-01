"""卸载器的规划与执行逻辑（不弹窗、不删除真实环境）。"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import uninstaller


class UninstallerTests(unittest.TestCase):
    def test_plan_removes_manager_data_and_keeps_game_assets_by_default(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            app_dir = root / "appdata"
            game = root / "game"
            exe = root / "GunwrightModManager.exe"
            plan = uninstaller.build_plan(
                app_dir,
                exe,
                None,
                game,
                remove_game_integration=False,
            )

            self.assertIn(str(app_dir), plan["directories"])
            self.assertNotIn(str(game / "BepInEx"), plan["directories"])
            self.assertIn(str(exe), plan["deferred"])

    def test_plan_with_game_integration_removes_loader_and_state(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            game = root / "game"
            plan = uninstaller.build_plan(
                root / "appdata",
                root / "GunwrightModManager.exe",
                None,
                game,
                remove_game_integration=True,
            )

            for name in ("BepInEx", "dotnet", "GunwrightModManager"):
                self.assertIn(str(game / name), plan["directories"])
            for name in ("winhttp.dll", "doorstop_config.ini", ".doorstop_version"):
                self.assertIn(str(game / name), plan["files"])

    def test_execute_plan_removes_only_existing_targets(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            app_dir = root / "appdata"
            (app_dir / "cache").mkdir(parents=True)
            (app_dir / "config.json").write_text("{}", encoding="utf-8")
            game = root / "game"
            game.mkdir()
            (game / "winhttp.dll").write_bytes(b"proxy")
            plan = uninstaller.build_plan(
                app_dir,
                None,
                None,
                game,
                remove_game_integration=False,
            )
            plan["files"] = [str(game / "winhttp.dll"), str(game / "missing.txt")]

            result = uninstaller.execute_plan(plan)

            self.assertEqual(result["errors"], [])
            self.assertFalse(app_dir.exists())
            self.assertFalse((game / "winhttp.dll").exists())
            self.assertEqual(result["removed"], [str(game / "winhttp.dll"), str(app_dir)])

    def test_selection_limits_targets_to_the_chosen_list_items(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            game = root / "game"
            plugin = game / "BepInEx" / "plugins"
            plugin.mkdir(parents=True)
            (plugin / "GunwrightModHub.dll").write_bytes(b"modhub")
            plan = uninstaller.build_plan(
                root / "appdata",
                root / "GunwrightModManager.exe",
                None,
                game,
                selection={"modhub"},
            )

            self.assertEqual(
                plan["files"],
                [
                    str(plugin / "GunwrightModAPI.Core.dll"),
                    str(plugin / "GunwrightModAPI.Core.dll.disable"),
                    str(plugin / "GunwrightModAPI.Core.dll.disabled"),
                    str(plugin / "GunwrightModAPI.Contracts.dll"),
                    str(plugin / "GunwrightModAPI.Contracts.dll.disable"),
                    str(plugin / "GunwrightModAPI.Contracts.dll.disabled"),
                    str(plugin / "GunwrightModAPI.dll"),
                    str(plugin / "GunwrightModAPI.dll.disable"),
                    str(plugin / "GunwrightModAPI.dll.disabled"),
                    str(plugin / "GunwrightModHub.dll"),
                    str(plugin / "GunwrightModHub.dll.disable"),
                    str(plugin / "GunwrightModHub.dll.disabled"),
                ],
            )
            self.assertEqual(plan["directories"], [])
            self.assertEqual(plan["deferred"], [])

    def test_selection_lists_game_state_and_appdata_separately(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            game = root / "game"
            plan = uninstaller.build_plan(
                root / "appdata",
                None,
                None,
                game,
                selection={"appdata", "game_state"},
            )

            self.assertIn(str(root / "appdata"), plan["directories"])
            self.assertIn(str(game / "GunwrightModManager"), plan["directories"])
            self.assertNotIn(str(game / "BepInEx"), plan["directories"])

    def test_dry_run_reads_the_game_path_from_config(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            app_dir = root / "appdata"
            game = root / "game"
            app_dir.mkdir()
            game.mkdir()
            (app_dir / "config.json").write_text(
                json.dumps({"game_path": str(game)}), encoding="utf-8"
            )

            result = uninstaller.run(dry_run=True, app_dir_override=str(app_dir))

            self.assertTrue(result["dry_run"])
            self.assertEqual(result["game_dir"], str(game))
            self.assertTrue(app_dir.exists(), "dry-run 不能真的删除文件")
            self.assertTrue(game.exists())


if __name__ == "__main__":
    unittest.main()
