"""无头渲染管理器客户端并截图（开发用预检，不是打包 WebView 验收）。

用途：改动 `presentation/client_ui/` 后，在没有 WebView 宿主的情况下也能看到真实排版。
页面数据全部来自本机管理器 `ClientApi` 的真实快照（读取当前配置、游戏目录与安装状态），
不再内置示例模组、示例链接或占位数值。脚本只把本机接口的返回值注入页面，再用无头 Edge 截图。

```powershell
python tools/gui_render_check.py --out artifacts/gui-installed-page.png
```

**它替代不了**打包客户端里的人工交互验收：点击穿透、滚动、真实后端的异步时序仍需肉眼确认。
需要本机安装 Microsoft Edge；没有 Edge 时脚本会直接报错退出。
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from modman import APP_VERSION  # noqa: E402
from gunwright_mod_manager.application.data_hub import KEYS  # noqa: E402
from gunwright_mod_manager.presentation.web_gui import ClientApi  # noqa: E402

EDGE_CANDIDATES = (
    Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
)
CLIENT_UI = ROOT / "gunwright_mod_manager" / "presentation" / "client_ui"


def _call_safely(operation: Callable[[], Any]) -> dict[str, Any]:
    """调用真实管理器接口；接口自己报错时把错误原样交给页面。"""
    try:
        return operation()
    except Exception as exc:  # noqa: BLE001 - 预检要把真实失败显示出来，而不是拿假数据顶替
        return {
            "ok": False,
            "code": "preview_backend_error",
            "message": f"{type(exc).__name__}: {exc}",
        }


def collect_real_payloads(app_dir: Path | None) -> dict[str, Any]:
    """从本机管理器取当前真实快照与页面启动会用到的接口返回值。"""
    api = ClientApi(APP_VERSION, app_dir=app_dir)
    try:
        snapshot: dict[str, dict[str, Any]] = {}
        for key in KEYS:
            if key == "diagnosis":
                snapshot[key] = {
                    "revision": api.data.revision(key),
                    "value": None,
                    "known": False,
                }
                continue
            try:
                value = api.data.refresh_now(key)
                snapshot[key] = {
                    "revision": api.data.revision(key),
                    "value": value,
                    "known": True,
                }
            except Exception:  # noqa: BLE001 - 数据层读不出来时保持真实的 unknown 状态
                snapshot[key] = {
                    "revision": api.data.revision(key),
                    "value": None,
                    "known": False,
                }

        responses = {
            "bootstrap": _call_safely(api.bootstrap),
            "get_installed": _call_safely(api.get_installed),
            "get_environment": _call_safely(api.get_environment),
            "get_modloaders": _call_safely(api.get_modloaders),
            "load_catalog": _call_safely(api.load_catalog),
            "get_settings": _call_safely(api.get_settings),
            "get_queue": _call_safely(api.get_queue),
            "get_developer_servers": _call_safely(api.get_developer_servers),
            "get_manager_update": _call_safely(api.get_manager_update),
            "get_log_sources": _call_safely(api.get_log_sources),
            "find_game_path": _call_safely(api.find_game_path),
            "verify_installed": _call_safely(api.verify_installed),
        }
        return {"snapshot": snapshot, "responses": responses}
    finally:
        api.data.close()


PREVIEW_BRIDGE = """// 无头截图专用的 pywebview 桥：返回值全部来自本机管理器的真实接口。
const PREVIEW = %(payload)s;

const METHODS = {
    bootstrap: async () => PREVIEW.responses.bootstrap,
    data_subscribe: async (keys) => ({
        ok: true,
        keys: keys || [],
        snapshot: PREVIEW.snapshot,
    }),
    data_request: async (key) => ({ok: true, key: String(key || "")}),
    client_log: async (level, message) => {
        if (String(level) === "error" || String(level) === "warning") {
            console.log("CLIENT_LOG " + String(level) + ": " + String(message || "").slice(0, 300));
        }
        return {ok: true};
    },
    startup_trace: async () => ({ok: true}),
    get_installed: async () => PREVIEW.responses.get_installed,
    get_environment: async () => PREVIEW.responses.get_environment,
    get_modloaders: async () => PREVIEW.responses.get_modloaders,
    load_catalog: async () => PREVIEW.responses.load_catalog,
    get_settings: async () => PREVIEW.responses.get_settings,
    get_queue: async () => PREVIEW.responses.get_queue,
    get_developer_servers: async () => PREVIEW.responses.get_developer_servers,
    get_manager_update: async () => PREVIEW.responses.get_manager_update,
    get_log_sources: async () => PREVIEW.responses.get_log_sources,
    find_game_path: async () => PREVIEW.responses.find_game_path,
    verify_installed: async () => PREVIEW.responses.verify_installed,
};

