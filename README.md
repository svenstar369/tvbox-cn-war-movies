# 🎖️ 国产战争片 · 自建 TVBox 播放仓

从多个播放仓线路中整合出的**国产战争片专属仓**。首页为「🎖️国产战争片」动态点播站点：顶部「主页」加载第一组 20 部，分类栏直接列出 `国产战争片 1/8`~`8/8` 八个分组，每组 40 部、每页 20 部分页加载，点进详情准确、搜索准确；同 jar 下的 53 个影视/4K/搜索站点用于搜片播放。数据接口是部署在 WorkBuddy 托管的动态 API（`api/server.js`），不受静态文件限制。

## 订阅地址（TVBox 配置地址填这里）

**推荐用新地址（新文件名，强制绕过 TVBox 配置缓存）：**
- 主地址：`https://raw.githubusercontent.com/svenstar369/tvbox-cn-war-movies/main/tvbox-v4.json`
- 国内加速：`https://gh-proxy.org/https://raw.githubusercontent.com/svenstar369/tvbox-cn-war-movies/main/tvbox-v4.json`
- CDN 备用：`https://cdn.jsdelivr.net/gh/svenstar369/tvbox-cn-war-movies@main/tvbox-v4.json`
- 多仓入口：`https://raw.githubusercontent.com/svenstar369/tvbox-cn-war-movies/main/urls.txt`

旧地址 `tvbox.json` 内容同步更新，但 TVBox 可能缓存旧配置；填上面的 `tvbox-v4.json` 最稳。

## 内容

| 文件 | 说明 |
|---|---|
| `tvbox-v4.json` | 当前主仓配置：1 个动态片单站点 + 53 个搜索站点；spider 沿用摸鱼线路 jar |
| `api/` | 动态 API 服务（Node，无依赖）：苹果CMS 兼容接口，支持分类/分页/详情/搜索 |
| `tvbox-v3.json` / `tvbox-full.json` / `tvbox.json` | 旧版纯静态配置存档 |
| `vod-1.json` ~ `vod-8.json` | **分组片单数据**（苹果CMS JSON），每组 40 部、约 30KB，共 311 部；8 个首页分组站点分别指向它们 |
| `vod.json` | 311 部全量数据存档（231KB），不再作为站点数据源，仅备用 |
| `piandan.json` | 豆瓣片单站点配置存档，当前未启用 |
| `war-movies.json` | 311 部国产战争片结构化清单（片名/年份/评分/地区/导演/主演/豆瓣链接/封面） |
| `国产战争片.md` | 按评分排序的可读片单 |
| `urls.txt` | 多仓订阅入口 |

## 口径

- 来源：豆瓣「选影视」接口 `电影 + 战争 + 中国大陆`，共 320 条；再按影片摘要的地区与类型清洗，剔除外国片，得 **311 部**（中国大陆 307、中国香港 3、中国台湾 1）。
- 分类默认筛选：类型=战争、地区=中国大陆；jar 由 `piandan.json` 的 `defaults` 控制。
- 片单为静态数据快照（2026-12-30）；仓内站点为实时搜索源，可搜到清单内影片。
- 动态 API 地址：`https://war-movies-vod.app.workbuddy.host/api.php/provide/vod/?sharecode=GURUV55JD7`。支持 `ac=list`（8 个分组分类）、`ac=videolist&t=<组>&pg=<页>`（每页 20 部）、`ids=<豆瓣id>`（准确详情）、`wd=<关键词>`（片名/导演/主演搜索）。
- 片单本身无播放源（`vod_play_url` 为空），点播请用仓内 53 个搜索站点按片名搜索。
- 动态 API 部署在 WorkBuddy 托管域名，需保持在线；若链接失效，可在「设置—数据管理—应用」中重新发布。

## 上游

整合自用户提供的多仓订阅 `wxrjck/-YSC-/main/yx.txt` 中的线路（饭太硬、肥猫、摸鱼儿、王二小等）。
