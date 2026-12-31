# 需求演进与处理记录（PROCESS）

按时间顺序记录：用户提了什么 → 我怎么判断 → 做了什么 → 产出/结果。对应 git 历史里的 10 个提交。

## 0. 起点：从多仓订阅里「提取国产战争片」

**用户**：给播放仓地址，要求「提取出所有的国产战争片，整合成一个我自己的播放仓地址，发布到 GitHub」。

**判断**：
- 上游 `wxrjck/-YSC-/main/yx.txt` 是多仓订阅（10 条线路，去重后 4 类：饭太硬/肥猫/摸鱼儿/王二小）。
- 配置里 `sites` 全是 `csp_*Guard` 的 jar 爬虫，**没有任何影片/分类数据**；本机无 Java 也跑不了 jar。
- 所以「提取战争片」不能从仓里做，改为从豆瓣「选影视」拉片单。

**做法**：
1. `movie.douban.com/j/new_search_subjects`（tags=电影,战争,中国大陆，排序 T/S/R/U 多轮分页）→ 320 条。
2. 逐条 `j/subject_abstract` 校验：地区属中国大陆/香港/台湾 且 types 含「战争」→ 清洗掉 9 部外国片 → **311 部**。
3. 生成 `war-movies.json`、可读片单 `国产战争片.md`。
4. 用摸鱼线路配置（`spider` + 53 个 `searchable` 站点）拼出 `tvbox.json`，保留 jar 以匹配 `api`。
5. `gh repo create tvbox-cn-war-movies --public --push` 发布，验证 raw / gh-proxy / jsDelivr 均 200。

**产出**：`war-movies.json`、`tvbox.json`(v1)、`piandan.json`、`国产战争片.md`、`urls.txt`、`README.md`
→ 提交 `0306f9e`；脚本留档 `scripts/legacy/build_static_repo.py`。

## 1. 「订阅加载后要能看到所有节目列表」

**做法（v2）**：`piandan.json`（csp_PianDan）首页依赖豆瓣实时接口，不保证全量 → 直接造一份静态点播数据：
- `vod.json`：苹果CMS JSON 格式，`pagecount=1`、`total=311`、`list` 全量 311 部；
- 首页站点换成 type 1 静态站点 `WarList`（`indexs:1`，`style:list` 文字列表）。

**产出**：`vod.json`、更新 `tvbox.json`
→ 提交 `b7a6b7f`；脚本 `scripts/legacy/build_vod.py`。

## 2. 「并没有看到所有的列表」（截图里是豆瓣默认片单）

**判断**：截图分类是「热门电影/热播剧集/电影筛选」、海报「豆瓣热播」→ 客户端用的是**缓存旧配置**，且首页取 `sites[0]`，而当时 `sites[0]` 还是 `csp_PianDan`。

**做法**：
- `sites[0]` 固定为静态全片单站点、移除 `csp_PianDan`；
- 新增 `tvbox-full.json`（同内容、新文件名）强制绕开 TVBox 配置缓存；
- `urls.txt`、README 同步；刷新 jsDelivr 缓存。

**产出**：`tvbox-full.json`（后并入 v3 方案）
→ 提交 `23239c7`、`b7a6b7f` 一带。

## 3. 「找不到数据 / 一次性加载 300 多部太慢」

**诊断**（两条叠加）：
1. 站点 `api` 走 `cdn.jsdelivr.net`，本机复测就 `SSL_ERROR_SYSCALL`；国内盒子访问该 CDN 不稳 → 请求失败 = 「没找到数据」。
2. `vod.json` 231KB / 311 部一次加载，gh-proxy 实测 3~4 秒，盒子易超时。

**做法（v3）**：
- 把 311 部切成 `vod-1..8.json`（每组 40 部、约 30KB），生成 8 个 type 1 分组站点（`1/8`~`8/8`）；
- 站点 api 全改走 `gh-proxy.org/https://raw.githubusercontent.com/...`；
- 去掉 `style=list` 改回海报墙；新增 `tvbox-v3.json` 换名绕缓存。

