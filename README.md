# GunwrightModManager

[中文](README.zh.md) | **English**

Desktop mod manager for Gunwright: a Windows WebView2 client (with a Qt WebView build for Linux) plus a CLI. It is a modified fork of [furryaxw/SprocketModManager](https://github.com/furryaxw/SprocketModManager) adapted to Gunwright (Unity 6000.5.9f1 / IL2CPP / BepInEx 6). The original code is licensed under AGPL-3.0 and copyright stays with its author.

The manager reads a registry (three JSON documents: `packages.json`, `environment.json`, `diagnosis.json`), resolves dependencies, verifies publisher SHA-256 checksums, classifies DLLs from install rules and PE metadata, and transactionally installs files into loader-owned directories (`{Gunwright}/Mods`, `{Gunwright}/BepInEx/plugins`, `{Gunwright}/BepInEx/patchers`, and save locations under `{UserData}`).

## Gunwright specifics

| Item | Location |
|---|---|
| Game executable | `GunwrightDemo.exe` |
| Game directory | `GUNWRIGHT_GAME_PATH` env var, else the current working directory, else the directory of the frozen executable |
| Game version | a `demo0.2.9`-style string inside `GunwrightDemo_Data/`, normalised to `0.2.9` |
| User data root `{UserData}` | `LocalLow\DefaultCompany\Gunwright Beta` next to `%LOCALAPPDATA%` (blueprints live under `Warbox\PlayerSaves`) |
| Manager data directory | Windows: `%LOCALAPPDATA%\GunwrightModManager`; Linux: `~/.gunwright-mod-manager` |
| Install records, DLL metadata cache, overwritten-file backups | `<game directory>\GunwrightModManager` |

Both BepInEx (`winhttp.dll` or `doorstop_config.ini` plus `BepInEx/core/BepInEx*.dll`; BepInEx 6's `dotnet/` runtime directory is tracked with it) and MelonLoader identifiers are supported. Directories and capabilities come from the installed loaders' `supply` table.

## Running

```powershell
.\.venv\Scripts\python.exe modman.py
```

Set the registry index URL in Settings (an HTTPS base URL or a local directory). It is empty by default; until it is filled the catalog page asks for it. The CLI also takes an index directly:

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

- Navigation keeps Installed, Catalog, Packs, Loaders, Downloads, Settings, and About; Translations, Diagnosis, and the developer-server section in Settings are hidden (the pages remain in the DOM but are not reachable from the sidebar).
- The UI uses a Gunwright blueprint theme: deep navy drafting paper, fine cyan grid, double-line frame, and monospaced labels.

## Tests and build

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
node --check gunwright_mod_manager/presentation/client_ui/js/main.js   # and the other scripts
.\build_exe.ps1
```

- Tests live in `tests\`; UI render tests need `node` on `PATH`.
- `build_exe.ps1` produces `dist\GunwrightModManager.exe` (`--onefile --windowed`); `sh build_linux.sh` produces `dist/GunwrightModManager-linux-x64`. The version comes from `APP_VERSION` in `modman.py`; release tags must be `v<version>`.
- CI: `.github/workflows/tests.yml` runs the suite; `build-windows.yml` and `build-linux.yml` build and upload assets on `v*` tags.

## Uninstalling

Remove mods and loaders from the Installed page. The program writes no registry keys and creates no shortcuts; delete the executable to remove it. The manager data directory and `<game directory>\GunwrightModManager` can be deleted by hand if wanted.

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

## Upstream manager repositories

This manager comes from the Sprocket Mod Manager family:

| Repository | Notes |
|---|---|
| [furryaxw/SprocketModManager](https://github.com/furryaxw/SprocketModManager) | Upstream main repository (public, AGPL-3.0) |
| [furryaxw/sprocket-mods](https://github.com/furryaxw/sprocket-mods) | Archived compatibility mirror under the old name (read-only) |
| [madisavage/SprocketModManager](https://github.com/madisavage/SprocketModManager) | Community fork of upstream |
| [RoanWassink/SprocketModManager](https://github.com/RoanWassink/SprocketModManager) | Community fork of upstream |
| [BiancaoAwa/GunwrightModManager](https://github.com/BiancaoAwa/GunwrightModManager) | This project (Gunwright adaptation, private) |

## License

GNU Affero General Public License v3.0 (AGPL-3.0), see [LICENSE](LICENSE). This repository is a modified derivative of [furryaxw/SprocketModManager](https://github.com/furryaxw/SprocketModManager), adapted to Gunwright.
