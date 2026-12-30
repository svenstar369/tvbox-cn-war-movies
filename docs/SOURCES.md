# 采集源清单与筛选结论（SOURCES）

## 1. 多仓入口

| 名称 | 入口 | 说明 |
|---|---|---|
| 小盒子多仓 | `http://xhztv.top/dc/` | `urls` 数组，展开为若干线路配置 |
| 游魂多仓 | `https://www.iyouhun.com/tv/dc` | 同上 |
| 拾光多仓 | `http://xmbjm.fh4u.org/dc.txt` | 同上 |
| 饭太硬（游魂线路） | `https://www.iyouhun.com/tv/fty` | 49 站点全是 `csp_*Guard`，无 CMS 接口（见 §4） |

脚本：`scripts/harvest_sources.py`（自动展开一层多仓、中文域名转 punycode、宽松 JSON 解析）。

## 2. 筛选漏斗

```
3 个多仓入口
  └─ 96 条线路配置（16 线程抓取）
       └─ 91 个苹果CMS 接口（type ∈ {0,1,2,4} 且 api 为 http）
            └─ 63 个规范化接口（去 /from/x、/at/json 等路径修饰；剔除 127.0.0.1、短剧、银派、taopian 等）
                 └─ 本地探测：15 个能命中国产战争片测试词（亮剑/高山下的花环/战长沙/地道战）
                      └─ 云端复核（/debug/sources，可达 + 搜索正常 + 有播放串）：21 个可用
```

- **本地能通 ≠ 云端能通**：最终以线上 API 所在环境的实测为准，40+ 个源从云端超时或被 Cloudflare 拦。
- **搜索失效识别**：用乱码词 `zzqqxxyy123` 查询，仍返回结果的源不可信（如「建安」「最大」曾因此被剔除）。
- **只要 m3u8/mp4 直链**：需要网页解析器的采集线路直接丢弃（`extractPlay` 里的正则过滤）。

## 3. 21 个可用源（`SOURCES` 顺序即优先级）

`api/server.js` 与 `scripts/resolve_play.py` 两处保持一致。右列数字为 2026-12-31 重筛后 `api/play.json` 中各源被采用的线路条数（粗略反映贡献度）。

| # | 名称 | 接口 | play.json 条数 |
|---|---|---|---|
| 1 | 非凡A | `http://ffzy.tv/api.php/provide/vod` | 687 |
| 2 | 非凡B | `https://api.ffzyapi.com/api.php/provide/vod` | （与 A 合并计） |
| 3 | 光速 | `https://api.guangsuapi.com/api.php/provide/vod` | 581 |
| 4 | 巨量 | `https://api.juliang.live/api/provide/vod` | 754 |
| 5 | 极速 | `https://jszyapicj.com/api.php/provide/vod` | 334 |
| 6 | 红牛 | `https://www.hongniuzy2.com/api.php/provide/vod` | 284 |
| 7 | 烂大街 | `https://www.huyaapi.com/api.php/provide/vod` | 65 |
| 8 | 百度 | `https://api.apibdzy.com/api.php/provide/vod` | 69 |
| 9 | 魔都A | `https://caiji.moduapi.cc/api.php/provide/vod` | 41 |
| 10 | 魔都B | `https://www.mdzyapi.com/api.php/provide/vod` | —（被 A 覆盖） |
| 11 | 速播 | `https://subocj.com/api.php/provide/vod` | 2 |
| 12 | 豪华 | `https://hhzyapi.com/api.php/provide/vod` | 1 |
| 13 | 360A | `https://360zy.com/api.php/provide/vod` | 22 |
| 14 | 360B | `https://360zy.com/api.php/seaxml/vod` | — |
| 15 | 金鹰A | `https://jyzyapi.com/api.php/provide/vod` | 1 |
| 16 | 金鹰B | `https://jyzyapi.com/provide/vod` | — |
| 17 | 量子 | `https://lzzyapi.com/api.php/provide/vod` | 91 |
| 18 | 暴风A | `https://apibfzy.com/api.php/provide/vod` | 92 |
| 19 | 暴风B | `https://bfzyapi.com/api.php/provide/vod` | — |
| 20 | ckzy | `https://ckzy.me/api.php/provide/vod` | 1 |
| 21 | 如意 | `https://cj.rytvapi.com/api.php/provide/vod/` | 9 |

> 另有 3 条历史标签（`非凡`、`金鹰A`、`豪华` 各 1）来自 v5/v6 的旧版解析结果，重跑 refilter 后会被新标签覆盖。
> 表中「—」表示该源当前未被采用（同源前序接口已拿到线路，或该片未命中），不代表不可用。

## 4. 饭太硬为什么接不进来

- 配置 `https://www.iyouhun.com/tv/fty` 是明文 JSON，可解析出 49 个站点，但 **type 全是 3（csp_*Guard）**，api 形如 `csp_FishCloud` 等 jar 爬虫类名。
- 对应 jar 不是普通 dex 包：`classes.dex` + 原生 `.so` + `.guard` 加密数据，只有 Android 端能运行，**没有苹果CMS JSON 接口**，本机（无 Java）与云端 Node 服务均无法调用。
- 处理：作为独立线路写入 `urls.txt`（`🍚饭太硬┃游魂线路`），TVBox 里自带 spider 可单独加载使用；不进 `api/play.json`。

## 5. 匹配与取舍规则

- 标题归一化：去空白、中英标点、`·:：-—/()《》[]【】.` 及 U+200E/U+200F，转小写后精确相等；或前缀匹配且长度差 ≤ 2。
- 排除 `解说` 类条目；剧集要求 `type_name` 含「剧」不含「片」，电影反之。
- 同一部片不重复取相同 m3u8 地址；电影每部最多 5 线路（同一源 ≤ 2），剧集每部最多 3 线路（每源取 1 条，串内含全部分集）。
- 预解析缺失或失效时：详情请求实时并发查 21 源（5s 超时）→ 内存缓存；仍无源则 UI 上点「快速搜索」。

## 6. 仍无源的 32 部（2026-12-31）

- 电影 21：寂静的哨所、老哨卡、高原如梦、孤女恋、贞贞、生死同心、西楚霸王之楚汉争霸、风雨下钟山、毛泽东在1925、激战无名川、大汉风之鸿门宴、为国而歌、马本斋和他的母亲、天宝、我的爷爷、一生交给党、三湾改编、疾风正劲、十八勇士、火线青春、民的1911
- 剧集 11：三国演义（精编版）、潮起潮落、雄关漫道、波涛汹涌、盖世太保枪口下的中国女人、垂直打击、义者无敌、断喉弩、雷霆战将、军港之夜、尉官二十刚出头

原因多为片名带别名后缀（如「西楚霸王之楚汉争霸 西楚霸王之楚汉爭霸」）、极冷门老片或采集源未收录。后续若新增可用源，重跑 `refilter_all.py` + `merge_play.py` 即可自动补齐。