**结果**：首页能正常出 40 部，但用户反馈「只能看到第一个分组」——TVBox 首页只显示 `indexs:1` 的站点，其余 7 组要切换站点才看得到；静态文件又无法让一个站点内切 8 组（分页/分类参数无效）。
→ 提交 `481066f`、`6982db2`；脚本 `scripts/legacy/split_vod.py`。

## 4. 转方案：部署动态 API（v4）

与用户确认后：**不再纯静态，写一个 Node 动态服务托管在 WorkBuddy**。

**做法**：
- 写 `api/server.js`（Node 原生 `http`，零依赖），实现苹果CMS 兼容接口：
  - `ac=list` → 分类列表
  - `ac=videolist&t=<分类>&pg=<页>` → 每页 20 部分页
  - `ids=<豆瓣id>` → 精确详情
  - `wd=<关键词>` → 片名/导演/主演搜索
- 用 WorkBuddy「发布为应用」技能部署 → `https://war-movies-vod.app.workbuddy.host`（域名前缀 `war-movies-vod`，带 `sharecode=GURUV55JD7`）。
  - 查过 FongMi 源码：`SiteApi` 用 OkHttp `addQueryParameter` 追加 `ac/t/pg/ids/wd`，**会保留已有 query**，所以把 sharecode 固定写在 api 上可行。
- `tvbox-v4.json`：1 个动态站点 + 53 个搜索站点。
- 事故：提交时把工作区里的 `tools/tsboot`（含 keystore）与 `.genie` 标记带进了公开仓库 → `git rm --cached` + `filter-branch` 清历史 + `push --force`，本地文件保留，`.gitignore` 加 `tools/`、`.wbapp_*.genie`。

→ 提交 `6edc87d`、`839e5e7`。

## 5. 「点开详情显示暂无播放数据」（v5）

**原因**：接口只返回影片元数据，`vod_play_from`/`vod_play_url` 为空。

**做法**：
- 探测公开苹果CMS 采集源（`?ac=videolist&wd=<片名>` 搜索）：非凡/如意/红牛/百度/光速/360/金鹰 等可用；量子/暴风/电影天堂/樱花/速播/极速/天空/卧龙 等从云端超时或 CF 拦。
- `scripts/resolve_play.py`（当时 7 源）离线预解析 311 部 → `api/play.json`（287 部命中，每部 1~5 条 m3u8）。
- `server.js` 增加运行时兜底：`play.json` 没有的影片，详情请求时并发查 25 个源（5s 超时）+ 内存缓存。
- 验证：抽测 m3u8 返回 200 可播；《大决战之辽沈战役》返回 4 条线路。

**覆盖**：298/311，剩 13 部冷门老片无源。
→ 提交 `b7f351e`。

## 6. 「要包含电视剧；按年代分组，电影 3 组、剧集 3 组」（v6）

**做法**：
- 豆瓣 `电视剧,战争,中国大陆` 等标签抓到 200 条（该标签上限 200），摘要清洗后 200 部（大陆 199、台湾 1）。
- `server.js` 重写：读两份数据（`war-movies.json` + `war-tv.json`），分组改为年代 6 组：
  电影 ≤1979(62) / 1980–1999(60) / ≥2000(189)，剧集 ≤2009(65) / 2010–2019(105) / ≥2020(30)。
- 剧集预解析：`resolve_tv.py` 每部最多 3 条线路、保留完整分集串（`第01集$url#...`）。
- `play.json` 合并电影 + 剧集 = 472 部，重新部署，`tvbox-v6.json`。

**说明**：豆瓣「战争」标签含《情深深雨濛濛》《三国演义》等，按标签原样收录。
→ 提交 `037e2fb`。

## 7. 追加三条多仓线路，重筛播放源，优先饭太硬（v7）

**用户**：给了小盒子 `http://xhztv.top/dc/`、游魂 `https://www.iyouhun.com/tv/dc`、拾光 `http://xmbjm.fh4u.org/dc.txt`，要求优先用饭太硬，尽量并发。

