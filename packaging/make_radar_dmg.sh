#!/bin/bash
# 抖店对标雷达 · Mac 出包：上游 build_macos.sh 出 VideoHot.app → 改名「抖店对标雷达.app」
# → 和「应用程序」快捷方式、怎么用.txt 一起打成 dmg。出完必须跑 accept_macos_dmg.sh 验收。
#
# 用法（仓库根目录；.venv 里装好 requirements-desktop.txt；重活要套闸）：
#   PATH="$PWD/.venv/bin:$PATH" zsh ~/Claude/工作流库/_共用工具/轻负载/重活 bash packaging/make_radar_dmg.sh [输出目录]
# 输出目录默认 ~/Downloads/抖店对标雷达。峰值占盘约 3G；build/、dist/、release/ 出完可删（能重建）。
set -euo pipefail
cd "$(dirname "$0")/.."
out=${1:-$HOME/Downloads/抖店对标雷达}
bash packaging/build_macos.sh
arch=$(python -c 'import platform; print(platform.machine())')
version=$(python -c 'import sys; sys.path.insert(0, "webapp"); from app_meta import APP_VERSION; print(APP_VERSION)')
stage=$(mktemp -d "${TMPDIR:-/tmp}/radar-dmg.XXXXXX")
trap 'rm -rf "$stage"' EXIT
ditto "dist/$arch/VideoHot.app" "$stage/抖店对标雷达.app"
ln -s /Applications "$stage/应用程序"
cp 抖店对标雷达-怎么用-Mac.txt "$stage/怎么用.txt"
mkdir -p "$out"
image="$out/抖店对标雷达-v${version}-macos-${arch}.dmg"
rm -f "$image"
for attempt in 1 2 3; do
    if hdiutil create -ov -format UDZO -volname 抖店对标雷达 -srcfolder "$stage" "$image"; then
        break
    fi
    [[ $attempt -lt 3 ]] || exit 1
    sleep 3
done
hdiutil verify "$image"
codesign --verify --deep --strict "$stage/抖店对标雷达.app"
shasum -a 256 "$image"
echo "下一步必须验收：bash packaging/accept_macos_dmg.sh \"$image\""
