# GunwrightModManager

**中文** | [English](README.md)

Gunwright 的模组管理器桌面客户端（Windows WebView2，Linux Qt WebView），同时提供 CLI。按 Gunwright（Unity 6000.5.9f1 / IL2CPP / BepInEx 6）定制，原始代码以 AGPL-3.0 授权，版权归原作者。

管理器读取一份 Registry（三份 JSON：`packages.json`、`environment.json`、`diagnosis.json`），求解依赖、校验发布者 SHA-256、按安装规则与 PE 元数据判断 DLL 类型，再事务式装到加载器的目录（`{Gunwright}/Mods`、`{Gunwright}/BepInEx/plugins`、`{Gunwright}/BepInEx/patchers`、`{UserData}` 下的存档目录）。

## 与 Gunwright 的对应

| 项 | 位置 |
|---|---|
| 游戏可执行文件 | `GunwrightDemo.exe` |
| 游戏目录 | 环境变量 `GUNWRIGHT_GAME_PATH`，否则当前工作目录，否则打包 EXE 所在目录 |
| 游戏版本 | `GunwrightDemo_Data/` 里的 `demo0.2.9` 之类的版本串，归一成 `0.2.9` |
| 用户数据目录 `{UserData}` | `%LOCALAPPDATA%` 上一级下的 `LocalLow\DefaultCompany\Gunwright Beta`（蓝图在 `Warbox\PlayerSaves`） |
| 管理器数据目录 | Windows：`%LOCALAPPDATA%\GunwrightModManager`；Linux：`~/.gunwright-mod-manager` |
| 安装记录、DLL 元数据缓存、被覆盖备份 | `<游戏目录>\GunwrightModManager` |

支持 BepInEx（`winhttp.dll` 或 `doorstop_config.ini` 加 `BepInEx/core/BepInEx*.dll`；BepInEx 6 的 `dotnet/` 运行时目录随同识别）与 MelonLoader 两种加载器标识符，目录与能力由已装加载器的 `supply` 表决定。

管理器在 `resources/builtin/` 内置 Gunwright Mod Hub 薄壳插件与 BepInEx 6 加载器；启动或更换游戏目录后，缺失组件会走正常安装管线写入并登记到 `installed.json`。游戏运行中或已受管其他加载器时跳过。

## 运行

```powershell
.\.venv\Scripts\python.exe modman.py
```

默认 Registry 索引地址为 `https://biancaoawa.github.io/GunwrightRegistry`；可在设置页改成其他 HTTPS 地址前缀或本地目录覆盖。也可以直接给 CLI 传索引：

```powershell
.\.venv\Scripts\python.exe modman.py --index https://example.com/registry packages
.\.venv\Scripts\python.exe modman.py --index-dir <registry-dir> plan <package-id>
.\.venv\Scripts\python.exe modman.py --game-path <game-dir> --index-dir <registry-dir> install <package-id>
```

CLI 全局参数写在子命令前：`--index`、`--index-dir`、`--game-path`、`--refresh`、`--json`、`--debug`、`--app-dir`；子命令有 `packages`、`plan`、`install`、`installed`、`verify`、`local-mods`、`disable`、`enable`、`remove`、`update`。`--debug` 开启 `DEBUG` 日志与 WebView 调试端口。

管理器日志在 `<管理器数据目录>\Latest.log`，每次启动把上一份存成带时间戳的历史文件，保留最新 5 份。

## 模组识别与安装

