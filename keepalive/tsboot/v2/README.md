# tsboot v2（Tailscale 自启保活，2.x）

面向创维/当贝/腾讯系的 Android TV 盒子，让 Tailscale 在开机后自动连上，并在
ROM 还原白名单、关闭 ADB 调试、Tailscale 被停掉等情况下自愈。

- 当贝 B2S 使用 2.0 基线；腾讯 Q601F 使用 2.1+（2.0 在腾讯上被固件强杀：缺
  `android:process="com.skyworth.tsboot"` 与创维白名单自愈）。
- 1.5 原版归档在 `../v1/`。本项目只签发源码与构建脚本，**keystore 与 APK 不入库**
  （见仓库根 `.gitignore`）。

## 组成与机制

| 文件 | 作用 |
|---|---|
| `BootReceiver` | 开机 / 覆盖安装后注册 15 分钟周期 Job，并拉起 `KeeperService` |
| `KeeperService` | 前台服务：VPN 监测、ADB 端口自愈、白名单自愈（每 20 秒）、启动 45 秒后的 VPN 复查 |
| `VpnMonitor` | 每 20 秒检查是否存在任意 VPN 网络；网络恢复后 10 秒复查；无 VPN 时限频（60 秒）向 Tailscale 广播 `CONNECT_VPN` |
| `AdbMonitor` | 只探测 `127.0.0.1:5555`；连续 3 次失败才建议恢复，30 分钟冷却、每开机最多 3 次 |
| `WhitelistHealer` | 每 20 秒把 `com.tailscale.ipn` 补回 `enable_running_backgroud_components` / `enable_auto_launch_components` 并重算 `com.forestdata.box3` / `setup3` 签名（需 `pm grant WRITE_SECURE_SETTINGS`）；同时处理 `com.skyworthdigital.startupwhitelist` 与 `backgroundwhitelist` |
| `EventLog` | Logcat(tag=TsBoot) + 应用私有目录按日滚动日志（保留 7 天、单日 128 KiB） |

要点：

- 进程名固定为 `com.skyworth.tsboot`（命中创维已签名白名单前缀）。
- 初次 ADB 探测在服务启动 60 秒后，随后每分钟检查本机 TCP 5555；连续失败三次才评估恢复。
- `recover()` 不要求本次服务期间先观察到 `adb_enabled=1`（ROM 升级 / 开发者选项重置后可能开机即为 0），
  直接用 `BOOT_COUNT` 预算 + 冷却限制写入开关。
- 每次开机最多写 3 次 `adb_enabled=1`，间隔 ≥ 30 分钟；只单向开，不会关。
- VPN 已存在 ≠ Tailscale 已登录或远端可用；`confirmVpn` 只对本机 tailnet 地址补发一次连接请求，
  地址不匹配自动跳过（普通监测不受影响）。
- `confirmVpn` 的目标 IP 在 `KeeperService.java` 的 `OWN_VPN_IP_DANGBEI` / `OWN_VPN_IP_TENCENT`
  中留空，构建前填入本机 tailnet 地址（`100.x.x.x`）；留空即跳过该复查。

## 构建

依赖 Android SDK（`build-tools/36.0.0`、`platforms/android-37.0`）与 JDK 11+。

```sh
export TS_KEYSTORE=/path/to/tsboot.keystore      # 不入库，自行保管
export TS_STORE_PASS='***'
export TS_KEY_PASS='***'
cd v2 && ./build.sh
```

- 脚本会先跑 `tests/AdbMonitorTest.java`（JVM 单元测试），再编译、签名，输出 `tsboot-2.2.apk`。
- `TS_REF_APK=/path/to/rollback-1.5.apk ./build.sh`：额外校验新 APK 与设备上已装版本的证书一致
  （证书不一致系统会拒绝覆盖安装，必须先确认）。
- 首次生成签名库（之后一直复用，**不要换**）：
  ```sh
  keytool -genkeypair -keystore tsboot.keystore -alias tsboot \
    -keyalg RSA -keysize 2048 -validity 10000 -storepass "$TS_STORE_PASS" -keypass "$TS_KEY_PASS"
  ```
- Android 正式系统可能拒绝降级，不要远程卸载唯一的守护应用。

## 验收 / 运维

设备清单不写在仓库里，用环境变量传入（映射 `名字=tailnet IP`）：

```sh
export TSBOOT_DEVICES="dangbei=100.x.x.x,tencent=100.y.y.y"
python3 verify.py                  # 只读检查：ADB 经 Tailscale 可达、boot 完成、5555、两个前台服务
python3 verify.py --reboot dangbei # 显式重启验收（确认没有人在看电视时再用）
```

脚本核对新的 boot ID 并限时检查，最多等 180 秒，默认不会重启。设备离线时请家人
在盒子系统菜单里选择重启，等待约三分钟再查（电视待机不等于盒子重启）。

查看最近运行记录（最多 4 KiB）：

```sh
adb -s <盒子IP>:5555 shell dumpsys activity service com.svenstar.tsboot/.KeeperService
```

## 实测量级（腾讯 Q601F）

- 重启 ~34 秒上线；云端还原白名单后 ~8 秒自愈。
- `adb_enabled=0` 后约 70 秒写回 1；force-stop Tailscale 后 ~15 秒恢复 tun1。
- 开机 5 分钟仍在线。

## 限制

有 VPN 不代表 Tailscale 已登录或远程可用。无法处理：开机时调试开关即为 0 且开发者选项被重置、
`persist.adb.tcp.port` 丢失、ADB 授权失效、其他 VPN 占用、网络访问策略阻断。
