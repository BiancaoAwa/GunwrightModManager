import unittest
from pathlib import Path

from gunwright_mod_manager.infrastructure.self_update import CHECKSUM_SUFFIX, MANAGER_ASSET_NAMES


ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"


class ReleaseWorkflowTests(unittest.TestCase):
    def _read(self, relative: str) -> str:
        return (ROOT / relative).read_text(encoding="utf-8")

    def test_single_release_workflow_replaces_split_builds(self):
        self.assertFalse((WORKFLOWS / "build-windows.yml").exists())
        self.assertFalse((WORKFLOWS / "build-linux.yml").exists())
        self.assertFalse((ROOT / "build_linux.sh").exists())

        workflow = (WORKFLOWS / "release.yml").read_text(encoding="utf-8")
        self.assertIn('tags:\n      - "v*"', workflow)
        self.assertIn("workflow_dispatch:", workflow)
        self.assertIn("windows-latest", workflow)
        self.assertIn("build_exe.ps1 -SkipInstall", workflow)
        self.assertNotIn("build_linux.sh", workflow)
        self.assertNotIn("linux-x64", workflow)
        self.assertNotIn("ubuntu-latest\n            platform", workflow)
        self.assertNotIn("shell: ${{", workflow)
        self.assertNotIn("from modman import APP_VERSION", workflow)
        self.assertIn("assert not missing", workflow)
        self.assertIn("actions/upload-artifact@v7", workflow)
        self.assertIn("actions/download-artifact@v8", workflow)
        self.assertIn("github.ref_type == 'tag'", workflow)
        self.assertIn("target_commitish", workflow)
        self.assertIn("-F draft=true", workflow)
        self.assertIn("-F body=@release-notes.md", workflow)
        self.assertIn("releases?per_page=100", workflow)
        self.assertIn("--paginate", workflow)
        self.assertIn("--data-binary", workflow)
        self.assertNotIn("gh release upload", workflow)
        self.assertNotIn("gh release create", workflow)

    def test_release_assets_match_self_update_contract(self):
        workflow = (WORKFLOWS / "release.yml").read_text(encoding="utf-8")
        template = (ROOT / ".github" / "RELEASE_NOTES_TEMPLATE.md").read_text(encoding="utf-8")
        asset = MANAGER_ASSET_NAMES["win32"]
        self.assertIn(asset, workflow)
        self.assertIn(asset + CHECKSUM_SUFFIX, workflow)
        self.assertIn(asset, template)
        self.assertNotIn("linux-x64", workflow)
        self.assertNotIn("linux-x64", template)
        self.assertNotIn("Linux", workflow)
        self.assertNotIn("Linux", template)

    def test_workflows_and_scripts_check_bundled_runtime(self):
        for relative in (
            ".github/workflows/release.yml",
            ".github/workflows/tests.yml",
            "build_exe.ps1",
        ):
            with self.subTest(file=relative):
                text = self._read(relative)
                self.assertIn("GunwrightModAPI.dll", text)
                self.assertIn("GunwrightModAPI.Core.dll", text)
                self.assertIn("GunwrightModAPI.Contracts.dll", text)
                self.assertIn("GunwrightModHub.dll", text)
                self.assertIn("BepInExLoader.zip", text)

        self.assertIn("resources/builtin", self._read("build_exe.ps1").replace("\\", "/"))

    def test_changelog_contains_current_release_notes(self):
        from modman import APP_VERSION

        changelog = self._read("CHANGELOG.md")
        self.assertIn(f"## [{APP_VERSION}]", changelog)
        self.assertIn("Gunwright Mod Hub", changelog)
        self.assertIn("release.yml", changelog)


if __name__ == "__main__":
    unittest.main()
