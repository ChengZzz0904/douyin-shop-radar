# 桌面客户端

- `desktop_app.py` 管理共用服务与命令行子进程。macOS 图形界面由 `macos_app.py` 在主线程运行 Cocoa 与 WKWebView，微信视频号连接由 `webapp/wx_helper_macos.py` + `webapp/wx_helper_assets/` 提供（仅在 macOS 打包）；Windows 使用 WebView2、pystray 与内置 `wx_channel.exe`。
- 资源与可写目录统一由 `webapp/app_paths.py` 解析。Mac 应用包只读，复用 Playwright 随附的 Node；所有用户数据写入平台数据目录或 `VCA_DATA_DIR`。
- macOS 14+ 共用 `packaging/build_macos.sh` 和 `packaging/videohot.spec`，产出于 `release/VideoHot-v<version>-macos-<arch>.{dmg,zip}`，`packaging/check_macos.py` 校验原生 Mach-O 架构、最低系统版本与 `@rpath`。变更启动、助手或打包逻辑后，同步跑通 `test_macos.py`、`test_wx_helper_macos.py`、`test_submission.cjs` 与 `packaging/audit_clean.py`。
