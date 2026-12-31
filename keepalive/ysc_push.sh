#!/usr/bin/env bash
# 影视仓（包名 com.huawei.himovceie，6.2.19）远程推送仓库/线路 —— 纯 adb，无需手点网页
#
# 原理：
#   影视仓 App 进程内起了一个 NanoHTTPD（默认 9978，被占则 9979..9999），
#   网页 http://<盒子IP>:9978/ 上的「仓库/线路推送」按钮就是 POST /action：
#     do=pushStore & pushStore_name=<名称> & pushStore_url=<多仓地址>
#   服务把事件丢给「配置」弹窗（仓库列表那个界面）消费；该弹窗不在前台时事件会被丢弃
#   （接口仍返回 ok），所以本脚本会先用 uiautomator 找到并点开「配置」弹窗再推。
#
# 注意：URL 必须是盒子网络能直连的地址。实测该盒子 raw.githubusercontent.com:443 超时，
#      需用 gh-proxy / jsDelivr 等国内可达镜像。
#
# 用法：keepalive/ysc_push.sh <adb序列号> "<仓库名称>" "<仓库URL>" [远程端口]
#   例：keepalive/ysc_push.sh <盒子IP>:5555 "🎖️国产战争片┃自建仓" \
#         "https://gh-proxy.org/https://raw.githubusercontent.com/svenstar369/tvbox-cn-war-movies/refs/heads/main/urls.txt"
set -euo pipefail

DEV="${1:?用法: ysc_push.sh <device> <name> <url> [port]}"
NAME="${2:?缺少仓库名称}"
URL="${3:?缺少仓库URL}"
RPORT="${4:-9978}"
LPORT="${LPORT:-19978}"
PKG="com.huawei.himovceie"
ADB=(adb -s "$DEV")
TMPXML="$(mktemp -t ysc_ui).xml"
trap 'rm -f "$TMPXML"' EXIT

log() { printf '[ysc_push] %s\n' "$*" >&2; }
die() { printf '[ysc_push] 错误: %s\n' "$*" >&2; exit 1; }

# dump 界面到 $TMPXML；失败返回 1
ui_dump() {
  local out
  for _ in 1 2 3; do
    out="$("${ADB[@]}" shell "uiautomator dump /sdcard/ui.xml >/dev/null 2>&1; cat /sdcard/ui.xml" 2>/dev/null | tr -d '\r')" || true
    if [[ "$out" == *"<hierarchy"* ]]; then printf '%s' "$out" > "$TMPXML"; return 0; fi
    sleep 1
  done
  return 1
}

# 在 $TMPXML 中查找节点（python 解析，自动 html unescape）
#   用法: ui_query <text> [exact|contains]  -> 命中输出 "x y"，否则返回 1
ui_query() {
  python3 - "$TMPXML" "$1" "${2:-exact}" <<'PY'
import re,sys,html
p,needle,mode=sys.argv[1],html.unescape(sys.argv[2]),sys.argv[3]
xml=html.unescape(open(p,encoding='utf-8',errors='ignore').read())
for m in re.finditer(r'<node[^>]+>', xml):
    n=m.group(0)
    t=re.search(r'text="([^"]*)"',n)
    if not t: continue
    tt=html.unescape(t.group(1))
    ok = (tt==needle) if mode=='exact' else (needle in tt)
    if ok:
        b=re.search(r'bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"',n)
        if b:
            x1,y1,x2,y2=map(int,b.groups())
            print((x1+x2)//2,(y1+y2)//2); sys.exit(0)
sys.exit(1)
PY
}

xml_has() { python3 -c 'import sys,html; sys.exit(0 if html.unescape(sys.argv[2]) in html.unescape(open(sys.argv[1],encoding="utf-8",errors="ignore").read()) else 1)' "$TMPXML" "$1"; }

launch_home() {
  "${ADB[@]}" shell "am start -n $PKG/com.github.tvbox.osc.ui.activity.HomeActivity" >/dev/null 2>&1 || true
  sleep 2
  if ! ui_dump || ! ui_query "配置" >/dev/null; then
    "${ADB[@]}" shell "monkey -p $PKG -c android.intent.category.LAUNCHER 1" >/dev/null 2>&1 || true
    sleep 4
  fi
}

ensure_home() {
  local i xy
  launch_home
  for i in 1 2 3 4; do
    ui_dump || die "uiautomator dump 失败（盒子离线/锁屏？）"
    if xy="$(ui_query "配置")"; then return 0; fi
    "${ADB[@]}" shell input keyevent 4 >/dev/null 2>&1 || true
    sleep 1
  done
  die "找不到首页「配置」按钮，请确认影视仓在前台"
}

main() {
  "${ADB[@]}" get-state >/dev/null 2>&1 || die "设备未连接: $DEV"

  ensure_home

  # 打开「配置」弹窗（已打开则跳过）
  if ! xml_has "输入推送链接"; then
    local xy
    xy="$(ui_query "配置")" || die "没定位到「配置」按钮"
    log "点开「配置」弹窗 @ $xy"
    "${ADB[@]}" shell input tap $xy >/dev/null
    local ok=0
    for _ in 1 2 3 4 5 6; do
      sleep 1
      if ui_dump && xml_has "输入推送链接"; then ok=1; break; fi
    done
    [[ "$ok" == 1 ]] || die "「配置」弹窗未出现（未打开时推送会被丢弃）"
  fi

  # 确认推送端口在监听（App 启动即起，稍等）
  local hex listening=0
  hex="$(printf '%04X' "$RPORT")"
  for _ in 1 2 3 4 5; do
    if "${ADB[@]}" shell "cat /proc/net/tcp /proc/net/tcp6 2>/dev/null | grep -qi ':$hex '" 2>/dev/null; then listening=1; break; fi
    sleep 1
  done
  [[ "$listening" == 1 ]] || die "端口 $RPORT 未监听（影视仓 App 未运行？）"

  "${ADB[@]}" forward "tcp:$LPORT" "tcp:$RPORT" >/dev/null

  local resp
  resp="$(curl -sS -m 10 -X POST "http://127.0.0.1:$LPORT/action" \
    --data-urlencode "do=pushStore" \
    --data-urlencode "pushStore_name=$NAME" \
    --data-urlencode "pushStore_url=$URL")" || { "${ADB[@]}" forward --remove "tcp:$LPORT" >/dev/null 2>&1 || true; die "请求推送服务失败"; }
  "${ADB[@]}" forward --remove "tcp:$LPORT" >/dev/null 2>&1 || true
  [[ "$resp" == "ok" ]] || die "推送服务返回异常: $resp"

  # 验证：仓库列表滚到底查找名称
  sleep 1.5
  local found=0
  for _ in 1 2 3; do
    ui_dump || break
    if xml_has "$NAME"; then found=1; break; fi
    "${ADB[@]}" shell input swipe 1100 720 1100 320 250 >/dev/null 2>&1 || true
    sleep 1
  done

  if [[ "$found" == 1 ]]; then
    log "推送成功：仓库列表已出现「${NAME}」。在电视上点它即可加载该仓的线路。"
  else
    log "服务已返回 ok，但当前屏未看到「${NAME}」；退出重进「配置」弹窗再确认。"
  fi
}

main "$@"
