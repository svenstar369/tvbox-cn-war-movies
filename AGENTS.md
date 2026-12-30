# AGENTS.md

给后续接手这个仓库的 AI 代理 / 维护者的工作说明。先读本文件，再动代码。

## 这是什么

「国产战争片 / 战争剧」专属 TVBox 播放仓 + 配套数据管线：

- **数据**：豆瓣抓的片单（电影 394 部、剧集 464 部，共 858 条，题材含战争/军旅/抗战/谍战/革命历史），存成 `war-movies.json` / `war-tv.json`。
- **服务**：`api/server.js`（Node 22，零依赖，苹果CMS 兼容接口），把片单按 6 个年代分组对外提供，详情带真实 m3u8 播放源（`api/play.json` 预解析 + 运行时兜底）。
- **仓配置**：`tvbox-v7.json` 是当前版本；`sites[0]` 指向上面这个动态 API，其后 53 个 `csp_*Guard` 站点沿用摸鱼线路的 spider jar。
- **发布**：GitHub `svenstar369/tvbox-cn-war-movies`（**公开仓库**，历史被 force push 清理过，见「红线」）。

线上 API：`https://war-movies-vod.app.workbuddy.host/api.php/provide/vod/?sharecode=GURUV55JD7`
（无 `sharecode` 返回 403；必须带，且必须保留已有 query——FongMi 用 OkHttp `addQueryParameter` 追加参数，兼容。）

## 红线（必须遵守）

1. **不要提交** `tools/`、`.wbapp_*.genie`、`.workbuddy/`、任何 keystore/密钥。历史上误提交过 `tools/tsboot`（含 keystore）到公开仓库，已用 `filter-branch` 清理并强推，别重演。这些已在 `.gitignore`。
2. **不要改 `api/server.js` 里的 `SOURCES` 顺序却不改 `scripts/resolve_play.py`**：两处源列表与优先级必须一致。
3. **不要原地改旧版 `tvbox-vN.json`**：TVBox 按 URL 缓存配置。任何配置改动都**新增一个版本号文件名**（`scripts/build_config.py --version N+1`），并让 `urls.txt` / `README.md` 指向新文件。
4. 公开仓库里不要放个人隐私、token、内网地址；`sharecode` 是公开订阅参数，可以留。
5. 抓豆瓣/采集源要限速（并发 ≤ 6~16、有重试），别把上游打挂。

## 仓库结构

| 路径 | 作用 |
|---|---|
| `api/server.js` | 动态 API：健康检查 `/`、`ac=list`、`ac=videolist&t=&pg=`、`ids=` 详情、`wd=` 搜索、`/debug/sources`、`/debug/refilter` |
| `api/play.json` | 播放源映射 `{ "<豆瓣id>": { from, url, title } }`，`from`/`url` 都是 `$$$` 分隔的多线路 |
| `api/war-movies.json`、`api/war-tv.json` | 服务实际读取的数据副本（与仓库根同名文件一致，改根文件后要同步） |
| `war-movies.json`、`war-tv.json` | 片单源数据：`id/title/year/rate/region/types/duration/directors/actors/url/cover` |
| `tvbox-v7.json` | **当前** TVBox 仓配置（v7）；`tvbox-v4/v5/v6.json`、`tvbox-v3/v2/full.json`、`tvbox.json` 是历史存档 |
| `urls.txt` | 多仓入口：自建仓 v7 + 饭太硬（游魂线路） |
| `vod.json`、`vod-1..8.json`、`piandan.json` | v1~v3 静态方案存档，运行时不再使用 |
| `国产战争片.md` | 按评分排序的可读片单（电影） |
| `scripts/` | 数据管线（Python 3 标准库 + curl）；索引见 `scripts/README.md` |
| `docs/` | `PROCESS.md`（需求演进与处理记录）、`ARCHITECTURE.md`（数据流/接口/结构）、`SOURCES.md`（采集源清单与筛选结论） |
| `README.md` | 面向用户的说明（订阅地址、分组、口径） |

## 当前分组（硬编码在 `api/server.js` 的 `GROUP_DEFS`）

