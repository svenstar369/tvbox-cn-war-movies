"""Read-only checks via Tailscale. Reboot only with an explicit --reboot argument.

设备清单从环境变量读取（公开仓库不写真实地址）：
    export TSBOOT_DEVICES="dangbei=100.x.x.x,tencent=100.y.y.y"
    python3 verify.py
    python3 verify.py --reboot dangbei
"""
import os, subprocess as sp, sys, time

def load_devices():
    raw = os.environ.get("TSBOOT_DEVICES", "").strip()
    devices = {}
    for item in raw.split(","):
        item = item.strip()
        if not item:
            continue
        name, _, ip = item.partition("=")
        if not ip:
            name, ip = item, item
        devices[name.strip()] = ip.strip()
    if not devices:
        raise SystemExit('请先设置 TSBOOT_DEVICES，例如 export TSBOOT_DEVICES="box1=100.x.x.x,box2=100.y.y.y"')
    return devices
def adb(*args):
    try:
        r=sp.run(["adb",*args],capture_output=True,text=True,timeout=7)
        return r.stdout.strip() if not r.returncode else ""
    except sp.TimeoutExpired:
        return ""
def verify(ip,reboot=False):
    serial=ip+":5555"
    def shell(cmd): return adb("-s",serial,"shell",cmd)
    adb("connect",serial)
    boot="cat /proc/sys/kernel/random/boot_id"
    before=shell(boot)
    if not before: raise SystemExit(ip+" 初始 ADB 不通，请检查登录、网络及授权")
    start=time.monotonic()
    if reboot:
        sp.run(["adb","-s",serial,"reboot"],check=True,timeout=12)
        adb("disconnect",serial)
        time.sleep(12)
    ready=None
    while time.monotonic()-start<180:
        adb("connect",serial)
        after=shell(boot)
        if after and (not reboot or after!=before) and shell("getprop sys.boot_completed")=="1":
            if ready is None:
                ready=round(time.monotonic()-start,1)
                print(ip,"已通过 Tailscale 执行 shell，耗时",ready,"秒",flush=True)
            result=shell("getprop init.svc.adbd; getprop persist.adb.tcp.port; dumpsys package com.svenstar.tsboot | grep versionName; for p in com.svenstar.tsboot com.tailscale.ipn; do dumpsys activity services $p | grep -c isForeground=true; done")
            if result.startswith("running\n5555") and result.endswith("1\n1"):
                print(ip,result.replace("\n"," "), "两项前台服务已启动",flush=True)
                return
        if not reboot: break
        time.sleep(3)
    raise SystemExit(ip+" 未通过，请检查两项服务或 ADB 状态")
if __name__=="__main__":
    devices=load_devices()
    if len(sys.argv)==1:
        failed = False
        for ip in devices.values():
            try:
                verify(ip)
            except SystemExit as exc:
                failed = True
                print(exc, file=sys.stderr)
        if failed:
            sys.exit(1)
    elif len(sys.argv)==3 and sys.argv[1]=="--reboot": verify(devices[sys.argv[2]],True)
    else: raise SystemExit("用法: verify.py [--reboot <设备名>]（设备名见 TSBOOT_DEVICES）")
