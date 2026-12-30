# 日志上传

**中文** | [English](log-upload-design.en.md)

上传通道在代码里保留，但本分支不配置上传地址（`web_gui.LOG_UPLOAD_ENDPOINT` 为空）。侧栏「上传日志」选一项后，`ClientApi.upload_log(source_id)` 返回失败码 `log_upload_disabled`，不会把日志发出去。

上传函数本身的行为：把日志文件最新 8 MiB 按 UTF-8 `text/plain` POST 到配置的 HTTPS 地址，读到 2xx 和返回的 Paste URL 即成功；不持久化日志副本，不自动重试。

`ClientApi.get_log_sources()` 仍列出可选日志：管理器日志恒在且恒可用，运行时日志由标识符按检测到的运行时布局给出路径，文件存在才算可用。启动、刷新目录和后台定时都不会上传。

要启用上传，把 `LOG_UPLOAD_ENDPOINT` 设为自己控制的 HTTPS 接口；客户端只按上面的约定收发，服务端需自行部署。
