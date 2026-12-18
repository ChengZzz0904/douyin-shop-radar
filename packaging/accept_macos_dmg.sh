#!/bin/bash
# 出包验收（Mac）：按客户的打开方式跑一遍——挂载 dmg → 用 open 打开（等同双击，工作目录是 /）
# → 贴真分享链接调「识别名称」，必须认出账号名。退出码 0 = 通过。
#
# 12-18 教训：从终端直接跑二进制、或者先 cd 到可写目录再跑，都测不出「双击打开时工作目录是 / 不可写」
# 这类坑（f2 一导入就往 ./logs 写，抛 OSError，被说成「检查 Cookie」）。所以验收只认这条路。
#
# 用法：bash packaging/accept_macos_dmg.sh <dmg 路径> [抖音分享链接]
# - 不碰正在用的那份：临时数据目录 + 独立端口（默认 7840，可用 ACCEPT_PORT 改）；
#   只关自己开的那个进程（按端口找 PID），绝不按应用名退出（正式版和验收版是同一个应用名）。
# - 识别名称要登录：从这台电脑正式版的数据库只读转存登录信息到临时目录，不打印；跑完连同临时目录一起删。
# - 要给窗口截图就加 KEEP_OPEN=1：脚本跑完不关软件，打印 PID 和收尾命令，截完图自己执行。
set -euo pipefail
dmg=${1:?用法：accept_macos_dmg.sh <dmg 路径> [抖音分享链接]}
link=${2:-https://v.douyin.com/ltYVXpRHNMM/}
port=${ACCEPT_PORT:-7840}
src_db="$HOME/Library/Application Support/VideoHot/accounts.sqlite3"
work=$(mktemp -d "${TMPDIR:-/tmp}/radar-accept.XXXXXX")
data="$work/data"
mkdir -p "$data"
mnt=""
pid=""

cleanup() {
    if [[ "${KEEP_OPEN:-0}" == 1 && -n "$pid" ]]; then
        echo "软件没关（KEEP_OPEN=1）。截完图执行：kill $pid; hdiutil detach \"$mnt\"; rm -rf \"$work\"（临时目录里有登录信息副本，一定要删）"
        return
    fi
    if [[ -n "$pid" ]]; then
        kill "$pid" 2>/dev/null || true
        for _ in $(seq 20); do kill -0 "$pid" 2>/dev/null || break; sleep 0.5; done
        kill -9 "$pid" 2>/dev/null || true
    fi
    [[ -n "$mnt" ]] && hdiutil detach -quiet "$mnt" 2>/dev/null || true
    rm -rf "$work"
}
trap cleanup EXIT

if lsof -nP -iTCP:"$port" -sTCP:LISTEN >/dev/null 2>&1; then
    echo "端口 $port 已被占用，换一个：ACCEPT_PORT=7850 bash $0 ..." >&2
    exit 2
fi
[[ -f "$src_db" ]] || { echo "这台电脑的正式版还没扫码登录过抖音：先在正式版里扫码一次再验收" >&2; exit 1; }

mnt=$(hdiutil attach -nobrowse -readonly -noautoopen "$dmg" | awk -F'\t' '/\/Volumes\//{print $NF}' | tail -1)
app=$(find "$mnt" -maxdepth 1 -name '*.app' | head -1)
[[ -d "$app" ]] || { echo "dmg 里没找到 .app" >&2; exit 1; }
echo "挂载：$mnt"
echo "打开：open -n \"$app\"（等同双击；-n 是因为正式版可能开着，同名应用不加 -n 只会切到那一份）"
open -n --env VCA_DATA_DIR="$data" --env VCA_PORT="$port" "$app"

for _ in $(seq 120); do
    pid=$(lsof -nP -iTCP:"$port" -sTCP:LISTEN -t 2>/dev/null | head -1 || true)
    if [[ -n "$pid" ]] && curl -fsS -m 2 "http://127.0.0.1:$port/api/app/info" >/dev/null 2>&1; then
        break
    fi
    sleep 1
done
[[ -n "$pid" ]] || { echo "验收不通过：软件 120 秒没起来" >&2; exit 1; }
exe=$(ps -o comm= -p "$pid")
cwd=$(lsof -a -p "$pid" -d cwd -Fn 2>/dev/null | sed -n 's/^n//p' | head -1)
version=$(curl -fsS -m 5 "http://127.0.0.1:$port/api/app/info" | python3 -I -c 'import json,sys; print(json.load(sys.stdin).get("version"))')
echo "进程 ${pid}：$exe"
echo "版本 v${version}，端口 ${port}，工作目录：$cwd"
[[ "$exe" == "$mnt"/* ]] || { echo "验收不通过：起来的不是 dmg 里这一份" >&2; exit 1; }
[[ "$cwd" == "/" ]] || echo "注意：工作目录不是 /，和客户双击打开不一样，这次结果不算数" >&2

python3 -I - "$src_db" "$port" "$work" <<'PY'
import json, os, shutil, sqlite3, sys, urllib.request
src, port, work = sys.argv[1], sys.argv[2], sys.argv[3]
try:  # 只读打开，不碰正式版的库
    con = sqlite3.connect(f'file:{src}?mode=ro', uri=True)
    row = con.execute("SELECT value FROM settings WHERE key='douyin_cookie'").fetchone()
except sqlite3.OperationalError:  # 有的系统 SQLite（macOS 自带 3.51）只读 URI 打不开：读一份副本，副本在临时目录，跑完一起删
    copy = os.path.join(work, 'source-copy.sqlite3')
    shutil.copyfile(src, copy)
    con = sqlite3.connect(copy)
    row = con.execute("SELECT value FROM settings WHERE key='douyin_cookie'").fetchone()
con.close()
if not row or not row[0]:
    sys.exit('这台电脑的正式版还没扫码登录过抖音：先在正式版里扫码一次再验收')
req = urllib.request.Request(f'http://127.0.0.1:{port}/api/library/settings',
                             data=json.dumps({'douyin_cookie': row[0]}).encode(),
                             headers={'Content-Type': 'application/json'})
urllib.request.urlopen(req, timeout=10).read()
print('登录信息已转存到临时数据目录（未打印）')
PY

python3 -I - "$port" "$link" <<'PY'
import json, sys, time, urllib.error, urllib.request
port, link = sys.argv[1], sys.argv[2]
start = time.time()
req = urllib.request.Request(f'http://127.0.0.1:{port}/api/library/douyin/resolve',
                             data=json.dumps({'url': link}).encode(),
                             headers={'Content-Type': 'application/json'})
try:
    d = json.loads(urllib.request.urlopen(req, timeout=120).read())
except urllib.error.HTTPError as exc:
    d = json.loads(exc.read() or b'{}')
    sys.exit(f"验收不通过（{time.time() - start:.1f}s）：[{d.get('error_code', '')}] {d.get('error')}")
if not d.get('name'):
    sys.exit(f'验收不通过：没认出账号名 {d}')
extra = (f" · {d['aweme_count']} 条作品" if d.get('aweme_count') is not None else '') + (f" · {d['note']}" if d.get('note') else '')
print(f"验收通过（{time.time() - start:.1f}s）：{link} → 识别名称「{d['name']}」{extra}")
PY
