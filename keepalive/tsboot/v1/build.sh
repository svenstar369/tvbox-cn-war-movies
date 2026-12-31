#!/bin/bash
# 构建 tsboot 1.5（历史归档版）。
# 依赖：Android SDK（build-tools 36.0.0、platforms/android-37.0）、JDK 11+。
# 环境变量：
#   TS_KEYSTORE    签名库路径（默认同目录 tsboot.keystore，不入库）
#   TS_STORE_PASS  签名库口令（必填）
#   TS_KEY_PASS    密钥口令（必填）
#   TS_OUT         输出文件名（默认 tsboot.apk）
#   ANDROID_HOME / ANDROID_SDK_ROOT   Android SDK 路径（默认 ~/Library/Android/sdk）
set -euo pipefail
cd "$(dirname "$0")"

ANDROID_HOME="${ANDROID_HOME:-${ANDROID_SDK_ROOT:-$HOME/Library/Android/sdk}}"
BT="${BT:-$ANDROID_HOME/build-tools/36.0.0}"
PLATFORM_JAR="${PLATFORM_JAR:-$ANDROID_HOME/platforms/android-37.0/android.jar}"
KS="${TS_KEYSTORE:-tsboot.keystore}"
OUT="${TS_OUT:-tsboot.apk}"
: "${TS_STORE_PASS:?需要设置 TS_STORE_PASS（签名库口令）}"
: "${TS_KEY_PASS:?需要设置 TS_KEY_PASS（密钥口令）}"
[[ -f "$KS" ]] || { echo "找不到 keystore: $KS" >&2; exit 1; }
[[ -f "$PLATFORM_JAR" ]] || { echo "找不到 android.jar: $PLATFORM_JAR" >&2; exit 1; }

rm -rf build && mkdir -p build/classes
"$BT/aapt2" link -o build/base.apk -I "$PLATFORM_JAR" --manifest AndroidManifest.xml --java build/gen >/dev/null
javac -nowarn -source 11 -target 11 -encoding UTF-8 -classpath "$PLATFORM_JAR" -d build/classes src/com/svenstar/tsboot/*.java 2>&1 \
  | grep -v -E '警告|warning|系统模块|--release|注：|注:' || true
"$BT/d8" --lib "$PLATFORM_JAR" --min-api 26 --output build build/classes/com/svenstar/tsboot/*.class
(cd build && zip -q -j base.apk classes.dex)
"$BT/zipalign" -f 4 build/base.apk build/aligned.apk
"$BT/apksigner" sign --ks "$KS" --ks-pass env:TS_STORE_PASS --key-pass env:TS_KEY_PASS \
  --out "$OUT" build/aligned.apk
"$BT/apksigner" verify "$OUT"
ls -la "$OUT"
