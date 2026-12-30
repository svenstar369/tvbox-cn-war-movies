# 🎖️ 国产战争片 · 自建 TVBox 播放仓

从多个播放仓线路中整合出的**国产战争片专属仓**。加载后首页为「🎖️国产战争片┃1/8」，一次只加载 40 部（约 30KB），切换 `1/8`~`8/8` 八个分组站点即可浏览全部 311 部；同 jar 下的 53 个影视/4K/搜索站点用于搜片播放。数据走 `gh-proxy.org` 代理 GitHub raw，避免 CDN 不稳。

## 订阅地址（TVBox 配置地址填这里）

**推荐用新地址（新文件名，强制绕过 TVBox 配置缓存）：**
- 主地址：`https://raw.githubusercontent.com/svenstar369/tvbox-cn-war-movies/main/tvbox-v3.json`
- 国内加速：`https://gh-proxy.org/https://raw.githubusercontent.com/svenstar369/tvbox-cn-war-movies/main/tvbox-v3.json`
- CDN 备用：`https://cdn.jsdelivr.net/gh/svenstar369/tvbox-cn-war-movies@main/tvbox-v3.json`
- 多仓入口：`https://raw.githubusercontent.com/svenstar369/tvbox-cn-war-movies/main/urls.txt`

旧地址 `tvbox.json` 内容同步更新，但 TVBox 可能缓存旧配置；填上面的 `tvbox-v3.json` 最稳。

## 内容

| 文件 | 说明 |
|---|---|
| `tvbox-v3.json` / `tvbox-full.json` / `tvbox.json` | 主仓配置（内容相同），8 个分组片单站点 + 53 个搜索站点；spider 沿用摸鱼线路 jar |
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
- 8 个分组站点均为静态点播站点（type 1），每组 40 部、一次加载约 30KB，避免 311 部（231KB）一次性加载超时。静态文件忽略 query，分类/搜索请求都返回本组 40 条；也无法按 `ids` 返回单片详情，点进某部片可能显示本组首条。要点播请用其他搜索站点按片名搜索。

## 上游

整合自用户提供的多仓订阅 `wxrjck/-YSC-/main/yx.txt` 中的线路（饭太硬、肥猫、摸鱼儿、王二小等）。
