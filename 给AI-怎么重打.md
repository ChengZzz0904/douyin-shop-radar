# 抖店对标雷达 · 怎么重打（给任何 AI 看）

- 源码：本仓库 ChengZzz0904/douyin-shop-radar-build（私有，基于 konlu/VideoHot 提交 246c7018649a96ea365be636dfba86110eb79d47，MIT）。改了什么见 `抖店对标雷达-改了什么.md`。本机克隆在 `~/Claude/抖店对标雷达/douyin-shop-radar-build`。
- 版本号只改一处：`webapp/app_meta.py` 的 `APP_VERSION`，再把 `webapp/workspace.html` 左下角的 `v1.x.x` 跟着改。打包脚本都从 `APP_VERSION` 取。
- 改动检查：`cd webapp && ../.venv/bin/python -m unittest test_douyin_radar`（串行）。上游自己的测试会在 webapp/ 下留 accounts.sqlite3，打包前删掉，否则打包脚本的隐私检查会拦。
- 不要自己弄 Cookie：扫码登录要人用手机抖音扫。验收用的登录信息从这台电脑正式版的数据库只读转存，不打印。

## 出包验收：必须按客户的打开方式，双击打开后贴真链接跑通（12-18 定）

- 12-18 教训：v1.1.0 在终端里测都好好的，Leon 双击打开一贴短链接就报「检查 Cookie」。原因是双击打开的软件工作目录是 `/`（不可写），f2 一导入就往 `./logs` 写，抛 OSError。从终端直接跑二进制、或者先 `cd` 到可写目录再跑，都测不出来。
- 所以 **Mac 包出完必须跑**：`bash packaging/accept_macos_dmg.sh <dmg 路径>`。它会：挂载 dmg → 用 `open -n` 打开（等同双击，工作目录是 `/`）→ 临时数据目录 + 独立端口（默认 7840，不碰正在用的那份）→ 转存登录信息 → 用真分享链接 `https://v.douyin.com/ltYVXpRHNMM/` 调「识别名称」→ 必须认出账号名，退出码 0 才算过 → 只关自己开的那个进程、推出 dmg、删临时目录。
- 不许：从终端直接跑 `Contents/MacOS/VideoHot`、先 `cd` 再跑、用 `osascript quit` 按应用名退出（正式版和验收版同名，会把用户开着的那份一起关掉）。
- 要截图：`KEEP_OPEN=1 bash packaging/accept_macos_dmg.sh <dmg>`，软件不关，在它自己的窗口里点「＋ 添加账号」贴链接点「识别名称」截图，截完按脚本打印的命令收尾（临时目录里有登录信息副本，必须删）。
- Windows：我们**没有真 Windows 机器，安装包没在真 Windows 上装过**，交付时照实写「未在真 Windows 上装过」，不许写成已验证。同一个工作目录的修法覆盖了 Windows（子进程 cwd 指到 `%APPDATA%\VideoHot`，worker 自己也切过去），但没实测。有真机时照 Mac 的做法：双击桌面图标打开 → 贴同一条链接 → 识别名称必须成功。

## Mac 包（本机打）

1. Python 3.12 建 `.venv`，装 `requirements-desktop.txt`。
2. 重活套闸：`PATH="$PWD/.venv/bin:$PATH" zsh ~/Claude/工作流库/_共用工具/轻负载/重活 bash packaging/make_radar_dmg.sh`（负载高于 12 先等）。它先跑上游 `packaging/build_macos.sh`，再把 `VideoHot.app` 改名 `抖店对标雷达.app`，和「应用程序」快捷方式、`怎么用.txt`（来自 `抖店对标雷达-怎么用-Mac.txt`）一起打成 `~/Downloads/抖店对标雷达/抖店对标雷达-v<版本>-macos-arm64.dmg`。峰值占盘约 3G。网慢时（12-18 实测单条连接只有 17–185KB/s，新开的连接各有几百 KB/s）：构建要的 ffmpeg、语音模型包可以先用多段并发（curl -r 分段）下到 `build/macos/cache/`，脚本见到缓存就跳过，照样核 sha256。
3. 跑上面的验收脚本，过了才交。
4. 收尾删 `build/`、`dist/`、`release/`（能重建）。

## Windows 包（GitHub Actions 云端打）

1. 推 main 后：`gh workflow run build-windows.yml -R ChengZzz0904/douyin-shop-radar-build --ref main`，`gh run watch <运行号>` 等它跑完（约 10 分钟；Windows 机器按 2 倍算分钟，私有仓库每月 2000 分钟免费额度，够用）。
2. 下载：`bash packaging/fetch_windows_artifact.sh <运行号> ~/Downloads/抖店对标雷达/Windows安装包`。不用 `gh run download`（800MB 下到一半常报 unexpected EOF、不能续传）；脚本分 6 段并发、每段每轮重新取签名下载地址、按段续传，拼好后测压缩包，再用打包机算的 `windows.sha256` 逐个核对（最好再和运行日志里打印的值对一遍）。
3. 旧版本的 Setup.exe、Portable zip 和旧的 sha256 文件删掉。
