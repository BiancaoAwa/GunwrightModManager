from __future__ import annotations

import tempfile
import unittest
import zipfile
from pathlib import Path

from gunwright_mod_manager.application import local_import
from gunwright_mod_manager.application.service import ModManagerService

FIXTURE_DLL = (
    Path(__file__).resolve().parents[1]
    / "tests"
    / "fixtures"
    / "dll_metadata"
    / "dll"
    / "BepInExFixture.dll"
)


def _make_game(root: Path) -> Path:
    game = root / "game"
    game.mkdir()
    (game / "GunwrightDemo.exe").write_bytes(b"demo")
    return game


def _write_zip(path: Path, entries: dict[str, bytes | Path]) -> Path:
    with zipfile.ZipFile(path, "w") as archive:
        for name, content in entries.items():
            if isinstance(content, Path):
                archive.writestr(name, content.read_bytes())
            else:
                archive.writestr(name, content)
    return path


class LocalZipImportTests(unittest.TestCase):
    def setUp(self) -> None:
        self._directory = tempfile.TemporaryDirectory()
        self.root = Path(self._directory.name)
        self.game = _make_game(self.root)
        self.app = self.root / "app"
        self.app.mkdir()
        self.service = ModManagerService(app_dir=self.app)

    def tearDown(self) -> None:
        self._directory.cleanup()

    def _bundle_zip(self, name: str = "ModBundle.zip", plugin: str = "FixturePlugin.dll") -> Path:
        return _write_zip(self.root / name, {
            "ModBundle/BepInEx/plugins/" + plugin: FIXTURE_DLL,
            "ModBundle/BepInEx/plugins/FixturePlugin.pdb": b"symbols",
            "ModBundle/winhttp.dll": b"proxy",
            "ModBundle/doorstop_config.ini": b"[General]",
            "ModBundle/BepInEx/core/BepInEx.Core.dll": b"core",
            "ModBundle/BepInEx/config/BepInEx.cfg": b"config",
            "ModBundle/dotnet/runtime.dll": b"runtime",
            "ModBundle/README.txt": b"readme",
        })

    def test_preview_reads_plugin_identity_and_files(self) -> None:
        archive = self._bundle_zip()
        preview = self.service.preview_local_zip(archive, self.game)

        self.assertEqual(preview.package_id, "fixture.bepinex-plugin")
        self.assertEqual(preview.name, "Fixture BepInEx Plugin")
        self.assertEqual(preview.version, "3.1.4")
        self.assertEqual(preview.plugin_guid, "fixture.bepinex-plugin")
        self.assertTrue(preview.bundled_bepinex)
        self.assertTrue(preview.install_bepinex)
        self.assertEqual(preview.bepinex_version, "6.0.0")
        targets = [item.target for item in preview.files if item.kind == "plugin"]
        self.assertEqual(targets, ["BepInEx/plugins/FixturePlugin.dll", "BepInEx/plugins/FixturePlugin.pdb"])
        loader_targets = {item.target for item in preview.files if item.kind == "loader"}
        self.assertIn("winhttp.dll", loader_targets)
        self.assertIn("BepInEx/core/BepInEx.Core.dll", loader_targets)
        self.assertIn("dotnet/runtime.dll", loader_targets)

    def test_import_bundle_installs_plugin_and_bundled_loader(self) -> None:
        archive = self._bundle_zip()
        result = self.service.import_local_zip(archive, self.game)

        self.assertEqual(result["package_id"], "fixture.bepinex-plugin")
        self.assertTrue(result["loader_installed"])
        self.assertEqual(result["version"], "3.1.4")
        plugin = self.game / "BepInEx" / "plugins" / "FixturePlugin.dll"
        self.assertEqual(plugin.read_bytes(), FIXTURE_DLL.read_bytes())
        self.assertTrue((self.game / "BepInEx" / "plugins" / "FixturePlugin.pdb").is_file())
        self.assertTrue((self.game / "winhttp.dll").is_file())
        self.assertTrue((self.game / "BepInEx" / "core" / "BepInEx.Core.dll").is_file())
        self.assertTrue((self.game / "dotnet" / "runtime.dll").is_file())
        self.assertFalse((self.game / "README.txt").exists())
        records = self.service.installed(self.game)
        self.assertIn("fixture.bepinex-plugin", records)
        self.assertIn("bepinex.bepinex-be", records)
        self.assertEqual(records["bepinex.bepinex-be"]["kind"], "modloader")

        removed, _warnings = self.service.remove("fixture.bepinex-plugin", self.game)
        self.assertEqual(removed, ["fixture.bepinex-plugin"])
        self.assertFalse(plugin.exists())
        self.assertTrue((self.game / "BepInEx" / "core" / "BepInEx.Core.dll").is_file())

        removed_loader, _warnings = self.service.remove("bepinex.bepinex-be", self.game)
        self.assertEqual(removed_loader, ["bepinex.bepinex-be"])
        self.assertFalse((self.game / "BepInEx").exists())
        self.assertFalse((self.game / "winhttp.dll").exists())

    def test_existing_bepinex_skips_bundled_runtime(self) -> None:
        (self.game / "BepInEx" / "core").mkdir(parents=True)
        (self.game / "BepInEx" / "core" / "BepInEx.Core.dll").write_bytes(b"existing")
        (self.game / "winhttp.dll").write_bytes(b"existing-proxy")
        (self.game / "doorstop_config.ini").write_bytes(b"[General]")
        archive = self._bundle_zip()

        preview = self.service.preview_local_zip(archive, self.game)
        self.assertTrue(preview.bepinex_installed)
        self.assertFalse(preview.install_bepinex)
        self.assertTrue(all(item.kind == "plugin" for item in preview.files))

        result = self.service.import_local_zip(archive, self.game)
        self.assertFalse(result["loader_installed"])
        self.assertEqual((self.game / "BepInEx" / "core" / "BepInEx.Core.dll").read_bytes(), b"existing")
        self.assertEqual((self.game / "winhttp.dll").read_bytes(), b"existing-proxy")
        self.assertNotIn("bepinex.bepinex-be", self.service.installed(self.game))

    def test_plugin_only_zip_without_loader_warns(self) -> None:
        archive = _write_zip(self.root / "FlatMod.zip", {
            "FixturePlugin.dll": FIXTURE_DLL,
            "FixturePlugin.pdb": b"symbols",
            "README.txt": b"readme",
        })
        preview = self.service.preview_local_zip(archive, self.game)
        self.assertFalse(preview.bundled_bepinex)
        self.assertIn("bepinex_missing", preview.warnings)
        self.assertEqual(
            [item.target for item in preview.files],
            ["BepInEx/plugins/FixturePlugin.dll", "BepInEx/plugins/FixturePlugin.pdb"],
        )

        result = self.service.import_local_zip(archive, self.game)
        self.assertFalse(result["loader_installed"])
        self.assertTrue((self.game / "BepInEx" / "plugins" / "FixturePlugin.dll").is_file())

    def test_backslash_names_are_normalized(self) -> None:
        archive = self.root / "Backslash.zip"
        with zipfile.ZipFile(archive, "w") as handle:
            handle.writestr("Pkg\\BepInEx\\plugins\\FixturePlugin.dll", FIXTURE_DLL.read_bytes())
        preview = self.service.preview_local_zip(archive, self.game)
        self.assertEqual([item.target for item in preview.files], ["BepInEx/plugins/FixturePlugin.dll"])

    def test_unsafe_archive_path_is_rejected(self) -> None:
        archive = self.root / "Unsafe.zip"
        with zipfile.ZipFile(archive, "w") as handle:
            handle.writestr("../escape.dll", FIXTURE_DLL.read_bytes())
        with self.assertRaises(local_import.InvalidArchiveError):
            self.service.preview_local_zip(archive, self.game)

    def test_archive_without_plugins_is_rejected(self) -> None:
        archive = _write_zip(self.root / "Docs.zip", {"README.md": b"hello", "assets/logo.png": b"png"})
        with self.assertRaises(local_import.NoPluginFilesError):
            self.service.preview_local_zip(archive, self.game)


if __name__ == "__main__":
    unittest.main()
