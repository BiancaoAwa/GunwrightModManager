import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from gunwright_mod_manager.application import bundled_components
from gunwright_mod_manager.application.bundled_components import (
    BEPINEX_ARCHIVE_NAME,
    MODAPI_CONTRACTS_DLL_NAME,
    MODAPI_CORE_DLL_NAME,
    MODAPI_DLL_NAME,
    MODHUB_DLL_NAME,
    bundled_resources_dir,
    ensure_bundled_components,
    record_manager_entry,
)
from gunwright_mod_manager.application.local_import import BEPINEX_LOADER_ID
from gunwright_mod_manager.application.service import ModManagerService
from gunwright_mod_manager.infrastructure.manager_paths import manager_path_file, state_file_path
from gunwright_mod_manager.infrastructure.state import StateStore


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    digest.update(path.read_bytes())
    return digest.hexdigest()


class BundledComponentsTests(unittest.TestCase):
    def _game(self, root: Path) -> Path:
        game = root / "game"
        game.mkdir()
        (game / "GunwrightDemo.exe").write_bytes(b"fake")
        return game

    def test_provisions_bundled_loader_and_modhub_once(self):
        resources = bundled_resources_dir()
        self.assertIsNotNone(resources, "resources/builtin should exist in the repo")
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            game = self._game(root)
            service = ModManagerService(root / "app")

            first = ensure_bundled_components(service, game)
            self.assertTrue(first.loader_installed)
            self.assertTrue(first.mod_installed)
            self.assertEqual(first.mod_version, "0.1.0")
            self.assertTrue(first.loader_version.startswith("6."))
            self.assertEqual(first.skipped, "")

            self.assertTrue((game / "winhttp.dll").is_file())
            self.assertTrue((game / "BepInEx" / "core").is_dir())
            installed_dll = game / "BepInEx" / "plugins" / MODHUB_DLL_NAME
            self.assertTrue(installed_dll.is_file())
            self.assertEqual(
                _sha256(installed_dll),
                _sha256(Path(resources) / MODHUB_DLL_NAME),
            )
            installed_api = game / "BepInEx" / "plugins" / MODAPI_DLL_NAME
            self.assertTrue(installed_api.is_file())
            self.assertEqual(
                _sha256(installed_api),
                _sha256(Path(resources) / MODAPI_DLL_NAME),
            )
            installed_api_core = game / "BepInEx" / "plugins" / MODAPI_CORE_DLL_NAME
            self.assertTrue(installed_api_core.is_file())
            self.assertEqual(
                _sha256(installed_api_core),
                _sha256(Path(resources) / MODAPI_CORE_DLL_NAME),
            )
            installed_api_contracts = game / "BepInEx" / "plugins" / MODAPI_CONTRACTS_DLL_NAME
            self.assertTrue(installed_api_contracts.is_file())
            self.assertEqual(
                _sha256(installed_api_contracts),
                _sha256(Path(resources) / MODAPI_CONTRACTS_DLL_NAME),
            )

            state = StateStore(state_file_path(game)).load()
            modapi_record = state["packages"]["local.gunwright.modapi"]
            self.assertIn("BepInEx/plugins/GunwrightModAPI.Core.dll", modapi_record["files"])
            self.assertIn("BepInEx/plugins/GunwrightModAPI.Contracts.dll", modapi_record["files"])
            self.assertIn("BepInEx/plugins/GunwrightModAPI.dll", modapi_record["files"])
            self.assertIn(BEPINEX_LOADER_ID, state["packages"])
            self.assertIn("local.gunwright.modapi", state["packages"])
            self.assertIn("local.gunwright.modhub", state["packages"])
            self.assertEqual(state["packages"]["local.gunwright.modapi"]["version"], "0.1.0")
            self.assertEqual(state["packages"]["local.gunwright.modhub"]["version"], "0.1.0")

            recorded = manager_path_file(game).read_text(encoding="utf-8").strip()
            self.assertTrue(Path(recorded).is_absolute())
            self.assertTrue(Path(recorded).is_file())

            second = ensure_bundled_components(service, game)
            self.assertFalse(second.loader_installed)
            self.assertFalse(second.mod_installed)
            self.assertEqual(second.skipped, "up_to_date")

    def test_reinstalls_incomplete_loader_runtime(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            game = self._game(root)
            service = ModManagerService(root / "app")
            ensure_bundled_components(service, game)
            doorstop = game / "doorstop_config.ini"
            doorstop.unlink()

            result = ensure_bundled_components(service, game)

            self.assertTrue(result.loader_installed)
            self.assertTrue(doorstop.is_file())
            self.assertEqual(result.skipped, "")

    def test_respects_disabled_modhub(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            game = self._game(root)
            service = ModManagerService(root / "app")
            ensure_bundled_components(service, game)
            installed_dll = game / "BepInEx" / "plugins" / MODHUB_DLL_NAME
            disabled = installed_dll.with_name(installed_dll.name + ".disable")
            installed_dll.rename(disabled)

            result = ensure_bundled_components(service, game)

            self.assertEqual(result.skipped, "up_to_date")
            self.assertFalse(installed_dll.exists())
            self.assertTrue(disabled.is_file())

    def test_skips_while_game_is_running(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            game = self._game(root)
            service = ModManagerService(root / "app")
            with patch.object(bundled_components, "gunwright_is_running", return_value=True):
                result = ensure_bundled_components(service, game)

            self.assertEqual(result.skipped, "game_running")
            self.assertFalse((game / "winhttp.dll").exists())
            self.assertFalse((game / "BepInEx").exists())

    def test_records_manager_entry_for_shell_mod(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            game = self._game(root)
            entry = root / "GunwrightModManager.exe"
            target = record_manager_entry(game, entry=entry)
            self.assertEqual(target, manager_path_file(game))
            self.assertEqual(target.read_text(encoding="utf-8").strip(), str(entry.resolve()))

    def test_repairs_unreadable_manager_path_file(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            game = self._game(root)
            target = manager_path_file(game)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(b"\xff\xfe\x00broken")
            entry = root / "GunwrightModManager.exe"

            recorded = record_manager_entry(game, entry=entry)

            self.assertEqual(recorded, target)
            self.assertEqual(target.read_text(encoding="utf-8").strip(), str(entry.resolve()))

    def test_reports_missing_bundled_resources(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            game = self._game(root)
            service = ModManagerService(root / "app")
            result = ensure_bundled_components(service, game, resources_dir=root / "missing")
            self.assertEqual(result.skipped, "bundled_resources_missing")

    def test_bundled_resource_files_are_present(self):
        resources = bundled_resources_dir()
        self.assertIsNotNone(resources)
        self.assertTrue((Path(resources) / MODHUB_DLL_NAME).is_file())
        self.assertTrue((Path(resources) / MODAPI_DLL_NAME).is_file())
        self.assertTrue((Path(resources) / MODAPI_CORE_DLL_NAME).is_file())
        self.assertTrue((Path(resources) / MODAPI_CONTRACTS_DLL_NAME).is_file())
        self.assertTrue((Path(resources) / BEPINEX_ARCHIVE_NAME).is_file())


if __name__ == "__main__":
    unittest.main()
