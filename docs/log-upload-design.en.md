# Log Upload

[中文](log-upload-design.zh.md) | **English**

The upload path stays in the code, but this fork configures no endpoint
(`web_gui.LOG_UPLOAD_ENDPOINT` is empty). Picking an entry from the sidebar's "Upload Log"
menu makes `ClientApi.upload_log(source_id)` fail with `log_upload_disabled`; nothing leaves
the machine.

The upload function itself posts the latest 8 MiB of a log file as UTF-8 `text/plain` to the
configured HTTPS endpoint and succeeds on a 2xx response carrying a paste URL; it keeps no
copy of the log and does not retry.

`ClientApi.get_log_sources()` still lists logs: the manager log is always present and
available, while a runtime log's path comes from its identifier and counts as available only
if the file exists. Nothing is uploaded at startup, on catalog refresh, or on a timer.

To enable upload, point `LOG_UPLOAD_ENDPOINT` at an HTTPS endpoint you control.
