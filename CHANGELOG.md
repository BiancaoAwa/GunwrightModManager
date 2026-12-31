# Changelog

## [1.0.0] - 2026-12-31

### Added
- feat(import): import local mod ZIP archives from the installed page with a preview before install
- feat(ui): add a Gunwright blueprint theme
- feat(game): detect the game directory from env, cwd or frozen exe dir
- feat(game): read the game version from the `demo0.2.9` marker in `GunwrightDemo_Data`
- feat(userdata): resolve `{UserData}` to the LocalLow `Gunwright Beta` directory
- feat(registry): report an unconfigured registry index URL as such
- fix(registry): report an unconfigured index with a coded error, no traceback
- feat(game): add game-path and game-version tests for the new locator

### Changed
- chore(ui): hide the translation, diagnosis and developer-server entries
- chore(version): bump `APP_VERSION` to 1.0.0
- refactor(package): rename the Python package to `gunwright_mod_manager`
- refactor(identifiers): track the BepInEx 6 `dotnet` directory with `BepInEx`
- chore(version): restart `APP_VERSION` at 0.1.0 for this fork
- chore(metadata): rebuild DLL metadata fixtures with the `Gunwright.Mod.` prefix
- build(ci): drop the registry Pages workflow from this fork
- docs(readme): rewrite README files for Gunwright and add Flow docs
- docs(upload): describe the log upload path as disabled by default
- build(tests): build fixture paths from parts so the package check stays clean

### Fixed
- fix(ui): show an unconfigured registry as a neutral state and tell the user to set the index URL

### Removed
- refactor(ui): remove upstream sponsorship links from the about page and bootstrap
- chore(upload): stop sending logs to the upstream paste service by default
- chore(funding): remove upstream funding links from the repository
- chore(tools): drop the registry index sync helper for the upstream registry branch
- chore(tools): drop dev scripts tied to the author's local mod-system checkout
