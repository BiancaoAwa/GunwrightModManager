# Flow

[中文](Flow.zh.md) | **English**

## Repository structure

```mermaid
flowchart TB
  subgraph SRC["Source files"]
    entry["modman.py<br/>GUI/CLI entry, APP_VERSION"]
    req["requirements.txt"]
    readme["README.md / README.zh.md"]
    change["CHANGELOG.md"]
    lic["LICENSE"]
    subgraph PKG["gunwright_mod_manager/"]
      dom["domain/<br/>models, semver, registry, errors"]
      app["application/<br/>service, solver, preparer, adoption, local_mods, local_import, bundled_components, catalog, install_queue"]
      ids["application/identifiers/<br/>bepinex.py, melonloader.py"]
      inf["infrastructure/<br/>game_locator.py, game_version.py, known_folders.py,<br/>config.py, defaults.py, installer.py, registry_source.py,<br/>dll_metadata.py, processes, log_upload.py, self_update.py, ..."]
      infra_ps["infrastructure/private_servers/<br/>developer servers, trust, GitHub login"]
      utl["utilities/<br/>checksums, archive_safety, dependencies, urls, package_paths, processes, ui_values"]
      pres["presentation/<br/>web_gui.py, webview_app.py, api_support.py, api_constants.py"]
      ctrl["presentation/controllers/<br/>catalog, installation, settings, diagnosis, developer_server"]
      ui["presentation/client_ui/<br/>index.html, app.css, js/*.js"]
    end
    core["registry_core/<br/>semver, models, registry, compatibility, diagnosis, pack_manifest, package_paths"]
    res["resources/<br/>app-icon.ico, builtin/ (GunwrightModHub.dll, BepInExLoader.zip)"]
    tests["tests/<br/>unittest suite, fixtures/dll_metadata, fixtures/client_ui"]
    tools["tools/<br/>gui_render_check.py, pack_fixture.py, metadata_cache_stats.py"]
    docs["docs/<br/>architecture.*, Flow.*, log-upload-design.*"]
    wf[".github/workflows/<br/>tests.yml, release.yml"]
    build["build_exe.ps1, build_exe.bat, build_linux.sh"]
    entry --> pres
    pres --> ctrl
    pres --> ui
    ctrl --> app
    app --> dom
    app --> inf
    app --> ids
    dom --> core
    utl --> core
    inf --> utl
    build --> entry
    tests --> PKG
    tests --> core
  end
  subgraph ART["Build artifacts and temporary files (not committed)"]
    exe["dist/GunwrightModManager.exe<br/>PyInstaller one-file, windowed"]
    vf["dist/file_version_info.txt<br/>generated Windows version resource"]
    lin["dist/GunwrightModManager-linux-x64"]
    pyc["__pycache__/, *.pyc"]
    venv[".venv/"]
    spec["*.spec"]
  end
  subgraph TODO["TODO"]
    t1["Registry index URL is empty by default;<br/>catalog needs a user-supplied URL"]
    t2["Log upload endpoint is empty and its entry is hidden with Diagnosis;<br/>upload still returns log_upload_disabled"]
    t3["Game directory has no Steam auto-detection;<br/>set GUNWRIGHT_GAME_PATH or --game-path"]
  end
  build --> exe
  build --> vf
  build --> lin
  entry --> pyc
  req --> venv
  entry --> spec
```

The source tree above is the complete top level; every node was taken from the repository. `registry_core/` is shared by `tests/` and the client through `gunwright_mod_manager/domain/` re-exports.

## Build outputs

| Output | Produced by | Committed |
|---|---|---|
| `dist/GunwrightModManager.exe` | `build_exe.ps1` (PyInstaller `--onefile --windowed`, name `GunwrightModManager`) | no (`dist/` is ignored) |
| `dist/GunwrightModManager.exe.sha256` | `release.yml` | no |
| `dist/file_version_info.txt` | `build_exe.ps1`, generated from `APP_VERSION` | no |
| `dist/GunwrightModManager-linux-x64` | `build_linux.sh` / `release.yml` | no |
| `dist/GunwrightModManager-linux-x64.sha256` | `release.yml` | no |
| `__pycache__/`, `*.pyc`, `*.spec` | Python imports and PyInstaller | no |
| `.venv/` | local virtual environment | no |

Release assets are attached to `v<APP_VERSION>` tags by `release.yml`: it runs tests and script syntax checks first, builds Windows and Linux executables in parallel, verifies the `.sha256` files, and uploads them to one draft GitHub Release whose notes are seeded from the matching `CHANGELOG.md` section. `workflow_dispatch` builds artifacts only and does not create a release. The Gunwright Mod Hub plugin and BepInEx 6 archive in `resources/builtin/` are packaged into the executables. Clean temporary output by deleting `dist/`, `build/`, `*.spec`, and `__pycache__/` directories; delete `.venv/` to drop the local environment.

## Open work

The code contains no `TODO` or `KNOWN` markers; the gaps below are the known gaps of this fork.

| Item | Impact |
|---|---|
| Registry index URL defaults to empty | The catalog, loader list and package operations need a registry URL entered in Settings or passed with `--index` / `--index-dir`. |
| Log upload endpoint is empty | "Upload log" is hidden with the Diagnosis page and the API always returns `log_upload_disabled` until `web_gui.LOG_UPLOAD_ENDPOINT` is pointed at a user-owned HTTPS endpoint. |
| No Steam library detection for the game path | The game directory must come from `GUNWRIGHT_GAME_PATH`, the working directory, the executable's directory, or `--game-path`. |