**做法**：
1. `scripts/harvest_sources.py`：16 线程抓 3 条多仓共 96 条线路配置 → 提取 91 个 CMS 接口（`/tmp/tvbox-pipeline/cms_apis.json`）。
2. `scripts/probe_sources.py`：16 线程探测；再补测乱码词识别「搜索失效」源（建安/最大）。最终 **21 个可用源**，多数剩余源从云端超时/被 CF 拦。
3. 饭太硬调查：`https://www.iyouhun.com/tv/fty` 的 49 个站点全是 `csp_*Guard`（dex + so + .guard，仅 Android），**无 CMS JSON** → 接不进 API；改为把该线路写进 `urls.txt` 作为独立多仓。
4. `server.js` `SOURCES` 换成 21 源有序列表，新增 `/debug/refilter`（按优先级对每个 id 并发查全部源，返回 `{from,url}`）与 `/debug/sources`。
5. `scripts/refilter_all.py`：4 并发 × 10 个一批，在**云端**把 511 部重筛（约 99 秒），`scripts/merge_play.py` 合并进 `api/play.json`：
   - 电影每部最多 5 线路（同源 ≤2），剧集每部最多 3 线路；
   - **496/511 有源**（电影 299/311、剧集 197/200），比 v6 的 472 多 24 部；
   - 抽检 16 个源首条 m3u8 全部 200。
6. 重新部署，`tvbox-v7.json`，README/urls 同步。

→ 提交 `1141a3d`。

## 8. 扩充题材：军旅 / 抗战 / 谍战 / 革命历史（2026-12-31）

**用户**：再搜豆瓣国产「军旅」「抗战」「谍战」「革命历史」的电影和电视剧，加进片单。

**做法**：
1. 先改 `scripts/fetch_douban.py`：标签表加入 军旅/抗战/谍战/革命，清洗按来源标签放宽（标签即题材；「革命」要求类型含 战争/历史/传记），支持 `--extra` 增量合并。实测 PC 接口 `j/new_search_subjects` 高频会触发 `{"r":1,"msg":"检测到有异常请求…"}` 风控，翻页频繁中断，一页一退避太慢 → 放弃这条通道做新增题材。
2. 新增 `scripts/fetch_douban_tags.py`：改走豆瓣移动端选影视接口 `m.douban.com/rexxar/api/v2/{movie,tv}/recommend?tags=<题材>,中国大陆`，条目自带年份/地区/类型/评分/封面，**无需再查 abstract**，8 个标签组合（4 题材 × 电影/剧集）约 64 页、每页 1s 间隔，1.5 分钟抓完并缓存 `/tmp/douban_tags_raw.json`。
   - 豆瓣没有「革命历史」标签（返回 0 条），用「革命」近似。
   - 过滤：地区首项须为 中国大陆/中国香港/中国台湾（挡掉《碟中谍6》《谍影重重5》这类美国合拍）；剔除纪录片/真人秀/短片；剔除古装非战争剧（《风起陇西》《大宋少年志》）；剔除未来年份（《火蓝刀锋 2035》等豆瓣脏数据）；「革命」标签要求类型含战争/历史/传记（挡掉《让子弹飞》等借革命标签的喜剧/犯罪片）。
   - 与现有片单按豆瓣 id + 同名同年去重。
3. 合并：电影 311 → **394**（新增 85，后人工剔除 2 部短片 → +83）；剧集 200 → **464**（新增 264）。合计 **858**。
4. 播放源：先部署新片单（`/debug/refilter` 只认已上线片单里的 id，不部署会返回 `total:0`），再 `refilter_all.py --only-missing` 只筛缺源的 364 部（实际新增 349 + 旧缺源 15），87 秒解析 331 条，合并后 **826/858** 有源（电影 373/394、剧集 453/464）。
5. 重新部署 API，验证 6 组数量、新增条目详情（《潜伏》《觉醒年代》等带分集 m3u8）、搜索正常。仓配置未改（站点 api 没变），仍是 `tvbox-v7.json`。

**结果**：分组数量 电影 72/70/252，剧集 143/246/75。

## 9. 影视仓（YSC 6.2.19）adb 推送仓库（2026-12-31）

**用户**：影视仓 APK 的「仓库/线路推送」能不能走 adb 直接注入，免得每次开网页复制地址。

