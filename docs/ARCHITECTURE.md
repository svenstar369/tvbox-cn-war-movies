# 架构与数据流（ARCHITECTURE）

## 1. 总览

```
                 ┌─────────────────────── 数据管线（离线，scripts/）───────────────────────┐
                 │                                                                          │
  豆瓣 选影视 ──▶ fetch_douban.py ──▶ war-movies.json / war-tv.json ──▶ api/war-*.json      │
  豆瓣 军旅/抗战/谍战/革命 ─▶ fetch_douban_tags.py（增量合并）──┘                             │
  3 条多仓   ──▶ harvest_sources.py ─▶ probe_sources.py ─▶ 21 个可用采集源（写入 SOURCES）  │
                 │                                                │                         │
                 │                    refilter_all.py ──▶ merge_play.py ──▶ api/play.json   │
                 └──────────────────────────────────────────────────────────────────────────┘
                                            │
                                            ▼
                              api/server.js（Node，托管于 workbuddy.host）
                              苹果CMS 兼容接口：分类 / 分页 / 详情(带播放源) / 搜索
                                            ▲
                                            │ HTTP（sites[0].api，带 sharecode）
                         tvbox-v7.json ──────┴────── urls.txt（多仓入口：自建仓 + 饭太硬）
                                            ▲
                                            │ 订阅
                              TVBox / 影视仓（FongMi 等）
```

TVBox 侧只认两样东西：**订阅配置**（`tvbox-vN.json`）和**站点接口**（`api/server.js`）。其余文件都是数据或存档。

## 2. 组件

### 2.1 数据管线 `scripts/`

| 脚本 | 输入 | 输出 | 说明 |
|---|---|---|---|
| `fetch_douban.py movie\|tv` | 豆瓣选影视 + subject_abstract | `war-*.json`、`api/war-*.json` | 抓列表→取摘要→清洗（地区/战争标签）→按评分排序（基础「战争」口径） |
| `fetch_douban_tags.py` | 豆瓣移动端选影视（军旅/抗战/谍战/革命） | 增量合并进 `war-*.json`、`api/war-*.json` | 抓新题材标签→地区/类型过滤→按 id 与同名同年去重→合并排序；`--dry-run` 预览、`--cache` 复用原始抓取 |
| `harvest_sources.py` | 3 条多仓入口 | `cms_apis.json`（默认 `/tmp/tvbox-pipeline/`） | 展开多仓、抽 type 0/1/2/4 的 http 接口 |
| `probe_sources.py` | `cms_apis.json` | `probe_results.json` | 规范化去重 + 并发探测可用性 |
| `refilter_all.py` | 线上 `/debug/refilter` | `refilter_all.json` | 云端并发重筛（`--only-missing` 只筛 `play.json` 缺的 id） |
| `resolve_play.py movie\|tv` | `war-*.json` | 合并写 `api/play.json` | 离线 21 源解析（脱离线上服务的补跑方案） |
| `merge_play.py` | `refilter_all.json` + 旧 `play.json` | `api/play.json` | 取并集、打印覆盖率/来源分布/缺源片单 |
| `build_config.py --version N` | 现有最高版本 `tvbox-vN.json` | `tvbox-v(N+1).json`、`urls.txt` | 替换首页站点 api、换文件名绕缓存 |
| `legacy/*.py` | — | — | v1~v3 静态方案的建仓脚本，仅存档 |

### 2.2 服务 `api/server.js`

- 运行环境：Node ≥ 18（用全局 `fetch`），**零依赖**，监听 `process.env.PORT || 3000`，绑定 `0.0.0.0`。
- 启动加载：`war-movies.json`、`war-tv.json`、`play.json`（缺失时 `play.json` 为空对象，可降级运行）。
- 分组在启动时由 `GROUP_DEFS` 计算并排序（rate 降序、year 降序），之后只读。
- 路由（按 `url.pathname` + query 的 `ac/wd/ids/t/pg` 分发）：

| 路由 | 返回 |
|---|---|
| `/`（无 `ac`） | 健康检查 `{ok,movies,tv,total,groups:[{name,count}],pageSize,withPlay}` |
| `ac=list` | `class: [{type_id:1..6, type_name}]` |
| `ac=videolist&t=<1..6>&pg=<n>` | 该组第 n 页（20 条）的 `list`，`total`=组内总数，`pagecount`=总页数 |
| `ac=videolist&ids=<id[,id]>` | 精确详情（按 id 在全部组里查）；`vod_play_from`/`vod_play_url` 来自 `play.json`，缺失则 `resolveRuntime()` 实时解析 |
| `wd=<关键词>`（任意 ac） | 片名/导演/主演/年份/地区模糊匹配，返回全部命中（不分页） |
| `/debug/sources?wd=<词>` | 21 个源逐一对该词的可达性/命中/播放串数（排障用） |
| `/debug/refilter?ids=a,b&max=N` | 对这些 id 按 `SOURCES` 优先级并发重筛，返回 `{total,resolved,map}`（不写盘，由 refilter_all.py 取回） |

