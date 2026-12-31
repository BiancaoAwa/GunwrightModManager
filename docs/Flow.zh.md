# 流程

**中文** | [English](Flow.md)

## 仓库结构

```mermaid
flowchart TB
  subgraph SRC["源文件"]
    entry["modman.py<br/>GUI/CLI 入口、APP_VERSION"]
    req["requirements.txt"]
    readme["README.md / README.zh.md"]
    change["CHANGELOG.md"]
    lic["LICENSE"]
    subgraph PKG["gunwright_mod_manager/"]
      dom["domain/<br/>models、semver、registry、errors"]
      app["application/<br/>service、solver、preparer、adoption、local_mods、local_import、bundled_components、catalog、install_queue"]
      ids["application/identifiers/<br/>bepinex.py、melonloader.py"]
      inf["infrastructure/<br/>game_locator.py、game_version.py、known_folders.py、<br/>config.py、defaults.py、installer.py、registry_source.py、<br/>dll_metadata.py、processes、log_upload.py、self_update.py 等"]
      infra_ps["infrastructure/private_servers/<br/>开发者服务器、信任协商、GitHub 登录"]
      utl["utilities/<br/>checksums、archive_safety、dependencies、urls、package_paths、processes、ui_values"]
      pres["presentation/<br/>web_gui.py、webview_app.py、api_support.py、api_constants.py"]
      ctrl["presentation/controllers/<br/>catalog、installation、settings、diagnosis、developer_server"]
      ui["presentation/client_ui/<br/>index.html、app.css、js/*.js"]
    end
    core["registry_core/<br/>semver、models、registry、compatibility、diagnosis、pack_manifest、package_paths"]
    res["resources/<br/>app-icon.ico、builtin/（GunwrightModHub.dll、BepInExLoader.zip）"]
    tests["tests/<br/>unittest 套件、fixtures/dll_metadata、fixtures/client_ui"]
    tools["tools/<br/>gui_render_check.py、pack_fixture.py、metadata_cache_stats.py"]
    docs["docs/<br/>architecture.*、Flow.*、log-upload-design.*"]
    wf[".github/workflows/<br/>tests.yml、release.yml"]
    build["build_exe.ps1、build_exe.bat、build_linux.sh"]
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
  subgraph ART["构建产物与临时文件（不入库）"]
    exe["dist/GunwrightModManager.exe<br/>PyInstaller 单文件、无控制台窗口"]
    vf["dist/file_version_info.txt<br/>生成的 Windows 版本资源"]
    lin["dist/GunwrightModManager-linux-x64"]
    pyc["__pycache__/、*.pyc"]
    venv[".venv/"]
    spec["*.spec"]
  end
  subgraph TODO["TODO"]
    t1["Registry 索引地址默认为空；<br/>目录页需要用户填写"]
    t2["日志上传地址为空且入口随错误修复页隐藏；<br/>上传仍返回 log_upload_disabled"]
    t3["游戏目录没有 Steam 自动检测；<br/>用 GUNWRIGHT_GAME_PATH 或 --game-path"]
  end
  build --> exe
  build --> vf
  build --> lin
  entry --> pyc
  req --> venv
  entry --> spec
```

上面的节点全部来自仓库里的真实路径，顶层目录已列全；`registry_core/` 由 `gunwright_mod_manager/domain/` 再导出给客户端和 `tests/` 共用。

## 构建产物

| 产物 | 由谁生成 | 是否入库 |
|---|---|---|
| `dist/GunwrightModManager.exe` | `build_exe.ps1`（PyInstaller `--onefile --windowed`，名称 `GunwrightModManager`） | 否（`dist/` 被忽略） |
| `dist/GunwrightModManager.exe.sha256` | `release.yml` | 否 |
| `dist/file_version_info.txt` | `build_exe.ps1`，版本取自 `APP_VERSION` | 否 |
| `dist/GunwrightModManager-linux-x64` | `build_linux.sh` / `release.yml` | 否 |
| `dist/GunwrightModManager-linux-x64.sha256` | `release.yml` | 否 |
| `__pycache__/`、`*.pyc`、`*.spec` | Python 导入与 PyInstaller | 否 |
| `.venv/` | 本地虚拟环境 | 否 |

发行资产由 `release.yml` 在 `v<APP_VERSION>` 标签上挂到同一份草稿 Release：先跑测试与脚本语法检查，再并行构建 Windows 与 Linux 可执行文件并校验 `.sha256`，说明从 `CHANGELOG.md` 对应版本段落生成；`workflow_dispatch` 只构建上传 Actions 产物，不创建 Release。`resources/builtin/` 里的 Gunwright Mod Hub 插件与 BepInEx 6 压缩包会随可执行文件打包。清理临时物：删除 `dist/`、`build/`、`*.spec` 和各 `__pycache__/`；删除 `.venv/` 即移除本地虚拟环境。

## 待完成功能

代码里没有 `TODO` 或 `KNOWN` 标记；下表是本分支已知的缺口。

| 项 | 影响范围 |
|---|---|
| Registry 索引地址默认为空 | 目录、加载器清单与包操作需要先在设置里填写索引地址，或用 `--index` / `--index-dir` 传入。 |
| 日志上传地址为空 | 「上传日志」随错误修复页隐藏，接口固定返回 `log_upload_disabled`，直到把 `web_gui.LOG_UPLOAD_ENDPOINT` 指向自己的 HTTPS 接口。 |
| 游戏目录没有 Steam 库检测 | 游戏目录只能来自 `GUNWRIGHT_GAME_PATH`、当前工作目录、打包 EXE 所在目录或 `--game-path`。 |