**结论**：能。影视仓启动后在进程内起 NanoHTTPD（9978，被占则递增到 9999），网页上的「推送」就是 `POST /action`（form-urlencoded）：
- 仓库/线路：`do=pushStore&pushStore_name=…&pushStore_url=…`（事件 `TYPE_STORE_PUSH=14`）
- 单条推送：`do=push&url=…`（`TYPE_PUSH_URL=9`）；直播源：`do=livePush&live_name=&live_address=`（`TYPE_LIVE_PUSH=15`）；搜索：`do=search&word=`

**关键发现**：
1. `pushStore` 由电视端「配置」弹窗消费，该弹窗不在前台时接口返回 `ok` 但事件被丢弃；所以要先点开「配置」（`uiautomator dump` 找 `配置` 按钮点击），再 `adb forward` + `curl` 注入。
2. 列表只显示 5 行，新仓库追加在最底部，需下滑验证；App 重启后仍在。重复推送会追加重复条目，不去重。
3. 盒子网络实测 `raw.githubusercontent.com:443` 超时（`cdn.jsdelivr.net`、`gh-proxy.org`、自建 API 域名可达），推送与仓内线路 URL 需用可达镜像（gh-proxy 支持 `main/` 和 `refs/heads/main/` 两种写法）。
4. APK 用 dex2c 壳（`assets/9a51d137.bin` + `libnc.so`），主业务类反编译不到，但 `x1/*` HTTP 服务与处理逻辑可读；`PushActivity` 不导出，`am start` 进不去。

**落地**：`tools/ysc_push.sh <device> "<仓库名>" "<多仓URL>"`（`tools/` 已 gitignore，不公开）。在实体盒子上验证：推送 → 列表出现 → 重启 App 仍存在 → 删除测试条目恢复原状。

## 10. 盒子保活/运维工具脱敏入库（2026-12-31）

**用户**：把自研 APK 等「所有的活」都放进 GitHub 仓库，并部署到 WSL 机器。

**做法**：
- 新增 `keepalive/`：`tsboot/v2/`（保活应用 2.2 源码 + `AdbMonitorTest` + `verify.py`）、`tsboot/v1/`（1.5 归档）、`ysc_push.sh`（影视仓 adb 推送）。
- **脱敏**：真实 tailnet IP 改为占位/环境变量（`KeeperService.OWN_VPN_IP_*` 留空、`verify.py` 读 `TSBOOT_DEVICES`、注释示例改 `<盒子IP>`）；`build.sh` 的签名口令改为 `TS_STORE_PASS` / `TS_KEY_PASS` 环境变量，keystore 路径 `TS_KEYSTORE`；v2 构建不再从 v1 脚本解析密码，改为可选 `TS_REF_APK` 校验证书。
- **不入库**：`*.keystore`、`*.jks`、`*.apk`、`*.idsig`、`keepalive/tsboot/**/build/` 加入 `.gitignore`；本机 `tools/tsboot` 签名材料与构建环境原样保留。
- **验证**：本机用 Android SDK + 本地 keystore 实跑 v1/v2 `build.sh` 通过（v2 含 JVM 单元测试与证书一致性校验）。
- AGENTS.md 红线 1、仓库结构、常见任务 5/6 同步更新；`keepalive/README.md` 与 `tsboot/v2/README.md` 重写为公开版说明。

**待办**：部署到 WSL（`home-pc` / 100.118.215.124，已可 SSH 直达，WSL2 Ubuntu，已装 docker/python3/git，未装 node、adb、tailscale）。

## 未完成 / 已知限制

- 32 部仍无源（21 电影 + 11 剧集，片单见 `AGENTS.md` / `docs/SOURCES.md`），靠详情页「快速搜索」兜底。
- 豆瓣「革命历史」无对应标签，用「革命」近似；新增题材里有少量无评分/冷门条目，排序在后。
- API 托管在 WorkBuddy，需保持在线；失效时在「设置—数据管理—应用」重新发布。
- 仓内 53 个 `csp_*Guard` 站点依赖第三方 jar（摸鱼线路），上游失效则这批站点不可用；首页动态站点不受影响。
