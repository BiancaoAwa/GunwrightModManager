# Changelog

## [Unreleased]

### Added
- feat(registry): use the hosted GunwrightRegistry index by default

### Fixed
- fix(shell): record the manager entry in the game's `GunwrightModManager/manager-path.txt` and let the in-game Mod Hub launch it without hardcoded user-folder lookup paths
- fix(shell): fall back to environment/recorded manager paths when a configured `ManagerPath` is stale, and cache the launch lookup instead of reading disk every OnGUI frame
- fix(bundled): recover from an unreadable `manager-path.txt` instead of failing bundled-component provisioning
- fix(update): refuse self-updates when no published SHA-256 can be read, and clean up stale `build_linux.sh` test triggers
- fix(storage): fall back to defaults or clear errors when `config.json`, state, local registry files or cached diagnosis/providers JSON contain invalid UTF-8
- fix(http): ignore malformed HTTP cache metadata and `Content-Length` headers instead of crashing the fetch
- fix(proxy): route GitHub Release checksum sidecar reads through the GitHub acceleration proxy as well, so self-update and package verification work when the proxy is enabled

### Removed
- build(release): drop the Linux build script, CI build matrix entry and release assets; releases are Windows-only

## [1.0.0] - 2027-01-01

### Added
- feat(manager): bundle the Gunwright Mod Hub 0.1.0 plugin and BepInEx 6 runtime in `resources/builtin/` and auto-provision them into the game directory on startup or settings save
- feat(release): unified `release.yml` builds Windows and Linux executables with `.sha256` files and publishes a draft release whose notes come from this changelog
- feat(import): import local mod ZIP archives from the installed page with a preview before install
- feat(ui): add a Gunwright blueprint theme
- feat(game): detect the game directory from env, cwd or frozen exe dir
- feat(game): read the game version from the `demo0.2.9` marker in `GunwrightDemo_Data`
- feat(userdata): resolve `{UserData}` to the LocalLow `Gunwright Beta` directory
- feat(registry): report an unconfigured registry index URL as such
- fix(registry): report an unconfigured index with a coded error, no traceback
- feat(game): add game-path and game-version tests for the new locator

### Changed
- build(ci): merge Windows and Linux build workflows into `release.yml`; `tests.yml` now checks bundled runtime files and syntax-checks every client UI script
- build: `build_exe.ps1` and `build_linux.sh` fail fast when a bundled runtime file is missing
- docs(readme): document bundled components and the release workflow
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
- chore(assets): use the GitHub account avatar as the app icon
- chore(auth): use the Gunwright Mod Manager GitHub OAuth app for device login
- fix(ci): bind release assets to the annotated tag via the REST API
- fix(ci): locate existing draft releases by listing releases and replace their assets through the REST API

### Fixed
- fix(ui): show an unconfigured registry as a neutral state and tell the user to set the index URL
- fix(ui): restore the developer-server authentication section in settings

### Removed
- refactor(ui): remove upstream sponsorship links from the about page and bootstrap
- chore(upload): stop sending logs to the upstream paste service by default
- chore(funding): remove upstream funding links from the repository
- chore(tools): drop the registry index sync helper for the upstream registry branch
- chore(tools): drop dev scripts tied to the author's local mod-system checkout
