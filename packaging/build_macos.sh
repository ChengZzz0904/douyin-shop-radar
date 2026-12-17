#!/bin/bash
# Run inside the Python environment containing requirements-desktop.txt.
set -euo pipefail
cd "$(dirname "$0")/.."
[[ $(uname -s) == Darwin ]] || { echo '需要在 macOS 上构建' >&2; exit 1; }
arch=$(python -c 'import platform, playwright, webview, PyInstaller, cryptography; print(platform.machine())')
version="${VIDEOHOT_VERSION:-$(python -c 'import sys; sys.path.insert(0, "webapp"); from app_meta import APP_VERSION; print(APP_VERSION)')}"
export VIDEOHOT_VERSION="$version"
export MACOSX_DEPLOYMENT_TARGET=14.0
case "$arch" in
    arm64) cpu=arm64; sherpa=1.13.2 ;;
    x86_64) cpu=x64; sherpa=1.12.33 ;;
    *) echo "不支持的 Python 架构 $arch" >&2; exit 1 ;;
esac
python packaging/audit_clean.py
stage="$PWD/build/macos/$arch"
cache="$PWD/build/macos/cache"
rt="$stage/runtime"
mkdir -p "$cache" "$rt/ffmpeg" "$rt/models" "$rt/local-asr"
fetch() {
    local dest="$cache/${1##*/}"
    if [[ ! -f "$dest" ]]; then
        curl --fail --silent --show-error --location --retry 3 "$1" -o "$stage/${1##*/}.part"
        mv "$stage/${1##*/}.part" "$dest"
    fi
    printf '%s  %s\n' "$2" "$dest" | shasum -a 256 --check
}
ff=https://github.com/eugeneware/ffmpeg-static/releases/download/b6.1.1
if [[ $cpu == arm64 ]]; then
    fetch "$ff/ffmpeg-darwin-arm64.gz" 8923876afa8db5585022d7860ec7e589af192f441c56793971276d450ed3bbfa
    fetch "$ff/ffprobe-darwin-arm64.gz" d986a8ec7b030899fe66a8a288ed809a3543338705a3ce178cfb85869c5d80be
    fetch "$ff/darwin-arm64.LICENSE" cb48bf09a11f5fb576cddb0431c8f5ed0a60157a9ec942adffc13907cbe083f2
else
    fetch "$ff/ffmpeg-darwin-x64.gz" 929b375c1182d956c51f7ac25e0b2b0411fb01f6f407aa15c9758efeb4242106
    fetch "$ff/ffprobe-darwin-x64.gz" d4da574d6e2e197bd259b47d69cf262df9e312af24ad960444f6d806d3d4c186
    fetch "$ff/darwin-x64.LICENSE" 2e1d16c72fd74e12063776371da757322f8b77589386532f4fd8634bde7de1af
fi
cp "$cache/darwin-$cpu.LICENSE" "$rt/ffmpeg/LICENSE"
for tool in ffmpeg ffprobe; do
    gzip -dc "$cache/$tool-darwin-$cpu.gz" > "$rt/ffmpeg/$tool"
    chmod 755 "$rt/ffmpeg/$tool"
