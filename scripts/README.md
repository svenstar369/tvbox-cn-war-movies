# scripts/ — 数据管线脚本

零第三方依赖（Python 3 标准库 + 系统 `curl`）。默认把中间产物放 `/tmp/tvbox-pipeline` 或 `/tmp`，产物写入仓库。

## 正常顺序（从零开始）

```bash
# 1) 抓片单（约 3~4 分钟）→ war-movies.json / war-tv.json（并同步 api/）
python3 scripts/fetch_douban.py movie
python3 scripts/fetch_douban.py tv

# 2) 找采集源（可选，源列表没变就不用跑）
python3 scripts/harvest_sources.py --out-dir /tmp/tvbox-pipeline
python3 scripts/probe_sources.py  --dir /tmp/tvbox-pipeline

# 3) 重筛播放源（依赖线上 API 已部署；约 100 秒）→ 合并进 api/play.json
python3 scripts/refilter_all.py --out /tmp/refilter_all.json
python3 scripts/merge_play.py /tmp/refilter_all.json

# 4) 发新仓版本（换文件名绕 TVBox 缓存）
python3 scripts/build_config.py --version 8
```

## 文件说明

| 文件 | 用途 | 状态 |
|---|---|---|
| `fetch_douban.py` | 豆瓣选影视抓取 + 摘要清洗 → 片单 JSON | 在用 |
| `harvest_sources.py` | 抓 3 条多仓 → 提取 CMS 接口 | 在用（扩源时） |
| `probe_sources.py` | 探测 CMS 接口可用性 | 在用（扩源时） |
| `refilter_all.py` | 调线上 `/debug/refilter` 批量重筛 511 部 | 在用（主） |
| `merge_play.py` | 重筛结果与旧 `api/play.json` 合并 + 统计 | 在用 |
| `resolve_play.py` | 本地/离线 21 源解析（不依赖线上服务） | 备用（v5/v6 时代的做法） |
| `build_config.py` | 生成 `tvbox-vN.json` 并更新 `urls.txt` | 在用 |
| `legacy/build_static_repo.py` | v1 建仓（piandan + 摸鱼 jar 站点） | 存档 |
| `legacy/build_vod.py` | v2 单文件静态全片单 `vod.json` | 存档 |
| `legacy/split_vod.py` | v3 切成 `vod-1..8.json` + 8 个分组站点 | 存档 |

## 注意

- `refilter_all.py` / `merge_play.py` 依赖已部署的 API（`TVBOX_API_BASE`、`TVBOX_SHARECODE` 可用环境变量覆盖）。
- `resolve_play.py` 里的 `SOURCES` 与 `api/server.js` 的 `SOURCES` 必须保持同序。
- 改完 `api/server.js` 记得重新部署（WorkBuddy「发布为应用」），再跑 refilter。
- `legacy/` 里的脚本依赖 2026-12-30 当时 `/tmp` 下的中间文件（已不存在），仅作过程留档、不可直接运行。
