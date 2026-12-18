#!/bin/bash
# 从 GitHub Actions 下「抖店对标雷达 Windows 安装包」产物，并核对 sha256 和打包机一致。
# 为什么不用 gh run download：800MB 的产物下到一半常报 unexpected EOF，又不能续传。
# 这里每一轮重新取一次签名下载地址（几分钟就过期），用 curl -C - 断点续传。
#
# 用法：bash packaging/fetch_windows_artifact.sh <运行号 run-id> <输出目录>
# 登录用 gh 自己的登录状态（gh auth token），不打印。
set -euo pipefail
run=${1:?用法：fetch_windows_artifact.sh <run-id> <输出目录>}
out=${2:?用法：fetch_windows_artifact.sh <run-id> <输出目录>}
repo=${REPO:-ChengZzz0904/douyin-shop-radar-build}
mkdir -p "$out"
read -r aid size < <(gh api "repos/$repo/actions/runs/$run/artifacts" --jq '.artifacts[0] | "\(.id) \(.size_in_bytes)"')
zip="$out/.artifact-$run.zip"
echo "产物 $aid，约 $((size / 1048576)) MB → $zip"
done=0
for attempt in $(seq 1 40); do
    if [[ -f "$zip" ]] && unzip -tq "$zip" >/dev/null 2>&1; then done=1; break; fi
    url=$(curl -sS -o /dev/null -w '%{redirect_url}' \
        -H "Authorization: Bearer $(gh auth token)" -H 'Accept: application/vnd.github+json' \
        "https://api.github.com/repos/$repo/actions/artifacts/$aid/zip")
    if [[ -z "$url" ]]; then echo "第 $attempt 轮没拿到下载地址，5 秒后再试" >&2; sleep 5; continue; fi
    if curl -sS --fail -C - --retry 2 --max-time 1200 -o "$zip" "$url"; then
        if unzip -tq "$zip" >/dev/null 2>&1; then done=1; break; fi
        echo "第 $attempt 轮下完但压缩包不完整，从头再下" >&2
        rm -f "$zip"
    else
        echo "第 $attempt 轮断了，已下 $(( $(stat -f%z "$zip" 2>/dev/null || echo 0) / 1048576 )) MB，续传" >&2
    fi
    sleep 2
done
[[ $done == 1 ]] || { echo "下载失败" >&2; exit 1; }
unzip -oq "$zip" -d "$out"
rm -f "$zip"
cd "$out"
# windows.sha256 是打包机上算的；这里逐个文件重算对一遍
sed -i '' -e $'1s/^\xEF\xBB\xBF//' -e $'s/\r$//' windows.sha256   # 打包机是 Windows：去掉 BOM 和行尾回车
shasum -a 256 -c windows.sha256
ls -l "$out"
