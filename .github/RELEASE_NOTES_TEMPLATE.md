<!--
Release notes template. The release workflow seeds a draft from the matching
CHANGELOG.md section; replace or extend it with user-facing notes before publishing.
-->

## 中文

- **{一句话概括}**：{细节}

**内置组件：**管理器自带 Gunwright Mod API 契约插件、原生 Gunwright Mod Hub 插件与 BepInEx 6 加载器，首次启动或切换游戏目录后会自动部署到游戏目录。
**要求：**Windows 10/11 需要 Microsoft Edge WebView2 Runtime（通常已随系统提供）。
**签名状态：**构建未进行代码签名；请使用随附的 `.sha256` 文件校验 `GunwrightModManager.exe`。

## English

- **{short summary}**: {details}

**Bundled components:** the manager ships the Gunwright Mod API contract plugin, the native Gunwright Mod Hub plugin and the BepInEx 6 runtime, and provisions them into the game directory on startup or after changing the game path.
**Requirements:** Windows 10/11 with Microsoft Edge WebView2 Runtime (normally included with supported systems).
**Signing status:** builds are unsigned; verify `GunwrightModManager.exe` with the bundled `.sha256` file.