- 响应统一：`Content-Type: application/json; charset=utf-8`、`Access-Control-Allow-Origin: *`、`Cache-Control: no-cache`。
- 鉴权：反代层要求 `sharecode=GURUV55JD7`（缺失 403）；服务本身不校验，本地开发可直连。

### 2.3 播放源解析

- `api/play.json` 结构：
  ```json
  {
    "1424552": {
      "from": "巨量$$$非凡A$$$光速",
      "url": "大决战之辽沈战役$https://.../index.m3u8$$$...$$$...",
      "title": "大决战之辽沈战役"
    }
  }
  ```
  - key = 豆瓣 id；`from`/`url` 用 `$$$` 对齐拆成多线路；单线路内 `名称$地址#第02集$地址…`。
  - 剧集每条线路是完整分集串，所以单条很长（`play.json` 约 1.8MB，服务启动时一次读入）。
- 运行时兜底：`resolveRuntime()` 并发查 `SOURCES`（单源 5s 超时、2 次标题变体），取前 5（电影）/3（剧集）条，结果放 `runtimeCache`（进程内缓存，重启清空）。

## 3. 数据结构

### 片单条目（`war-movies.json` / `war-tv.json`）

```json
{
  "id": 1424552,              // 豆瓣 subject id，全库唯一（电影/剧集不重复）
  "title": "大决战之辽沈战役",
  "year": "1991", "rate": "8.8",
  "region": "中国大陆",
  "types": ["剧情", "历史", "战争"],
  "duration": "222分钟",
  "directors": ["李俊", "杨光远"],
  "actors": ["古月", "苏林", "赵恒多", "…"],
  "url": "https://movie.douban.com/subject/1424552/",
  "cover": "https://img1.doubanio.com/..."
}
```

### TVBox 仓配置（`tvbox-v7.json`）

| 字段 | 值 |
|---|---|
| `spider` | 摸鱼线路的 jar 地址 + md5 |
| `wallpaper` / `logo` / `flags` / `ijk` | 沿用摸鱼线路原值 |
| `sites[0]` | `{"key":"WarVod","name":"🎖️国产战争片","type":1,"api":"https://war-movies-vod.app.workbuddy.host/api.php/provide/vod/?sharecode=GURUV55JD7","searchable":1,"quickSearch":1,"filterable":0,"indexs":1}` |
| `sites[1..]` | 53 个 `csp_*Guard` 站点（4K/影视/磁力/盘搜等，`searchable:1`），依赖 `spider` jar |

要点：`type:1` = 苹果CMS + JSON 接口；`indexs:1` = 上首页；`sites[0]` 必须是首页动态站点。

## 4. 部署与发布

- **API 部署**：WorkBuddy「发布为应用」（sites deploy），目录 `api/`，语言 node，域名前缀 `war-movies-vod`，覆盖式发布。
  约束：必须监听 `$PORT` 且绑定 `0.0.0.0`（server.js 已满足）；进程无持久磁盘（现状无写入需求）。
- **仓配置**：GitHub `svenstar369/tvbox-cn-war-movies`（main 分支）。改动 = `build_config.py` 出新文件名 → commit → push → 更新 README/urls。
- **验证清单**（每次发布后）：
  ```bash
  B="https://war-movies-vod.app.workbuddy.host"; Q="sharecode=GURUV55JD7"
  curl -s "$B/?$Q"                                   # 健康检查：movies/tv/withPlay/groups
  curl -s "$B/api.php/provide/vod/?$Q&ac=list"       # 6 个分类
  curl -s "$B/api.php/provide/vod/?$Q&ac=videolist&t=1&pg=1"   # 分页
  curl -s "$B/api.php/provide/vod/?$Q&ac=videolist&ids=1424552" # 详情带 from/url
  curl -s "$B/api.php/provide/vod/?$Q&ac=videolist&wd=亮剑"    # 搜索
  curl -s -o /dev/null -w '%{http_code}\n' "https://raw.githubusercontent.com/svenstar369/tvbox-cn-war-movies/main/tvbox-v7.json"
  ```

## 5. 设计取舍回顾

| 决策 | 原因 |
|---|---|
| 用动态 API 替代纯静态文件 | 静态站点忽略 query，无法分类分页、无法按 `ids` 给详情；8 组只能用 8 个站点，首页只显示第一个 |
| 预解析 + 运行时兜底两层 | 预解析保证常态快（一次请求几百 ms）；兜底保证新源/冷门片有救 |
| `tvbox-vN` 每次换文件名 | TVBox 按 URL 缓存配置，原地改内容客户端看不到 |
| 站点 api 走自有托管而非 jsDelivr | jsDelivr 国内不稳（SSL 失败），曾导致「没找到数据」 |
| 采集源以「云端可达 + 搜索正常」双筛 | 本地通不等于托管环境通；部分源搜索失效会返回乱数据 |
| 首页只留 1 个动态站点 | 6 个分类标签已能覆盖全部 858 部，多站点只会让用户来回切 |
