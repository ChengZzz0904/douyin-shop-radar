#!/bin/bash
# 从 GitHub Actions 下「抖店对标雷达 Windows 安装包」产物，并核对 sha256 和打包机一致。
# 为什么不用 gh run download：800MB 的产物下到一半常报 unexpected EOF，又不能续传。
# 12-18 实测这台机器单条连接会被限到 17–185KB/s，新开的连接各有几百 KB/s，所以分段并发：
# 每段每一轮都重新取一次签名下载地址（几分钟就过期），按段续传，最后拼起来、测压缩包、对 sha256。
#
# 用法：bash packaging/fetch_windows_artifact.sh <运行号 run-id> <输出目录>    并发段数：PARALLEL=6（默认）
# 登录用 gh 自己的登录状态（gh auth token），不打印。中途断了重跑同一条命令，已下的部分都留着。
set -euo pipefail
run=${1:?用法：fetch_windows_artifact.sh <run-id> <输出目录>}
out=${2:?用法：fetch_windows_artifact.sh <run-id> <输出目录>}
repo=${REPO:-ChengZzz0904/douyin-shop-radar-build}
n=${PARALLEL:-6}
mkdir -p "$out"
aid=$(gh api "repos/$repo/actions/runs/$run/artifacts" --jq '.artifacts[0].id')
zip="$out/.artifact-$run.zip"
parts="$out/.artifact-$run.parts"
mkdir -p "$parts"

signed_url() {
    curl -sS -o /dev/null -w '%{redirect_url}' \
        -H "Authorization: Bearer $(gh auth token)" -H 'Accept: application/vnd.github+json' \
        "https://api.github.com/repos/$repo/actions/artifacts/$aid/zip"
}

# 总大小：问一个字节，从 Content-Range 里读
total=$(curl -sS -r 0-0 -D - -o /dev/null "$(signed_url)" | tr -d '\r' | awk -F/ 'tolower($0) ~ /^content-range:/ {print $NF}')
[[ "$total" =~ ^[0-9]+$ ]] || { echo "读不到产物大小" >&2; exit 1; }
echo "产物 ${aid}：$((total / 1048576)) MB，分 ${n} 段并发 → $zip"

# 以前单线程下过的开头部分（从 0 开始连续）当第 0 块留着
head_file="$parts/head"
if [[ -f "$zip" && ! -f "$head_file" ]]; then mv "$zip" "$head_file"; fi
have=$(stat -f%z "$head_file" 2>/dev/null || echo 0)
step=$(( (total - have + n - 1) / n ))

fetch_segment() {  # 起点 终点 文件：断了就重新取地址、从已下的位置接着下
    local s=$1 e=$2 f=$3 got
    for _ in $(seq 1 80); do
        got=$(stat -f%z "$f" 2>/dev/null || echo 0)
        [[ $got -ge $((e - s + 1)) ]] && return 0
        curl -sS --fail --max-time 300 -r "$((s + got))-$e" "$(signed_url)" >> "$f" || sleep 2
    done
    return 1
}

pids=()
files=()
[[ -f "$head_file" ]] && files+=("$head_file")
for i in $(seq 0 $((n - 1))); do
    s=$((have + i * step)); e=$((s + step - 1))
    [[ $s -ge $total ]] && break
    [[ $e -ge $((total - 1)) ]] && e=$((total - 1))
    files+=("$parts/seg.$i")
    fetch_segment "$s" "$e" "$parts/seg.$i" &
    pids+=($!)
done
for p in "${pids[@]}"; do wait "$p" || { echo "有一段没下完，重跑同一条命令接着下" >&2; exit 1; }; done

cat "${files[@]}" > "$zip"
[[ $(stat -f%z "$zip") -eq $total ]] || { echo "拼起来大小不对" >&2; exit 1; }
unzip -tq "$zip" >/dev/null || { echo "压缩包校验没过，删掉 $parts 重下" >&2; exit 1; }
unzip -oq "$zip" -d "$out"
rm -rf "$zip" "$parts"
cd "$out"
# windows.sha256 是打包机上算的；这里逐个文件重算对一遍
sed -i '' -e $'1s/^\xEF\xBB\xBF//' -e $'s/\r$//' windows.sha256   # 打包机是 Windows：去掉 BOM 和行尾回车
shasum -a 256 -c windows.sha256
ls -l "$out"
