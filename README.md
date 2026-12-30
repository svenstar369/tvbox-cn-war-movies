# 🎖️ 国产战争片 · 自建 TVBox 播放仓

从多个播放仓线路中整合出的**国产战争片专属仓**。加载后首页即为「🎖️国产战争片┃全片单311」文字列表，一次铺开全部 311 部节目；同 jar 下的 53 个影视/4K/搜索站点用于搜片播放。

## 订阅地址（TVBox 配置地址填这里）

**推荐用新地址（新文件名，强制绕过 TVBox 配置缓存）：**
- 主地址：`https://raw.githubusercontent.com/svenstar369/tvbox-cn-war-movies/main/tvbox-full.json`
- 国内加速：`https://gh-proxy.org/https://raw.githubusercontent.com/svenstar369/tvbox-cn-war-movies/main/tvbox-full.json`
- CDN 备用：`https://cdn.jsdelivr.net/gh/svenstar369/tvbox-cn-war-movies@main/tvbox-full.json`
- 多仓入口：`https://raw.githubusercontent.com/svenstar369/tvbox-cn-war-movies/main/urls.txt`

旧地址 `tvbox.json` 内容同步更新，但 TVBox 可能缓存旧配置；填上面的 `tvbox-full.json` 最稳。

## 内容

| 文件 | 说明 |
|---|---|
| `tvbox-full.json` / `tvbox.json` | 主仓配置（内容相同），首页站点固定为静态全片单；spider 沿用摸鱼线路 jar |
| `vod.json` | **静态全片单数据**（苹果CMS JSON 格式），311 部一次返回，首页站点数据源 |
| `piandan.json` | 豆瓣片单站点数据源：国产战争片/高分/新片/战争剧 4 个分类 |
| `war-movies.json` | 311 部国产战争片结构化清单（片名/年份/评分/地区/导演/主演/豆瓣链接/封面） |
| `国产战争片.md` | 按评分排序的可读片单 |
| `urls.txt` | 多仓订阅入口 |

## 口径

- 来源：豆瓣「选影视」接口 `电影 + 战争 + 中国大陆`，共 320 条；再按影片摘要的地区与类型清洗，剔除外国片，得 **311 部**（中国大陆 307、中国香港 3、中国台湾 1）。
- 分类默认筛选：类型=战争、地区=中国大陆；jar 由 `piandan.json` 的 `defaults` 控制。
- 片单为静态数据快照（2026-12-30）；仓内站点为实时搜索源，可搜到清单内影片。
- 首页「全片单311」是静态点播站点（type 1），首页/分类/搜索请求都返回同一份 311 部全量清单，因此**一加载就能看到所有节目**；但静态文件无法按 `ids` 返回单片详情，点进某部片可能显示列表首条。要点播请用其他搜索站点按片名搜索。

## 上游

整合自用户提供的多仓订阅 `wxrjck/-YSC-/main/yx.txt` 中的线路（饭太硬、肥猫、摸鱼儿、王二小等）。
