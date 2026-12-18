# 抖店对标雷达

给抖店卖家、带货卖家找「低粉爆款」对标的桌面软件：把同行的抖音账号加进来，软件自动同步作品，把比同行平时多出好几倍赞的作品排在前面，照着拆、照着拍。

> **本项目基于 [konlu/VideoHot](https://github.com/konlu/VideoHot)（MIT 许可证）改造。** 采集、雷达、转写这些核心能力和绝大部分代码都出自原作者 konlu，功劳归原作者。原版许可证和版权行原样保留在 [LICENSE](LICENSE)。

## 下载

- **Mac（只支持 Apple 芯片，macOS 14 及以上）**：到 [Releases](https://github.com/ChengZzz0904/douyin-shop-radar/releases/latest) 下载 `douyin-shop-radar-v1.1.1-macos-arm64.dmg`（抖店对标雷达安装包），可以用同页的 `SHA256SUMS.txt` 核对文件。
- **Windows**：还在测，暂不提供。
- 第一次打开如果提示「无法验证开发者」：去 系统设置 → 隐私与安全性 → 点「仍要打开」。

## 和原版 VideoHot 比，改了哪些

1. **抖音扫码登录**：「连接与设置 → 抖音」点「扫码登录抖音」，用手机抖音扫一下就存好登录信息；原来的手动贴 Cookie 收进「高级」。
2. **修复双击打开时误报「检查 Cookie」**：从 Finder 双击打开时，软件的工作目录是 `/`（不可写），抖音采集一启动就往 `./logs` 写日志失败，这个本机错误被当成 Cookie 问题报出来。现在采集子进程在数据目录里运行，本机出错也不再说成 Cookie 的问题。
3. **短链接解析**：手机里「分享 → 复制链接」得到的整段文字可以直接贴；贴的是单条视频就自动换成作者主页；贴店铺 / 商品链接会直接说明不是账号主页。
4. **抖店分类**：默认分类改成 抖店 / 带货 / 起店 / 选品。
5. **界面去黑话**：首页、设置页、提示条都换成大白话，只在真缺东西时才提示。
6. **视频号默认收起**：视频号连接要装根证书、改系统代理，默认关、默认收起，勾选了才启用。
7. **自动更新关闭**：原版的自动更新会把软件换回 VideoHot，这一版关掉了。

逐条细节见 [抖店对标雷达-改了什么.md](抖店对标雷达-改了什么.md)。

## 怎么用（5 步）

1. 双击安装包，在弹出的窗口里把「抖店对标雷达」图标拖到旁边的「应用程序」文件夹上，再到「应用程序」（或启动台）里打开它。别在安装包窗口里直接双击打开：安装包是只读的，弹出后软件就没了。提示「无法验证开发者」就去 系统设置 → 隐私与安全性 → 点「仍要打开」。
2. 第一次用先登录抖音：「连接与设置 → 抖音」点「扫码登录抖音」，弹出的窗口里等十几秒二维码出来，用手机抖音扫一下（建议用小号），登录好窗口自己关。
3. 点「＋ 添加账号」：在抖音里打开同行的主页，点右上角「分享 → 复制链接」，把整段文字贴进来，会自动认出名字；分类选 抖店 / 带货 / 起店 / 选品，再点「刷新」同步作品。
4. 之后看「雷达与发现」里的「破圈黑马」：比同行平时多出好几倍赞的作品排在前面，照着拆、照着拍。
5. 这一版不自动更新；「视频号」那一项默认收起、默认关，老板不用点。

---

<details>
<summary>以下是原版 VideoHot 的说明（原样保留）</summary>

<div align="center">
  <img src="webapp/brand.svg" width="84" height="84" alt="VideoHot Logo" />
  <h1>VideoHot</h1>
  <p><strong>支持 macOS 与 Windows 的本地短视频对标、热点增速雷达、离线口播转写与 Obsidian 知识沉淀工作台</strong></p>

  <p>
    <a href="https://github.com/konlu/VideoHot/releases/latest">
      <img src="https://img.shields.io/github/v/release/konlu/VideoHot?style=flat-square&color=FF584C&label=Download" alt="Latest Release" />
    </a>
    <a href="https://github.com/konlu/VideoHot/actions/workflows/ci.yml">
      <img src="https://img.shields.io/github/actions/workflow/status/konlu/VideoHot/ci.yml?style=flat-square&label=CI" alt="CI Status" />
    </a>
    <img src="https://img.shields.io/badge/macOS-14%2B%20arm64%20%7C%20x86__64-097769?style=flat-square" alt="macOS 14+ arm64 / x86_64" />
    <img src="https://img.shields.io/badge/Platform-Windows%2010%2F11%20x64-0EA5E9?style=flat-square" alt="Windows x64" />
    <a href="LICENSE">
      <img src="https://img.shields.io/badge/License-MIT-22C55E?style=flat-square" alt="MIT License" />
    </a>
  </p>

  <p>
    <strong>简体中文</strong> · <a href="README.en.md">English</a> · <a href="https://github.com/konlu/VideoHot/releases/latest">下载最新版安装包 (.exe)</a>
  </p>
</div>

---

## macOS 版

支持 macOS 14 及以上（Apple 芯片 `arm64` 与 Intel `x86_64`），可直接从 [GitHub Releases](https://github.com/konlu/VideoHot/releases/latest) 下载 `.dmg` 安装包，或参考 [macOS 使用与构建说明](docs/macOS.md) 从源码构建。内置 FFmpeg、离线中文语音转写模型与 **纯 Python 微信视频号连接助手**（支持 PAC 定向分流与 Clash 代理级联）。

## 界面预览

<table>
  <tr>
    <td align="center" width="50%">
      <img src="docs/images/01-accounts.png" alt="对标账号工作台" />
      <br /><sub>对标账号与跨账号全文检索工作台</sub>
    </td>
    <td align="center" width="50%">
      <img src="docs/images/02-radar-dark.png" alt="雷达与发现（深色模式）" />
      <br /><sub>雷达与发现：24h / 7天起量增速与破圈黑马（深色）</sub>
    </td>
  </tr>
  <tr>
    <td align="center" width="50%">
      <img src="docs/images/03-radar-light.png" alt="雷达与发现（日间模式）" />
      <br /><sub>原生一体化顶栏 + 日间 / 夜间双主题适配</sub>
    </td>
    <td align="center" width="50%">
      <img src="docs/images/04-collector.png" alt="单条链接批量采集" />
      <br /><sub>单条链接采集：抖音 / B站 / YouTube 一键提取口播</sub>
    </td>
  </tr>
</table>

---

## 核心特性

- **原生 macOS 桌面客户端**：使用 Cocoa 与 WKWebView，支持程序坞恢复、原生菜单、关闭窗口后继续后台任务和 Finder 定位文件。
- **原生 Windows 桌面客户端**：基于 Edge WebView2（`pywebview`）+ 系统托盘（`pystray`），无浏览器地址栏与控制台黑框；关闭窗口自动最小化到托盘，后台定时巡检与转写队列不中断。
- **对标账号与分类管理**：支持抖音与微信视频号创作者追踪，提供账号分类增删改合并、批量调整分类、星标置顶、全文检索（发布文案 / 口播逐字稿 / AI 分析）与变现排期画像。
- **雷达与发现（增速 & 自动盯盘）**：基于本地历史快照对比 24 小时 / 7 天点赞增速与超平时爆发倍数，支持按账号分类筛选、分赛道分组与左侧快速定位条，可开启无人值守定时盯盘。
- **本地离线口播转写 + AI 带货识别 & 同音错字校对**：
  - 内置常驻本地离线语音引擎（`@marswave/coli` · SenseVoice Small INT8 + Silero VAD），断网也能转写，无云端转写按量费用。
  - 支持接入任意 OpenAI 兼容大模型（DeepSeek / OpenAI / 豆包 / 通义千问等），识别带货线索的同时可选对口播同音错别字进行上下文温和纠偏（保留原话口吻、不改写内容）。
  - 统一抽屉式文案阅读器支持**一键复制文案**与**一键导出 Obsidian Markdown**。
- **单条链接采集**：直接粘贴抖音、B站、YouTube 分享文案或链接列表，批量下载并提取口播逐字稿，可自定义本地音视频留存目录并一键清理原片释放磁盘。
- **数据完全本地化与隔离**：Windows 安装版数据存放在 `%APPDATA%\VideoHot\`，便携版存放在同级 `data/` 目录；macOS 数据存放在 `~/Library/Application Support/VideoHot/`。软件升级不覆盖用户数据库、设置或 Cookie，也不会上传账号信息与密钥。
- **内置本地 MCP Server**：通过 `mcp_server.py` 将本地对标库、逐字稿与起量雷达暴露给 Claude Code / Cursor / Antigravity 等 AI Agent 直接检索分析。

---

## 快速开始（Windows 用户直接下载 `.exe`）

前往 **[GitHub Releases](https://github.com/konlu/VideoHot/releases/latest)** 下载最新版本：

1. **安装版（推荐）**：下载单个 `VideoHot-vX.Y.Z-Setup.exe`
   - 双击一路「下一步」安装，自动创建桌面快捷方式（免管理员权限，支持正规卸载与新版覆盖升级）。
   - 已内置 Python 桌面端、Node.js、FFmpeg、本地离线语音模型（SenseVoice + Silero VAD）与视频号助手 `wx_channel`，无需自己配置开发环境。
2. **绿色便携版**：下载 `VideoHot-vX.Y.Z-Portable-win64.zip`
   - 解压后双击 `VideoHot.exe` 即可运行，数据独立保存在同级 `data/` 文件夹。

### 首次使用按需配置（全部在软件内「连接与设置」完成）

| 功能 | 是否内置 / 获取方式 | 说明 |
| --- | --- | --- |
| 桌面端 / Node / FFmpeg / 本地 ASR 框架 | **已内置于安装包** | 打开即用，无需手工安装 |
| 离线语音模型（SenseVoice + VAD，约 230 MB） | **已内置于安装包** | 安装即完整离线可用，首条视频无需联网下载模型 |
| 抖音主页同步 | 软件内填写你的抖音 Cookie | 仅保存在本机 SQLite，不回显、不上传 |
| 微信视频号同步 | Windows 内置 [wx_channel](https://github.com/nobiyou/wx_channel)；macOS 内置纯 Python 视频号连接助手 | Windows 首次允许一次管理员权限（微信 4.2+ 支持一键修复）；macOS 在设置页点击「安装并信任根证书 → 启动视频号助手」即可连接，支持 PAC 分流与 Clash 级联不断网 |
| AI 带货识别 & 同音错字校对 | 软件内填写任意 OpenAI 兼容 API Key | 不配 Key 也可正常使用全部本地转写与雷达功能 |

### 被杀毒软件误报 / 拦截怎么办

VideoHot 是未做商业代码签名的开源程序，内置的视频号助手又需要管理员权限、本地代理与证书才能读取微信视频号页面，这类组合容易被杀毒软件的机器学习规则误判（名称通常带 `!ml`，例如 `Trojan:Win32/Bearfoos.A!ml`）。源码完全公开，发版由 GitHub Actions 从源码自动构建。

1. **确认安装包来源**：只从本仓库 [Releases](https://github.com/konlu/VideoHot/releases/latest) 下载，并用同页的 `SHA256SUMS.txt` 核对：`Get-FileHash .\VideoHot-vX.Y.Z-Setup.exe`。
2. **Windows 已保护你的电脑（SmartScreen）**：点「更多信息」→「仍要运行」。
3. **被 Microsoft Defender 隔离 / 删除**：打开「Windows 安全中心 → 病毒和威胁防护 → 保护历史记录」，找到 VideoHot 相关条目 →「操作」→「允许」或「还原」；若程序文件已被删除，允许后重新安装一次即可。
4. **管理员权限确认框**：首次连接视频号时会弹出一次 `VideoHot.exe` 的管理员确认，用于启动视频号助手；拒绝只影响视频号功能，抖音与本地转写不受影响。
5. 欢迎把误报样本提交到 [Microsoft 安全情报](https://www.microsoft.com/en-us/wdsi/filesubmission)（选择 *Incorrectly detected*），帮助后续版本更快被放行。

---

## 接入 AI Agent（本地 MCP Server）

支持在 Claude Desktop / Cursor / Claude Code / Antigravity 等 MCP 客户端中直接查询本地对标库、逐字稿与起量雷达。打开软件「连接与设置 → 本地 MCP Server」可**一键复制**当前环境可直接运行的配置：

- **Windows 安装版 / 便携版（无需安装 Python）**：直接由 `VideoHot.exe --mcp` 提供 stdio 服务：
```json
{
  "mcpServers": {
    "video-copy-analyzer": {
      "command": "C:\\Users\\<YourName>\\AppData\\Local\\Programs\\VideoHot\\VideoHot.exe",
      "args": ["--mcp"]
    }
  }
}
```
- **源码运行模式**：
```json
{
  "mcpServers": {
    "video-copy-analyzer": {
      "command": "python",
      "args": ["<path-to-repo>/mcp_server.py"]
    }
  }
}
```

---

## 开发者指南：源码运行与打包

### 1. 环境准备与源码启动

Windows：Windows 10/11 (x64)、Python 3.11+、Node.js 20+、FFmpeg。

macOS：Python 3.12、Node.js 22 或 24、npm 与 Xcode 命令行工具；构建要求和两种芯片的步骤见 [macOS 使用与构建说明](docs/macOS.md)。

```powershell
git clone https://github.com/konlu/VideoHot.git
cd VideoHot

pip install -r requirements-desktop.txt
python desktop_app.py
```

如需以传统浏览器模式或纯后端服务启动：

```powershell
python desktop_app.py --browser
# 或直接启动 Flask 服务
python webapp/server.py
```

### 2. 运行测试与隐私干净度审计

```powershell
# 提交前检查仓库内是否存在密钥、Cookie、个人路径或数据库残留
python packaging/audit_clean.py

# 运行核心单元与前端测试
python webapp/test_accounts.py
python webapp/test_phase2_crud_smart.py
python webapp/test_intel_and_mcp.py
python webapp/test_collector_asr.py
node --test webapp/test_submission.cjs
```

### 3. 本地打包桌面端与安装器

```powershell
# 标准构建（输出 dist\VideoHot\VideoHot.exe、Portable ZIP，若本机已装 Inno Setup 6 则同步生成 Setup.exe）
.\packaging\build_exe.ps1

# 如需将本机 ~/.coli/models 离线语音模型一并打进包
.\packaging\build_exe.ps1 -IncludeModels
```

### 4. GitHub Actions 自动发版

推送 `v*` 标签即可触发 `.github/workflows/release.yml`，自动在 `windows-latest` 上完成审计、测试、从源码编译 PyInstaller 启动器（降低杀毒软件误报）、打包并发布 `Setup.exe`、`Portable-win64.zip` 与 `SHA256SUMS.txt` 到 GitHub Releases：

```bash
git tag v1.0.0
git push origin v1.0.0
```

---

## 项目目录结构

```text
VideoHot/
├── desktop_app.py              # Windows 与 macOS 共用的桌面入口
├── macos_app.py                # macOS Cocoa 窗口、Dock 恢复与原生菜单
├── packaging/build_macos.sh    # macOS arm64 / x86_64 打包、Mach-O 校验与 ASR 冒烟脚本
├── webapp/wx_helper_macos.py   # macOS 内置微信视频号连接助手（定向 MITM / PAC / Clash 级联 / ISAAC64）
├── main.py                     # 单条链接采集 CLI 入口
├── vca_batch.py                # 批量提取处理核心
├── mcp_server.py               # 本地 MCP Server（供 AI Agent 调用）
├── setup_env.py                # 命令行一键环境检测与补齐脚本
├── webapp/                     # 本地后端 API、SQLite 存储、雷达调度与前端界面
│   ├── server.py               # Flask 服务与 SSE 采集流
│   ├── accounts.py             # 对标账号库、分类管理、作品同步与分析队列
│   ├── analytics.py            # 历史快照增速与破圈黑马算法
│   ├── radar_scheduler.py      # 后台无人值守定时盯盘调度器
│   ├── local_asr.py            # 本地离线语音转写（SenseVoice + Silero VAD）
│   ├── commerce_ai.py          # AI 带货线索识别与上下文同音错字校对
│   ├── media_store.py          # 本地音视频留存目录管理与一键清理
│   ├── workspace.html / .css   # 桌面一体化工作台界面（深/浅双主题）
│   └── js/                     # 模块化前端逻辑（雷达、采集、体检等）
├── scripts/                    # 平台抓取、字幕解析与转写辅助脚本
├── tools/local-asr/            # 本地离线 ASR CLI 依赖声明
├── packaging/                  # PyInstaller 打包配置、Inno Setup 脚本与隐私审计工具
├── docs/images/                # README 展示截图
└── .github/workflows/          # GitHub Actions 持续集成与自动发版工作流
```

---

## 开源协议与免责声明

- 本项目基于 **[MIT License](LICENSE)** 开源；第三方依赖与组件许可说明见 [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md)。
- 本工具仅供创作者进行个人内容研究、学习与知识整理，请遵守各内容平台的使用条款与相关法律法规。

</details>
