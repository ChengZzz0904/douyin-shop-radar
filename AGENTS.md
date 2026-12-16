# 桌面客户端

- `desktop_app.py` 管理共用服务与命令行子进程。macOS 图形界面由 `macos_app.py` 在主线程运行 Cocoa 与 WKWebView。Windows 使用 WebView2 和 pystray。
- 资源与可写目录统一由 `webapp/app_paths.py` 解析。Mac 应用包只读，使用 Playwright 随附的 Node。所有用户数据写到数据目录或用户选定的媒体与笔记目录。
- macOS 14 及以上分别用 arm64 和 x86_64 的 Python 构建。Intel 版从源码编译 sherpa-onnx 的 Node 扩展。两个架构共用 `packaging/build_macos.sh` 和 `packaging/videohot.spec`。`packaging/check_macos.py` 检查每个原生文件的架构、最低系统版本和动态库路径。变更启动或打包逻辑后，按 `docs/macOS.md` 的步骤重新构建，运行 `python -m unittest discover -s webapp -p test_macos.py` 和 `node --test webapp/test_submission.cjs`，并用隔离的 `VCA_DATA_DIR` 验证窗口、退出、MCP 与离线语音识别。
