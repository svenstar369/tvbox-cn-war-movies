#!/bin/bash
# 构建 tsboot 2.2：JVM 单元测试 → 编译 → 签名，若提供参考 APK 则校验证书一致。
# 依赖：Android SDK（build-tools 36.0.0、platforms/android-37.0）、JDK 11+。
# 环境变量：
#   TS_KEYSTORE    签名库路径（默认同目录 tsboot.keystore，不入库）
#   TS_STORE_PASS  签名库口令（必填）
#   TS_KEY_PASS    密钥口令（必填）
#   TS_OUT         输出文件名（默认 tsboot-2.2.apk）
#   TS_REF_APK     可选：已装设备的参考 APK（如 rollback-1.5.apk），校验签名证书一致
#   ANDROID_HOME / ANDROID_SDK_ROOT   Android SDK 路径（默认 ~/Library/Android/sdk）
set -euo pipefail
cd "$(dirname "$0")"

ANDROID_HOME="${ANDROID_HOME:-${ANDROID_SDK_ROOT:-$HOME/Library/Android/sdk}}"
export PATH="$ANDROID_HOME/build-tools/36.0.0:$PATH"
PLATFORM_JAR="${PLATFORM_JAR:-$ANDROID_HOME/platforms/android-37.0/android.jar}"
KS="${TS_KEYSTORE:-tsboot.keystore}"
OUT="${TS_OUT:-tsboot-2.2.apk}"
REF_APK="${TS_REF_APK:-}"
: "${TS_STORE_PASS:?需要设置 TS_STORE_PASS（签名库口令）}"
: "${TS_KEY_PASS:?需要设置 TS_KEY_PASS（密钥口令）}"
[[ -f "$KS" ]] || { echo "找不到 keystore: $KS" >&2; exit 1; }
[[ -f "$PLATFORM_JAR" ]] || { echo "找不到 android.jar: $PLATFORM_JAR" >&2; exit 1; }

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir "$tmp/classes"
javac --release 11 -encoding UTF-8 -cp "$PLATFORM_JAR" -d "$tmp/classes" src/com/svenstar/tsboot/*.java
javac --release 11 -cp "$tmp/classes" -d "$tmp" tests/AdbMonitorTest.java
java -cp "$tmp/classes:$tmp" com.svenstar.tsboot.AdbMonitorTest
aapt2 link -o "$tmp/base.apk" -I "$PLATFORM_JAR" --manifest AndroidManifest.xml
d8 --lib "$PLATFORM_JAR" --min-api 26 --output "$tmp" "$tmp"/classes/com/svenstar/tsboot/*.class
(cd "$tmp" && zip -q -j base.apk classes.dex)
zipalign -f 4 "$tmp/base.apk" "$tmp/aligned.apk"
apksigner sign --ks "$KS" --ks-pass env:TS_STORE_PASS --key-pass env:TS_KEY_PASS \
  --out "$tmp/signed.apk" "$tmp/aligned.apk"

if [[ -n "$REF_APK" ]]; then
  cert() { apksigner verify --print-certs "$1" | grep 'certificate SHA-256 digest:'; }
  old=$(cert "$REF_APK")
  new=$(cert "$tmp/signed.apk")
  [[ -n "$old" && "$old" == "$new" ]] || { echo "签名证书与参考 APK 不一致，拒绝输出（系统不允许覆盖安装）" >&2; exit 1; }
fi

mv "$tmp/signed.apk" "$OUT"
shasum -a 256 "$OUT"