| # | 名称 | kind | 年份 | 数量 |
|---|---|---|---|---|
| 1 | 🎬电影·经典老片 | movie | ≤1979 | 72 |
| 2 | 🎬电影·80-90年代 | movie | 1980–1999 | 70 |
| 3 | 🎬电影·2000年后 | movie | ≥2000 | 252 |
| 4 | 📺剧集·经典老剧 | tv | ≤2009 | 143 |
| 5 | 📺剧集·2010年代 | tv | 2010–2019 | 246 |
| 6 | 📺剧集·2020年后 | tv | ≥2020 | 75 |

组内按 `rate` 降序、`year` 降序；每页 20 部（`PAGE_SIZE`）。
改分组只改 `GROUP_DEFS` 即可，接口 `t=1..6` 按数组下标映射，数量会自动重算。

## 常见任务

### 1. 重新抓片单

```bash
# 基础口径「战争」标签（PC 选影视接口，约 2~3 分钟）
python3 scripts/fetch_douban.py movie
python3 scripts/fetch_douban.py tv
# 扩题材：军旅/抗战/谍战/革命（移动端选影视接口，增量合并，约 1~2 分钟）
python3 scripts/fetch_douban_tags.py --dry-run     # 先看新增清单
python3 scripts/fetch_douban_tags.py               # 合并写 war-*.json + api/war-*.json
```
- PC 接口 `j/new_search_subjects` 高频会触发 `{"r":1,"msg":"检测到有异常请求…"}` 风控，`fetch_douban.py` 已限速+退避；新增题材一律走 `fetch_douban_tags.py`（`m.douban.com/rexxar/api/v2/{movie,tv}/recommend`，条目自带年份/地区/类型/评分/封面，无需查 abstract）。
- 豆瓣「电视剧+战争」标签**上限 200 条**；但 `电视剧+军旅/抗战/谍战/革命` 还能再抓出 260+ 部（豆瓣「革命历史」标签无结果，用「革命」近似）。
- 新增题材过滤：地区首项须为中国大陆/香港/台湾（挡《碟中谍》等美国合拍）、剔除纪录片/真人秀/短片、剔除古装非战争剧、剔除未来年份；「革命」标签要求类型含战争/历史/传记。
- 清洗规则（基础口径）：地区含 中国大陆/中国香港/中国台湾 且 `types` 含「战争」。
- `fetch_douban_tags.py` 原始抓取缓存在 `/tmp/douban_tags_raw.json`（`--cache` 可改），调过滤规则重跑不用重新请求。

### 2. 重筛播放源（当前主方案：云端并发）

```bash
python3 scripts/refilter_all.py --out /tmp/refilter_all.json   # 全量重筛，约 2~3 分钟
python3 scripts/refilter_all.py --only-missing --out /tmp/refilter_new.json  # 只筛 play.json 缺的 id（增量加片用）
python3 scripts/merge_play.py /tmp/refilter_new.json            # 合并进 api/play.json 并打印覆盖率
```
- 前提：线上 API 已部署且 `SOURCES` 为最新；**新加入的片单必须先部署一次 API**，`/debug/refilter` 只认已上线片单里的 id，否则返回 `total:0`。
- `/debug/refilter?ids=a,b,c&max=N` 每次最多约 10 个 id（本地按 10 个一批、4 并发）。
- `max`：电影 5 条线路、剧集 3 条线路；同一部片的线路按 `SOURCES` 顺序取，**顺序即优先级**。
- 离线补跑：`python3 scripts/resolve_play.py movie|tv`（21 源、16 并发，结果合并写入，慢但可脱离线上服务）。

### 3. 找新采集源

```bash
python3 scripts/harvest_sources.py --out-dir /tmp/tvbox-pipeline   # 抓 3 条多仓 → /tmp/tvbox-pipeline/cms_apis.json
python3 scripts/probe_sources.py  --dir /tmp/tvbox-pipeline        # 探测 → probe_results.json
```
- 入口：小盒子 `http://xhztv.top/dc/`、游魂 `https://www.iyouhun.com/tv/dc`、拾光 `http://xmbjm.fh4u.org/dc.txt`。
- 判可用三条：① 云端可达（本地能通 ≠ 云端能通，很多源超时/被 CF 拦）② 搜索正常（用乱码词搜，仍返回结果的源不可信，如建安/最大）③ 能命中这批战争片。
- 把确认可用的源按优先级插入 `api/server.js` 的 `SOURCES` **和** `scripts/resolve_play.py` 的 `SOURCES`，重新部署，再跑第 2 步。

### 4. 改代码后部署 + 发新仓版本

