# Changelog

## [Unreleased]

### Changed
- feat(modapi): split the runtime into the closed-source OWO-GW internal core (`GunwrightModAPI.Core.dll`), the AGPL-3.0-only open interface (`GunwrightModAPI.Contracts.dll`) and the AGPL-3.0-only open external module (`GunwrightModAPI.dll`); other mods integrate through the interface, and all three compiled assemblies ship together
- feat(modhub): implement mod status viewing, external manager launch and the polling watchdog natively inside `GunwrightModHub`, which registers itself as the active API provider
- feat(bundled): bundle the compiled `GunwrightModAPI.Core.dll` + `GunwrightModAPI.Contracts.dll` + `GunwrightModAPI.dll` assemblies alongside the native `GunwrightModHub.dll` implementation and provision them as managed packages; the uninstaller checklist and bundled-resource checks cover all four DLLs

## [1.0.1] - 2027-01-02

### Added
- feat(registry): use the hosted GunwrightRegistry index by default
- feat(game): auto-detect the Gunwright installation from Steam libraries, common user folders and drive roots, including fallback when the saved path is invalid; add an Auto-find button on the settings page
- feat(loaders): read and preview every version number stored by Gunwright (bundle version, package manifest and Unity version)
- feat(loaders): read the game's Public version (`publicVersion` from the Gunwright player log) and show it alongside the other stored versions
- feat(uninstaller): add a standalone `GunwrightModManagerUninstaller.exe` that removes the manager, its user data and optionally the loader/runtime files written into the game directory

### Fixed
- fix(game): resolve the Gunwright directory one level up and two levels down, accepting weak Unity data or package markers when the launcher is renamed
- fix(settings): normalize the saved game path and use the resolved directory for imports and game-directory operations
- fix(ui): offer a settings jump when local ZIP import reports a missing game path
- fix(shell): record the manager entry in the game's `GunwrightModManager/manager-path.txt` and let the in-game Mod Hub launch it without hardcoded user-folder lookup paths
- fix(shell): fall back to environment/recorded manager paths when a configured `ManagerPath` is stale, and cache the launch lookup instead of reading disk every OnGUI frame
- fix(bundled): recover from an unreadable `manager-path.txt` instead of failing bundled-component provisioning
- fix(update): refuse self-updates when no published SHA-256 can be read, and clean up stale platform test triggers
- fix(storage): fall back to defaults or clear errors when `config.json`, state, local registry files or cached diagnosis/providers JSON contain invalid UTF-8
- fix(http): ignore malformed HTTP cache metadata and `Content-Length` headers instead of crashing the fetch
- fix(proxy): route GitHub Release checksum sidecar reads through the GitHub acceleration proxy as well, so self-update and package verification work when the proxy is enabled
- fix(loaders): check and reinstall bundled loaders automatically on every desktop startup, settings save and loader-page refresh, detecting incomplete BepInEx installs
- fix(ui): rename the mod catalog page to Download Mods (下载模组) and state on the About page that this build is based on SprocketModManager 0.2.1
- fix(loaders): make the loader page preview-only; remove manual download/install/update/remove and repository links; still list installed local loaders when the registry has no matching package
- fix(ui): wrap the sidebar version line so the internal and Public versions are both visible instead of being truncated
- fix(ui): hide mod packs and their page entry from the client interface
- fix(loaders): show detailed loader component versions, including the BepInEx product build and commit, Doorstop, .NET and core DLL versions
- feat(about): state that this build is modified from SprocketModManager 0.2.1 and link to the upstream repository
- docs: rewrite README and docs for Windows-only distributions and current 1.0.1 behavior
- fix(uninstaller): replace the yes/no/cancel prompt with a clear checklist of removable components (manager files, user data, game records, Mod Hub plugin, loader runtime)

### Removed
- build(release): keep only Windows build targets and release assets
- chore(ui): remove the manual loader install link from the sidebar and loader action buttons from the loader page

## [1.0.0] - 2027-01-01

### Added
- feat(manager): bundle the Gunwright Mod Hub 0.1.0 plugin and BepInEx 6 runtime in `resources/builtin/` and auto-provision them into the game directory on startup or settings save
- feat(release): unified `release.yml` builds the Windows executable with `.sha256` files and publishes a draft release whose notes come from this changelog
- feat(import): import local mod ZIP archives from the installed page with a preview before install
- feat(ui): add a Gunwright blueprint theme
- feat(game): detect the game directory from env, cwd or frozen exe dir
- feat(game): read the game version from the `demo0.2.9` marker in `GunwrightDemo_Data`
- feat(userdata): resolve `{UserData}` to the LocalLow `Gunwright Beta` directory
- feat(registry): report an unconfigured registry index URL as such
- fix(registry): report an unconfigured index with a coded error, no traceback
- feat(game): add game-path and game-version tests for the new locator

### Changed
- build(ci): consolidate platform builds into `release.yml`; `tests.yml` now checks bundled runtime files and syntax-checks every client UI script
- build: `build_exe.ps1` fails fast when a bundled runtime file is missing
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