- 静态读取已安装 DLL 的 `MelonInfo` 与 `Gunwright.Mod.*` 程序集元数据，与 Registry 条目、安装记录对齐。
- 扫描已安装页时会识别未受控 DLL；只有文件名、安装目标与 GitHub Release 的 SHA-256 完全匹配且唯一时才自动接管，其余标为“仅本地”。
- 整合包是 `kind: "pack"` 的条目，成员是包的安装依赖，卸载时跟着走（用户点名安装或被别的包依赖的除外）；`install.mode: "patch"` 的包覆盖文件前先归档原件，卸载时还原。
- 加载器是 `kind: "modloader"` 的条目，安装、更新、卸载与模组走同一条管线；卸载按安装时落地的顶层目录与代理文件交还。
- 已安装页的“导入 ZIP”可导入本地模组压缩包：先预览识别出的插件 DLL、版本与将安装的文件，确认后再走同一条安装管线；非插件运行时文件会被跳过，游戏未装 BepInEx 且压缩包自带完整运行时则一并安装加载器。

## 界面

- 导航只保留已安装、目录、整合包、加载器、下载、设置、关于；翻译与错误修复页面已隐藏（页面仍在，但不显示在导航中）。
- 设置页包含开发者服务器区域：GitHub Device Flow 登录、激活 Key 兑换，以及服务器状态与移除操作。
- 界面使用 Gunwright 蓝图风格：深海军蓝底、浅蓝细网格、双线外框与等宽标签。

## 测试与构建

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
node --check gunwright_mod_manager/presentation/client_ui/js/main.js   # 其余脚本同理
.\build_exe.ps1
```

- 测试：`tests\`，UI 渲染相关用例需要 `PATH` 里有 Node。
- 打包：`build_exe.ps1` 产出 `dist\GunwrightModManager.exe`（`--onefile --windowed`）；Linux 用 `sh build_linux.sh` 产出 `dist/GunwrightModManager-linux-x64`。版本号取自 `modman.py` 的 `APP_VERSION`，发版时 tag 必须是 `v<版本>`。
- CI：`.github/workflows/tests.yml` 跑单测并检查客户端脚本语法；`.github/workflows/release.yml` 在 `v*` 标签上（或手动 `workflow_dispatch` 只构建不发布）并行构建 Windows 与 Linux 产物，校验校验和，再统一上传到同一份草稿 GitHub Release，说明从 `CHANGELOG.md` 对应版本段落生成。
- 打包脚本会先检查 `resources\builtin\` 里的内置文件，缺失时直接报错。

## 卸载

模组、加载器在“已安装”页卸载。程序本体不写注册表、不建快捷方式，删除可执行文件即可；管理器数据目录与 `<游戏目录>\GunwrightModManager` 可按需手动清理。

## 隐私与边界

- 不含遥测与使用统计。
- 日志上传入口随错误修复页一起隐藏，且本分支未配置上传地址：即使被调用也返回 `log_upload_disabled`，不会发出数据；要启用请把 `web_gui.LOG_UPLOAD_ENDPOINT` 指向自己控制的 HTTPS 接口（见 [日志上传](docs/log-upload-design.zh.md)）。
- 其余网络访问只读取数据：Registry 索引与模组 Release 元数据、模组 README、管理器自身的更新检查（`BiancaoAwa/GunwrightModManager` 的 GitHub Release）。
- 只接受 HTTPS Registry 与 Release 地址；外部资产只允许 `modloader` 包声明的主机白名单；ZIP 解压限制条目数、体积与压缩比并拒绝绝对路径与 `..`。
- 文件只能落在安装规则声明的根（`{Gunwright}`、`{UserData}`）之内；被用户改过的文件卸载时保留。
- README 只从模组登记的 GitHub 仓库读取，显示前移除脚本、表单、嵌入内容与非 GitHub 图片。

## 文档

- [docs/architecture.zh.md](docs/architecture.zh.md)（[English](docs/architecture.en.md)）：模块划分
- [docs/Flow.zh.md](docs/Flow.zh.md)（[English](docs/Flow.md)）：仓库结构、构建产物与待完成项
- [docs/log-upload-design.zh.md](docs/log-upload-design.zh.md)

## License

GNU Affero General Public License v3.0（AGPL-3.0），详见 [LICENSE](LICENSE)。原始版权归原作者所有。
