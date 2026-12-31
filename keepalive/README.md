# keepalive —— 盒子运维工具（脱敏源码）

本目录是家里电视盒子长期运维用的工具源码，公开入库，**不含任何密钥、APK 或真实设备地址**：

| 路径 | 作用 |
|---|---|
| `tsboot/v2/` | Android 保活应用 **tsboot 2.2**：开机自动拉起 Tailscale、VPN 监测、ADB 端口自愈、创维白名单签名自愈 |
| `tsboot/v1/` | tsboot 1.5 历史归档（仅当贝 B2S 初代） |
| `ysc_push.sh` | 影视仓（`com.huawei.himovceie` 6.2.19）仓库/线路远程推送：adb 打开「配置」弹窗 → 转发 9978 端口 → POST `/action` |

## 约定（重要）

- **keystore / APK / idsig 一律不入库**：`*.keystore`、`*.apk`、`*.idsig`、`build/` 已在 `.gitignore`。
  签名库自行生成并长期复用（同一包名换签名会导致系统拒绝覆盖安装）。
- **真实 tailnet IP、内网地址不写进仓库**：源码/脚本里的地址都留占位符或从环境变量读取：
  - `tsboot/v2/src/.../KeeperService.java`：`OWN_VPN_IP_DANGBEI` / `OWN_VPN_IP_TENCENT`（留空则跳过 VPN 复查）
  - `tsboot/v2/verify.py`：`TSBOOT_DEVICES="name=100.x.x.x,..."`
  - `ysc_push.sh`：命令行传入 `<设备IP>:5555`
- 部署到新机器（如 WSL）时：`git clone` 本仓 → 按各子目录 README 安装依赖（Node 22 / Python 3 /
  adb / Android SDK）→ 把 keystore 单独拷到机器上并用环境变量传入。
