import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from gunwright_mod_manager.infrastructure.config import ConfigStore, effective_game_directory
from gunwright_mod_manager.infrastructure.game_locator import (
    detect_game_path,
    is_game_directory,
    resolve_game_directory,
)
from gunwright_mod_manager.presentation.web_gui import ClientApi


class GameDirectoryResolutionTests(unittest.TestCase):
    def _game(self, root: Path) -> Path:
        game = root / "Gunwright"
        game.mkdir(parents=True)
        (game / "GunwrightDemo.exe").touch()
        return game

    def test_exact_directory_is_kept(self):
        with TemporaryDirectory() as directory:
            game = self._game(Path(directory))
            self.assertEqual(resolve_game_directory(game), str(game.resolve()))
            self.assertTrue(is_game_directory(game))

    def test_selected_executable_maps_to_its_directory(self):
        with TemporaryDirectory() as directory:
            game = self._game(Path(directory))
            self.assertEqual(
                resolve_game_directory(game / "GunwrightDemo.exe"),
                str(game.resolve()),
            )

    def test_searches_one_level_up(self):
        with TemporaryDirectory() as directory:
            game = self._game(Path(directory))
            data_dir = game / "GunwrightDemo_Data"
            data_dir.mkdir()
            self.assertEqual(resolve_game_directory(data_dir), str(game.resolve()))

    def test_searches_one_and_two_levels_down(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            direct = root / "Gunwright"
            direct.mkdir()
            (direct / "GunwrightDemo.exe").touch()
            self.assertEqual(resolve_game_directory(root), str(direct.resolve()))

        with TemporaryDirectory() as directory:
            root = Path(directory)
            nested = root / "Vendor" / "Gunwright"
            nested.mkdir(parents=True)
            (nested / "GunwrightDemo.exe").touch()
            self.assertEqual(resolve_game_directory(root), str(nested.resolve()))

    def test_does_not_search_three_levels_down(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            nested = root / "Vendor" / "Games" / "Gunwright"
            nested.mkdir(parents=True)
            (nested / "GunwrightDemo.exe").touch()
            self.assertFalse(is_game_directory(resolve_game_directory(root)))

    def test_weak_match_accepts_unity_data_directory(self):
        with TemporaryDirectory() as directory:
            game = Path(directory) / "Renamed"
            (game / "GunwrightDemo_Data").mkdir(parents=True)
            self.assertEqual(resolve_game_directory(game), str(game.resolve()))
            self.assertTrue(is_game_directory(game))

    def test_weak_match_accepts_package_marker(self):
        with TemporaryDirectory() as directory:
            game = Path(directory) / "Renamed"
            game.mkdir()
            (game / "Gunwright-package.json").write_text("{}", encoding="utf-8")
            self.assertTrue(is_game_directory(game))

    def test_unrelated_directory_is_not_a_weak_match(self):
        with TemporaryDirectory() as directory:
            other = Path(directory) / "OtherGame"
            other.mkdir()
            (other / "OtherGame.exe").touch()
            self.assertFalse(is_game_directory(other))
            self.assertEqual(resolve_game_directory(other), str(other))

    def test_detect_game_path_searches_from_environment_parent(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            game = self._game(root)
            with (
                patch.dict("os.environ", {"GUNWRIGHT_GAME_PATH": str(root)}),
                patch("gunwright_mod_manager.infrastructure.game_locator.Path.cwd", return_value=root.parent),
            ):
                detected = detect_game_path()
        self.assertEqual(detected, str(game.resolve()))

    def test_detect_game_path_falls_back_to_steam_library(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            common = root / "SteamLibrary" / "steamapps" / "common"
            game = common / "Gunwright"
            game.mkdir(parents=True)
            (game / "GunwrightDemo.exe").touch()
            with (
                patch.dict("os.environ", {}, clear=False),
                patch("gunwright_mod_manager.infrastructure.game_locator.Path.cwd", return_value=root),
                patch("gunwright_mod_manager.infrastructure.game_locator._steam_library_roots", return_value=[common]),
                patch("gunwright_mod_manager.infrastructure.game_locator._user_search_roots", return_value=[]),
                patch("gunwright_mod_manager.infrastructure.game_locator._drive_search_roots", return_value=[]),
            ):
                detected = detect_game_path()
        self.assertEqual(detected, str(game.resolve()))

    def test_detect_game_path_falls_back_to_user_desktop(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            desktop = root / "Desktop"
            game = desktop / "Gunwright Beta"
            game.mkdir(parents=True)
            (game / "GunwrightDemo_Data").mkdir()
            with (
                patch.dict("os.environ", {}, clear=False),
                patch("gunwright_mod_manager.infrastructure.game_locator.Path.cwd", return_value=root),
                patch("gunwright_mod_manager.infrastructure.game_locator._steam_library_roots", return_value=[]),
                patch("gunwright_mod_manager.infrastructure.game_locator._user_search_roots", return_value=[desktop]),
                patch("gunwright_mod_manager.infrastructure.game_locator._drive_search_roots", return_value=[]),
            ):
                detected = detect_game_path()
        self.assertEqual(detected, str(game.resolve()))

    def test_effective_game_directory_auto_detects_when_configured_path_is_invalid(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            game = self._game(root)
            with (
                patch("gunwright_mod_manager.infrastructure.game_locator.Path.cwd", return_value=root),
                patch("gunwright_mod_manager.infrastructure.game_locator._steam_library_roots", return_value=[]),
                patch("gunwright_mod_manager.infrastructure.game_locator._user_search_roots", return_value=[]),
                patch("gunwright_mod_manager.infrastructure.game_locator._drive_search_roots", return_value=[]),
                patch.dict("os.environ", {}, clear=False),
            ):
                resolved = effective_game_directory({"game_path": str(root / "Nowhere")})
        self.assertEqual(resolved, game.resolve())

    def test_effective_game_directory_resolves_configured_parent(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            game = self._game(root)
            self.assertEqual(
                effective_game_directory({"game_path": str(root)}),
                game.resolve(),
            )

    def test_saving_settings_normalizes_a_parent_directory(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            game = self._game(root)
            app_dir = root / "app"
            api = ClientApi("1.0.1", app_dir=app_dir)
            try:
                saved = api.save_settings({
                    "language": "en",
                    "game_path": str(root),
                    "index_url": "",
                })
                persisted = ConfigStore(app_dir).load()["game_path"]
            finally:
                api.install_queue.close()
        self.assertTrue(saved["ok"], saved)
        self.assertEqual(saved["settings"]["game_path"], str(game.resolve()))
        self.assertEqual(persisted, str(game.resolve()))


if __name__ == "__main__":
    unittest.main()
