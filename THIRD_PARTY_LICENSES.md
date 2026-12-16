# Third-Party Open Source Licenses

VideoHot integrates or invokes the following open-source projects. All rights belong to their respective authors.

| Component | Purpose | License | Project URL |
|---|---|---|---|
| Flask / Werkzeug | Local HTTP & SSE server | BSD-3-Clause | https://flask.palletsprojects.com/ |
| pywebview | Windows Edge WebView2 and macOS WKWebView windows | BSD-3-Clause | https://pywebview.flowrl.com/ |
| PyObjC | Cocoa bridge on macOS | MIT | https://github.com/ronaldoussoren/pyobjc |
| pystray | System tray icon & menu | LGPL-3.0 | https://github.com/moses-palmer/pystray |
| Pillow | Icon generation & image utilities | MIT-CMU | https://python-pillow.org/ |
| Playwright | Local Chrome/Edge automation for Douyin sync | Apache-2.0 | https://playwright.dev/python/ |
| f2 | Douyin profile & works metadata helper | Apache-2.0 | https://github.com/Johnserf-Seed/f2 |
| yt-dlp | Multi-platform single-link video downloader | Unlicense | https://github.com/yt-dlp/yt-dlp |
| FFmpeg | Audio extraction (16kHz mono WAV) | LGPL / GPL | https://ffmpeg.org/ |
| Node.js | Runtime for local offline ASR worker | MIT | https://nodejs.org/ |
| @marswave/coli & sherpa-onnx-node | Offline SenseVoice + Silero VAD speech recognition | Apache-2.0 / MIT | https://github.com/k2-fsa/sherpa-onnx |
| wx_channel v5.7.23 (Windows distribution only) | Local WeChat Channels helper | MIT | https://github.com/nobiyou/wx_channel |
| MinHook (embedded in wx_channel) | API hooking library used by wx_channel | BSD-2-Clause | https://github.com/TsudaKageyu/minhook |

The macOS build uses darwin-arm64 and darwin-x64 FFmpeg binaries, the Node runtime distributed with Playwright, and the SenseVoice INT8 and Silero VAD models. The Intel build compiles the sherpa-onnx Node addon from source. See bundled notices in `Contents/Resources/runtime` and `Contents/Resources/playwright/driver`, [FFmpeg sources](https://ffmpeg.org/releases/), [SenseVoice model terms](https://github.com/modelscope/FunASR#license), and [Silero VAD](https://github.com/snakers4/silero-vad).

> Note: No personal user credentials, cookies, API keys, or proprietary datasets are bundled in this repository or its official releases.