window.pywebview = {
    api: new Proxy(METHODS, {
        get(target, name) {
            if (name in target) return target[name];
            return async () => ({
                ok: false,
                code: "headless_preview_method_unavailable",
                message: "该操作没有在当前无头预览中触发：" + String(name),
            });
        },
    }),
};

// 真实 initialize() 会先进入已安装页；这里等它准备好之后切到命令行指定的页面。
window.addEventListener("DOMContentLoaded", () => {
    const targetPage = %(page)s;
    const focusPackageId = %(focus)s;
    let tries = 0;
    const switchPage = () => {
        if (typeof state === "undefined" || !state.ready) {
            if (tries++ < 100) window.setTimeout(switchPage, 100);
            return;
        }
        Promise.resolve(showPage(targetPage)).then(() => {
            if (!focusPackageId) return;
            window.setTimeout(() => focusPackage(focusPackageId), 800);
        }).catch((error) => {
            console.error("preview page switch failed:", error);
        });
    };
    window.setTimeout(switchPage, 300);
});
"""


def find_edge() -> Path:
    for candidate in EDGE_CANDIDATES:
        if candidate.is_file():
            return candidate
    raise SystemExit("Microsoft Edge was not found; this pre-check needs it for headless rendering.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Headless client rendering pre-check")
    parser.add_argument("--out", default="artifacts/gui-installed-page.png", help="screenshot output path")
    parser.add_argument("--app-dir", default=None, help="manager data directory (defaults to the real local app dir)")
    parser.add_argument("--page", default="installed",
                        help="page to show before the screenshot: installed | catalog | packs | translations | downloads | modloaders | settings | about")
    parser.add_argument(
        "--focus",
        default="",
        help="package id to jump to through focusPackage() before the screenshot",
    )
    parser.add_argument("--window-size", default="1400,1000")
    parser.add_argument(
        "--show-console",
        action="store_true",
        help="print Edge's console output (frontend errors land there)",
    )
    args = parser.parse_args(argv)

    # Edge 按**自己的**工作目录解析 --screenshot 的相对路径，所以这里必须先转成绝对路径，
    # 否则相对 --out 会静默写不出去。
    output = Path(args.out).expanduser().resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    edge = find_edge()
    app_dir = Path(args.app_dir).expanduser().resolve() if args.app_dir else None
    payload = collect_real_payloads(app_dir)

    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        client = root / "client"
        shutil.copytree(CLIENT_UI, client)
        bridge = PREVIEW_BRIDGE % {
            "payload": json.dumps(payload, ensure_ascii=False),
            "page": json.dumps(args.page),
            "focus": json.dumps(args.focus),
        }
        (client / "preview-api.js").write_text(bridge, encoding="utf-8")

        index = client / "index.html"
        html = index.read_text(encoding="utf-8")
        if "<head>" not in html:
            raise SystemExit("index.html has no <head> to inject into")
        index.write_text(
            html.replace("<head>", '<head>\n<script src="preview-api.js"></script>', 1),
            encoding="utf-8",
        )

        if output.exists():
            output.unlink()
        completed = subprocess.run(
            [
                str(edge),
                "--headless=new",
                "--disable-gpu",
                "--hide-scrollbars",
                f"--user-data-dir={root / 'edge-profile'}",
                f"--window-size={args.window_size}",
                "--virtual-time-budget=8000",
                "--enable-logging=stderr",
                "--v=0",
                f"--screenshot={output}",
                index.as_uri(),
            ],
            capture_output=True,
            text=True,
            # Edge 在中文 Windows 上会输出非 UTF-8 字节；用替换式解码，避免读线程直接崩掉
            # 并把 stdout/stderr 变成 None。
            encoding="utf-8",
            errors="replace",
            timeout=180,
        )
        if args.show_console:
            print("--- edge stdout ---")
            print((completed.stdout or "")[-4000:])
            print("--- edge stderr ---")
            print((completed.stderr or "")[-6000:])
        if not output.is_file():
            print((completed.stdout or "")[-2000:], file=sys.stderr)
            print((completed.stderr or "")[-2000:], file=sys.stderr)
            raise SystemExit("headless Edge did not produce a screenshot")

    print(f"wrote {output} ({output.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
