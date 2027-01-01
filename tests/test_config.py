import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import patch

from gunwright_mod_manager.infrastructure.config import (
    ConfigStore,
    DEFAULT_GITHUB_PROXY_URL,
    DEFAULT_PROXY_URL,
    detect_game_path,
    effective_game_path,
    effective_github_proxy_url,
    effective_index_url,
    effective_proxy_url,
    language_from_locale_name,
)
from gunwright_mod_manager.infrastructure.defaults import DEFAULT_INDEX_URL, HOSTED_REGISTRY_URL
from gunwright_mod_manager.utilities.ui_values import normalize_text_scale
from gunwright_mod_manager.utilities.urls import normalize_github_proxy_url, normalize_proxy_url


class ConfigTests(unittest.TestCase):
    def test_config_save_recursively_removes_credentials_and_download_urls(self):
        with TemporaryDirectory() as temporary:
            store = ConfigStore(Path(temporary))
            store.save({
                "language": "en",
                "access_token": "gho-secret",
                "developer_servers": [{
                    "server_id": "test-server",
                    "url": "https://mods.example",
                    "session_token": "server-secret",
                    "activation_key": "key-secret",
                    "nested": {"download_url": "https://secret.example/download?id=1"},
                }],
            })
            persisted = store.path.read_text(encoding="utf-8")

        self.assertNotIn("gho-secret", persisted)
        self.assertNotIn("server-secret", persisted)
        self.assertNotIn("key-secret", persisted)
        self.assertNotIn("secret.example", persisted)
        self.assertIn("test-server", persisted)

    def test_default_index_points_at_the_hosted_registry(self):
        self.assertEqual(DEFAULT_INDEX_URL, HOSTED_REGISTRY_URL)

    def test_language_name_handles_windows_chinese_locale(self):
        self.assertEqual(language_from_locale_name("Chinese (Simplified)_China"), "zh")
        self.assertEqual(language_from_locale_name("zh-CN"), "zh")
        self.assertEqual(language_from_locale_name("English_United States"), "en")

    def test_invalid_utf8_config_falls_back_to_defaults(self):
        with TemporaryDirectory() as temporary:
            store = ConfigStore(Path(temporary))
            store.path.write_bytes(b"\xff\xfe")

            with self.assertLogs("gunwright_mod_manager.infrastructure.config", level="WARNING"):
                config = store.load()

        self.assertEqual(config["language"], "auto")
        self.assertEqual(config["game_path"], "")

    def test_new_config_uses_automatic_language_mode(self):
        with TemporaryDirectory() as temporary:
            with patch("gunwright_mod_manager.infrastructure.config.detect_game_path", return_value=""):
                config = ConfigStore(Path(temporary)).load()
        self.assertEqual(config["language"], "auto")
        self.assertFalse(config["debug"])

    def test_text_scale_defaults_and_clamps_to_accessible_range(self):
        with TemporaryDirectory() as temporary:
            store = ConfigStore(Path(temporary))
            self.assertEqual(store.load()["text_scale"], 100)

            store.save({"text_scale": 500})
            self.assertEqual(store.load()["text_scale"], 160)

            store.save({"text_scale": "invalid"})
            self.assertEqual(store.load()["text_scale"], 100)

        self.assertEqual(normalize_text_scale(130), 130)
        self.assertEqual(normalize_text_scale(80), 100)

    def test_new_config_keeps_automatic_sources_empty(self):
        with TemporaryDirectory() as temporary:
            config = ConfigStore(Path(temporary)).load()
        self.assertEqual(config["game_path"], "")
        self.assertEqual(config["index_url"], "")
        self.assertEqual(effective_index_url(config), DEFAULT_INDEX_URL)
        self.assertFalse(config["proxy_enabled"])
        self.assertEqual(config["proxy_url"], "")
        self.assertFalse(config["github_proxy_enabled"])
        self.assertEqual(config["github_proxy_url"], "")
        self.assertEqual(config["github_user_id"], "")

    def test_network_urls_are_normalized_and_validated(self):
        self.assertEqual(normalize_proxy_url(" http://127.0.0.1:7890/ "), "http://127.0.0.1:7890")
        self.assertEqual(
            normalize_github_proxy_url("https://mirror.example.com/github"),
            "https://mirror.example.com/github/",
        )
        with self.assertRaises(ValueError):
            normalize_proxy_url("socks5://127.0.0.1:1080")
        with self.assertRaises(ValueError):
            normalize_github_proxy_url("http://mirror.example.com/")

    def test_enabled_network_settings_use_defaults_for_empty_addresses(self):
        self.assertEqual(effective_proxy_url({"proxy_enabled": True}), DEFAULT_PROXY_URL)
        self.assertEqual(
            effective_github_proxy_url({"github_proxy_enabled": True}),
            DEFAULT_GITHUB_PROXY_URL,
        )
        self.assertEqual(effective_proxy_url({"proxy_url": DEFAULT_PROXY_URL}), "")
        self.assertEqual(
            effective_github_proxy_url({"github_proxy_url": DEFAULT_GITHUB_PROXY_URL}),
            "",
        )

    def test_empty_sources_resolve_to_automatic_defaults(self):
        with patch("gunwright_mod_manager.infrastructure.config.detect_game_path", return_value="G:/Steam/Gunwright"):
            self.assertEqual(effective_game_path({"game_path": "  "}), "G:/Steam/Gunwright")
        self.assertEqual(effective_index_url({"index_url": "  "}), DEFAULT_INDEX_URL)

    def test_explicit_sources_override_automatic_defaults(self):
        with patch("gunwright_mod_manager.infrastructure.config.detect_game_path") as detect:
            self.assertEqual(
                effective_game_path({"game_path": " D:/Games/Gunwright "}),
                "D:/Games/Gunwright",
            )
        detect.assert_not_called()
        self.assertEqual(
            effective_index_url({"index_url": " index.json "}),
            "index.json",
        )

    def test_detect_game_path_reads_environment_variable(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            game_path = root / "GunwrightBeta"
            game_path.mkdir()
            (game_path / "GunwrightDemo.exe").touch()

            with (
                patch.dict("os.environ", {"GUNWRIGHT_GAME_PATH": str(game_path)}),
                patch("gunwright_mod_manager.infrastructure.game_locator.Path.cwd", return_value=root / "not-the-game"),
            ):
                detected = detect_game_path()

        self.assertEqual(detected, str(game_path.resolve()))

    def test_detect_game_path_falls_back_to_working_directory(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "GunwrightDemo.exe").touch()

            with (
                patch.dict("os.environ", {"GUNWRIGHT_GAME_PATH": ""}),
                patch("gunwright_mod_manager.infrastructure.game_locator.Path.cwd", return_value=root),
            ):
                detected = detect_game_path()

        self.assertEqual(detected, str(root.resolve()))

    def test_detect_game_path_rejects_directory_without_launcher(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            with (
                patch.dict("os.environ", {"GUNWRIGHT_GAME_PATH": str(root)}),
                patch("gunwright_mod_manager.infrastructure.game_locator.Path.cwd", return_value=root),
            ):
                detected = detect_game_path()

        self.assertEqual(detected, "")