done
asr=https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models
sv=sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2024-07-17
fetch "$asr/$sv.tar.bz2" 7d1efa2138a65b0b488df37f8b89e3d91a60676e416f515b952358d83dfd347e
fetch "$asr/silero_vad.onnx" 9e2449e1087496d8d4caba907f23e0bd3f78d91fa552479bb9c23ac09cbb1fd6
cp "$cache/silero_vad.onnx" "$rt/models/"
tar -xf "$cache/$sv.tar.bz2" -C "$rt/models" "$sv"/{model.int8.onnx,tokens.txt,README.md,LICENSE}
cp tools/local-asr/package{,-lock}.json "$rt/local-asr/"
(
    cd "$rt/local-asr"
    # Run npm with the bundled Node so its CPU matches the selected Python, even under Rosetta.
    node_headers=$(node -p "require('node:path').resolve(process.execPath, '../../include/node')")
    driver=$(python -c 'from pathlib import Path; import playwright; print(Path(playwright.__file__).parent / "driver")')
    export PATH="$driver:$PATH"
    "$driver/node" -e "require('node:assert/strict').equal(process.arch, '$cpu')"
    npm pkg set "dependencies.sherpa-onnx-node=$sherpa" "dependencies.sherpa-onnx-darwin-$cpu=$sherpa"
    npm install --package-lock-only --ignore-scripts --no-fund --no-audit --registry=https://registry.npmjs.org --replace-registry-host=always
    npm ci --ignore-scripts --no-bin-links --no-fund --no-audit --omit=dev --registry=https://registry.npmjs.org --replace-registry-host=always
    if [[ $cpu == x64 ]]; then
        # The Intel addon targets 15.0. Rebuild it from the matching source against the 13.4-compatible runtime.
        fetch "https://codeload.github.com/k2-fsa/sherpa-onnx/tar.gz/refs/tags/v$sherpa" 24623eab26496d2b759760a9a7488d0d5ae19b4dd8021b660d04fd6a07f003ad
        fetch https://registry.npmjs.org/node-addon-api/-/node-addon-api-8.5.0.tgz d12f07c8162283b6213551855f1da8dac162331374629830b5e640f130f07910
        tar -xf "$cache/v$sherpa" -C "$stage" "sherpa-onnx-$sherpa"/{scripts/node-addon-api/src,sherpa-onnx/c-api,harmony-os/SherpaOnnxHar/sherpa_onnx/src/main/cpp}
        tar -xf "$cache/node-addon-api-8.5.0.tgz" -C "$stage"
        src="$stage/sherpa-onnx-$sherpa"
        lib="$PWD/node_modules/sherpa-onnx-darwin-x64"
        xcrun clang++ -arch x86_64 -mmacosx-version-min="$MACOSX_DEPLOYMENT_TARGET" -std=c++17 -O2 \
            -bundle -undefined dynamic_lookup -Wl,-rpath,@loader_path -I"$node_headers" -I"$stage/package" -I"$src" \
            "$src"/scripts/node-addon-api/src/*.cc -L"$lib" -lsherpa-onnx-c-api -lonnxruntime -o "$lib/sherpa-onnx.node"
        cp "$stage/package/LICENSE.md" "$lib/node-addon-api-LICENSE.md"
    fi
    node -e "require('node:assert/strict').equal(require('sherpa-onnx-node').version, '$sherpa')"
)
PYTHONPATH=packaging python -c 'import sys; from make_icon import render_icon; render_icon(1024).save(sys.argv[1])' "$stage/VideoHot.icns"
python -m PyInstaller -y --workpath "$stage/pyinstaller" --distpath "dist/$arch" packaging/videohot.spec
app="dist/$arch/VideoHot.app"
python packaging/check_macos.py "$app" "$arch"
codesign --verify --deep --strict --verbose "$app"
VCA_DATA_DIR="$stage/smoke" "$app/Contents/MacOS/VideoHot" --yt-dlp-worker --version
# Verify macOS Channels helper bridge assets are bundled inside the app
fw="$app/Contents/Frameworks"
test -f "$fw/webapp/wx_helper_assets/api_client.js"
test -f "$fw/webapp/wx_helper_assets/core.js"
# The model's reference recording stays outside the app. Exercise VAD (>25 s)
# with the actual packaged Node, native addon, model and FFmpeg.
tar -xOf "$cache/$sv.tar.bz2" "$sv/test_wavs/zh.wav" > "$stage/zh.wav"
"$fw/runtime/ffmpeg/ffmpeg" -y -v error -stream_loop 6 -i "$stage/zh.wav" -af apad=pad_dur=1 -ar 16000 -ac 1 "$stage/long.wav"
python -c 'import json,sys; print(json.dumps({"id":1,"wav":sys.argv[1]}))' "$stage/long.wav" | \
    VCA_ASR_MODELS_DIR="$PWD/$fw/runtime/models" VCA_LOCAL_ASR_DIR="$PWD/$fw/runtime/local-asr" \
    "$fw/playwright/driver/node" "$fw/webapp/asr_daemon.mjs" | python -c '
import json, sys
result = json.loads(sys.stdin.readlines()[-1])
if result.get("segments") != 7 or result["text"].count("开放时间") != 7:
    sys.exit(f"离线转写检查失败 {result}")
print("离线转写检查通过，7 段样音均正确识别句首")'
mkdir -p release
zip_out="release/VideoHot-v${version}-macos-${arch}.zip"
rm -f "$zip_out"
ditto -c -k --keepParent "$app" "$zip_out"
dmg=$(mktemp -d "$stage/dmg.XXXXXXXX")
trap 'rm -rf "$dmg"' EXIT
ln -s /Applications "$dmg/Applications"
ditto "$app" "$dmg/VideoHot.app"
image="release/VideoHot-v${version}-macos-${arch}.dmg"
rm -f "$image"
for attempt in 1 2 3; do
    if hdiutil create -ov -format UDZO -volname VideoHot -srcfolder "$dmg" "$image"; then
        break
    fi
    [[ $attempt -lt 3 ]] || exit 1
    sleep 3
done
hdiutil verify "$image"
shasum -a 256 "$zip_out" "$image"
