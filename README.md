# GunwrightModManager

[中文](README.zh.md) | **English**

Desktop mod manager for Gunwright: a Windows WebView2 client plus a CLI. Modified from [SprocketModManager 0.2.1](https://github.com/furryaxw/SprocketModManager) for Gunwright (Unity 6000.5.9f1 / IL2CPP / BepInEx 6). The modified code is licensed under AGPL-3.0; copyright for the original project stays with its authors.

The manager reads a registry (three JSON documents: `packages.json`, `environment.json`, `diagnosis.json`), resolves dependencies, verifies publisher SHA-256 checksums, classifies DLLs from install rules and PE metadata, and transactionally installs files into loader-owned directories (`{Gunwright}/Mods`, `{Gunwright}/BepInEx/plugins`, `{Gunwright}/BepInEx/patchers`, and save locations under `{UserData}`).

## Gunwright specifics

| Item | Location |
|---|---|
| Game executable | `GunwrightDemo.exe` |
| Game directory | Directory saved in Settings (accepts an EXE or folder and normalises it); can also be set with `GUNWRIGHT_GAME_PATH` or `--game-path`; Settings includes an Auto-find button |
| Game version | the `demo0.2.9` marker in `GunwrightDemo_Data/`, plus `publicVersion` from `Player.log` (for example `0.2.1`) |
| User data root `{UserData}` | `LocalLow\DefaultCompany\Gunwright Beta` next to `%LOCALAPPDATA%` (blueprints live under `Warbox\PlayerSaves`) |
| Manager data directory | `%LOCALAPPDATA%\GunwrightModManager` |
| Install records, DLL metadata cache, overwritten-file backups | `<game directory>\GunwrightModManager` |

Both BepInEx (`winhttp.dll` or `doorstop_config.ini` plus `BepInEx/core/BepInEx*.dll`; BepInEx 6's `dotnet/` runtime directory is tracked with it) and MelonLoader identifiers are supported. Directories and capabilities come from the installed loaders' `supply` table.

The manager bundles the Gunwright Mod API assemblies (closed-source OWO-GW internal core `GunwrightModAPI.Core.dll`, AGPL-3.0-only open interface `GunwrightModAPI.Contracts.dll` and AGPL-3.0-only open external module `GunwrightModAPI.dll`), the native Gunwright Mod Hub plugin and the BepInEx 6 runtime under `resources/builtin/`. The Mod API is maintained in its own repository with normalized interfaces and a provider registry; its core loads the external module at startup, other mods integrate through the interface assembly, and all three are shipped here as one compiled package. The Mod Hub implements mod-status reading, manager launching and the polling watchdog natively in-game and registers itself as the API provider. On every startup, settings save and loader-page refresh the manager checks for missing or incomplete components and reinstalls them through the normal installer, recording them in `installed.json`; it skips while the game is running or another loader is already managed. The loader page is preview-only and shows detailed component versions instead of offering manual download, install or removal controls.

The About page states that this build is modified from SprocketModManager 0.2.1 and links to both this repository and the upstream repository.

## Running

```powershell
.\.venv\Scripts\python.exe modman.py
```

The default registry index is `https://biancaoawa.github.io/GunwrightRegistry`. Set another HTTPS base URL or a local directory in Settings to override it. The CLI also takes an index directly:

```powershell
.\.venv\Scripts\python.exe modman.py --index https://example.com/registry packages
.\.venv\Scripts\python.exe modman.py --index-dir <registry-dir> plan <package-id>
.\.venv\Scripts\python.exe modman.py --game-path <game-dir> --index-dir <registry-dir> install <package-id>
```

Global CLI flags go before the subcommand: `--index`, `--index-dir`, `--game-path`, `--refresh`, `--json`, `--debug`, `--app-dir`. Subcommands: `packages`, `plan`, `install`, `installed`, `verify`, `local-mods`, `disable`, `enable`, `remove`, `update`. `--debug` turns on `DEBUG` logging and WebView debugging.

The manager log is `<manager data directory>\Latest.log`. Every start rotates the previous log into a timestamped file and keeps the newest five.

## Mod detection and installation

- Installed DLLs are read statically for `MelonInfo` and `Gunwright.Mod.*` assembly metadata and matched against registry entries and install records.
- Scanning the installed page finds unmanaged DLLs. A file is adopted only when its name, install target, and SHA-256 from a GitHub Release match uniquely; everything else is listed as local-only.
- Packs are `kind: "pack"` entries. Members are install dependencies of the pack and are removed with it unless the user installed them directly or another pack needs them. Packages with `install.mode: "patch"` archive overwritten files first and restore them on removal.
- Loaders are `kind: "modloader"` entries. Install, update, and removal use the same pipeline as mods; removal gives back the top-level directories and proxy files recorded at install time.
- "Import ZIP" on the Installed page imports a local mod archive: it previews the detected plugin DLLs, version, and files to install, then runs the same install pipeline after confirmation. Non-plugin runtime files are skipped; if the game has no BepInEx and the archive bundles a full runtime, the loader is installed along with the plugin.

## Interface

- Navigation keeps Installed, Download Mods, Loaders, Settings, and About; Packs, Translations and Diagnosis are hidden (the pages remain in the DOM but are not reachable from the sidebar).
- The loader page is preview-only and lists detailed versions for each installed loader (including the BepInEx build and commit, Doorstop, .NET, and core DLL versions).
- Settings includes the developer-server section with GitHub Device Flow login, activation-key redemption, and server status/removal controls.
- The UI uses a Gunwright blueprint theme: deep navy drafting paper, fine cyan grid, double-line frame, and monospaced labels.

## Tests and build

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
node --check gunwright_mod_manager/presentation/client_ui/js/main.js   # and the other scripts
.\build_exe.ps1
```

- Tests live in `tests\`; UI render tests need `node` on `PATH`.
- `build_exe.ps1` produces `dist\GunwrightModManager.exe` and `dist\GunwrightModManagerUninstaller.exe` (`--onefile --windowed`). It requires the bundled files in `resources\builtin\` and packages them into the executable. The version comes from `APP_VERSION` in `modman.py`; release tags must be `v<version>`.
- CI: `.github/workflows/tests.yml` runs the test suite and syntax-checks the client scripts. `.github/workflows/release.yml` runs on `v*` tags (or manually with `workflow_dispatch` for non-release builds), builds the Windows artifact, verifies its checksum, and uploads it to a draft GitHub Release with notes seeded from `CHANGELOG.md`.

## Uninstalling

Uninstall mods from the Installed page. The manager writes no registry keys and creates no shortcuts; run `GunwrightModManagerUninstaller.exe` in the same folder to pick which manager files, user data, game records, Mod API / Mod Hub plugins or loader runtime to remove from a checklist. You can also delete the executable and manually remove the manager data directory and `<game directory>\GunwrightModManager`.

## Privacy and boundaries

- No telemetry or usage statistics.
- The log upload entry is hidden together with the Diagnosis page, and this fork configures no upload endpoint: even if called it returns `log_upload_disabled` and sends nothing. To enable it, point `web_gui.LOG_UPLOAD_ENDPOINT` at an HTTPS endpoint you control (see [log upload](docs/log-upload-design.en.md)).
- All other network access is read-only: registry index and mod release metadata, mod READMEs, and the manager's own update check against GitHub Releases of `BiancaoAwa/GunwrightModManager`.
- Only HTTPS registry and release URLs are accepted; external assets require a host allow-list declared by a `modloader` package; ZIP extraction limits entry count, size, and compression ratio and rejects absolute paths and `..`.
- Files may only land under roots declared by install rules (`{Gunwright}`, `{UserData}`); files modified by the user are kept on removal.
- READMEs are fetched only from the mod's registered GitHub repository and sanitised before display (scripts, forms, embeds, and non-GitHub images are stripped).

## Docs

- [docs/architecture.en.md](docs/architecture.en.md) ([中文](docs/architecture.zh.md)): module layout
- [docs/Flow.md](docs/Flow.md) ([中文](docs/Flow.zh.md)): repository structure, build outputs, open work
- [docs/log-upload-design.en.md](docs/log-upload-design.en.md)

## License

GNU Affero General Public License v3.0 (AGPL-3.0), see [LICENSE](LICENSE). Original copyright notices remain with the authors of SprocketModManager.