```bash
cd api && node --check server.js && node server.js   # 本地 3000 端口自测（PORT 可改）
# 部署：调用 WorkBuddy「发布为应用 / sites deploy」技能重新发布 api/ 目录（覆盖式）
python3 scripts/build_config.py --version 8          # 生成 tvbox-v8.json + 更新 urls.txt
# 更新 README.md 的订阅地址/版本/数字 → git commit → push
```
- 部署后必须验证：`/`、`ac=list`、`ac=videolist&t=1..6&pg=1`、`ids=<id>`（带播放源）、`wd=亮剑`。
- 发布后 GitHub raw 的 `main` 引用可能有几十秒缓存；CDN `cdn.jsdelivr.net/gh/...@main/...` 需 `purge.jsdelivr.net` 刷新。
- 订阅地址（README 同款）：
  - `https://raw.githubusercontent.com/svenstar369/tvbox-cn-war-movies/main/tvbox-v8.json`
  - `https://gh-proxy.org/https://raw.githubusercontent.com/svenstar369/tvbox-cn-war-movies/refs/heads/main/tvbox-v8.json`
  - `https://cdn.jsdelivr.net/gh/svenstar369/tvbox-cn-war-movies@main/tvbox-v8.json`

## 已知坑

- **TVBox 缓存**：换地址必须换文件名（`tvbox-v7` → `v8`），否则客户端拿旧配置。
- **首页只显示 `indexs:1` 的站点**：所以只有一个动态站点上首页，其余 53 个是备用搜索站；`sites[0]` 必须是它。
- **静态 type 1 站点**（v2/v3 方案）忽略 query：首页/分类/搜索都返回同一份 list，且无法按 `ids` 给单片详情。别回退到纯静态。
- **jsDelivr 在国内不稳**（曾 `SSL_ERROR_SYSCALL`）；站点 `api` 一律走 `gh-proxy` 或自己的 API，不用 jsDelivr 当数据源。
- **饭太硬**（`https://www.iyouhun.com/tv/fty`）49 个站点全是 `csp_*Guard`（dex + so + guard，仅 Android 能跑），没有 CMS JSON，接不进 API；只能作为独立线路放进 `urls.txt`。
- **豆瓣标题脏数据**：含 U+200E、别名（`大决战——…`）、重复条目（如「南征北战」两条不同 id），清洗时保留原样，匹配靠 `normTitle` 归一化 + 前缀容差 ≤2。
- **`api/play.json` 里有个别旧源标签**（`非凡`、`金鹰A`、`豪华` 各 1 条），是 v5/v6 遗留，不影响功能；重跑 refilter 会逐步替换。
- **Node 版本**：依赖全局 `fetch`（Node ≥ 18），本机 Node 22。

## 数据现状快照（2026-12-31）

- 片单：电影 394（中国大陆 389、中国香港 3、中国台湾 2）；剧集 464（中国大陆 463、中国台湾 1）；合计 858，无重复 id。
- 题材构成：原「战争」311+200；新增「军旅/抗战/谍战/革命」电影 83、剧集 264。
- 播放源：**826/858** 有源（电影 373/394、剧集 453/464）；电影平均约 4.7 条线路，剧集最多 3 条。
- 仍无源 32 部：电影 21 —— 寂静的哨所、老哨卡、高原如梦、孤女恋、贞贞、生死同心、西楚霸王之楚汉争霸、风雨下钟山、毛泽东在1925、激战无名川、大汉风之鸿门宴、为国而歌、马本斋和他的母亲、天宝、我的爷爷、一生交给党、三湾改编、疾风正劲、十八勇士、火线青春、民的1911；剧集 11 —— 三国演义（精编版）、潮起潮落、雄关漫道、波涛汹涌、盖世太保枪口下的中国女人、垂直打击、义者无敌、断喉弩、雷霆战将、军港之夜、尉官二十刚出头。这些多因片名带别名/太冷门，点详情时可走运行时兜底或「快速搜索」。
- 新增题材里个别无评分/冷门片（如 2035 年条目的错误数据已过滤；无评分条目保留，排序在后）。
- 21 个可用源（按优先级）：非凡A、非凡B、光速、巨量、极速、红牛、烂大街、百度、魔都A、魔都B、速播、豪华、360A、360B、金鹰A、金鹰B、量子、暴风A、暴风B、ckzy、如意（各源命中次数见 `docs/SOURCES.md`）。
