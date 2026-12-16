# VideoHot · macOS 使用说明

macOS 适配基于上游 v1.0.12（commit [`5c9497b`](https://github.com/konlu/VideoHot/commit/5c9497b04f720100b09ac3cb2cc15c6c7e2f14ac)）。两个安装包均面向 **macOS 14 及以上**。在苹果菜单中选择“关于本机”，检查系统版本和芯片。

| 关于本机 | 选择的安装包 |
|---|---|
| 芯片为 Apple M 系列 | `VideoHot-macOS-arm64.dmg` |
| 处理器为 Intel | `VideoHot-macOS-x86_64.dmg` |

最低系统版本设为 macOS 14.0。2026 年 12 月 16 日，在 macOS 26.2 的 Apple M4 Mac mini 上实际启动并验证了 arm64 版窗口、FFmpeg、MCP 与离线中文语音识别；x86_64 版完成了打包和架构检查，尚未在实体 Intel Mac 上验证。macOS 14 和 15 尚未实机测试，macOS 13 及更早版本暂不在适配范围内。

## 安装和启动

1. 打开对应的 `.dmg` 文件，把 `VideoHot.app` 拖到 `Applications`，推出磁盘映像。
2. 从“应用程序”打开 VideoHot。此构建使用本地临时签名，未做 Apple 开发者签名和公证。如果 macOS 提示无法验证开发者，请先核对来源与文件校验值。确认可信后，在“系统设置 → 隐私与安全性”里为这个应用选择“仍要打开”。
3. 打开“连接与设置”查看环境检查。FFmpeg、FFprobe、Node.js、SenseVoice 和 Silero VAD 已内置。语音识别可离线运行。下载网络视频、同步账号和调用云端模型需要网络。

点击红色关闭按钮或按 ⌘W 可隐藏窗口，转写和雷达任务继续运行。点击程序坞图标或选择“VideoHot → 显示主窗口”可恢复。按 ⌘Q 退出应用并停止后台服务。请在正在处理的任务结束后再退出。

## 数据和可选服务

- 从“VideoHot → 打开数据目录”进入 `~/Library/Application Support/VideoHot/`。数据库、配置和默认媒体库都保存在应用包外。迁移前请退出应用，使用加密备份保护其中的登录信息与密钥。自定义媒体库和知识库需单独备份。
- 本地工作台只监听 `127.0.0.1`，默认端口为 `7800`，已被占用时自动另选。通过应用菜单可在默认浏览器中打开同一工作台。
- 抖音主页同步需本机安装 Chrome 或 Edge 并在应用中完成账号配置。视频号同步需另行运行兼容的本地 `wx_channel` 服务，Mac 版未内置该助手。
- AI 校对和带货分析需配置模型服务。使用这些功能会把相关文本发送到所选服务。安装版的本地语音识别使用 SenseVoice，未打包可选的 FunASR。
- 如需 MCP，将应用放到最终位置后，在“连接与设置 → 本地 MCP Server”复制配置。默认程序路径为 `/Applications/VideoHot.app/Contents/MacOS/VideoHot`，参数为 `--mcp`。
- 版本检查显示上游发布信息。升级 Mac 版时退出应用，再替换 `VideoHot.app`，或使用含 macOS 适配的源码重新构建。

## 从源码构建

准备 Python 3.12、带开发头文件的 Node.js 22 或 24、npm 和 Xcode 命令行工具。脚本按 Python 进程的架构打包。构建 Apple 芯片版用 arm64 的 Python，构建 Intel 版用 x86_64 的 Python。可在 Intel Mac 上构建 Intel 版，也可在安装了 Rosetta 的 Apple 芯片 Mac 上使用独立的 x86_64 Python 环境。请为两种架构分别创建虚拟环境。

在解压后的源码目录执行以下命令。

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-desktop.txt
bash packaging/build_macos.sh
```

用 `python -c 'import platform; print(platform.machine())'` 查看当前目标架构。脚本校验 FFmpeg、FFprobe 和语音模型，并在 `build/macos/` 分架构安装转写依赖。Intel 构建使用 sherpa-onnx 1.12.33，从对应源码重新编译 Node 扩展，要求 SDK 支持 x86_64。构建脚本默认使用当前 Xcode 命令行工具选中的 SDK；若需选择其他已安装 SDK，可在构建前设置 `SDKROOT`。

产物为 `dist/<架构>/VideoHot.app` 和 `dist/VideoHot-macOS-<架构>.dmg`。重复构建会覆盖同架构的产物。生成磁盘映像前，脚本检查原生组件、应用签名、下载器启动，并用模型自带的中文样音测试长音频离线转写。

开发时可用 `python desktop_app.py` 启动原生窗口，源码模式另需本机 FFmpeg 与 `tools/local-asr` 依赖。源码模式默认将数据放在 `webapp/`，建议用 `VCA_DATA_DIR` 指定独立的测试目录。
