const http = require('http');
const fs = require('fs');
const path = require('path');

const PORT = process.env.PORT || 3000;
const movies = JSON.parse(fs.readFileSync(path.join(__dirname, 'war-movies.json'), 'utf8'));
const playFile = path.join(__dirname, 'play.json');
let playMap = {};
try { playMap = JSON.parse(fs.readFileSync(playFile, 'utf8')); } catch (e) { playMap = {}; }

const GROUP_SIZE = 40;
const PAGE_SIZE = 20;
const groups = [];
for (let i = 0; i < movies.length; i += GROUP_SIZE) groups.push(movies.slice(i, i + GROUP_SIZE));

// 运行时兜底解析源（静态 play.json 未收录时按片名实时搜索）
const SOURCES = [
  ['非凡', 'https://api.ffzyapi.com/api.php/provide/vod/'],
  ['如意', 'https://cj.rytvapi.com/api.php/provide/vod/'],
  ['红牛', 'https://www.hongniuzy2.com/api.php/provide/vod/'],
  ['百度', 'https://api.apibdzy.com/api.php/provide/vod/'],
  ['光速', 'https://api.guangsuapi.com/api.php/provide/vod/'],
  ['360', 'https://360zy.com/api.php/provide/vod/'],
  ['量子', 'https://cj.lziapi.com/api.php/provide/vod/'],
  ['金鹰', 'https://jyzyapi.com/api.php/provide/vod/'],
  ['电影天堂', 'https://caiji.dyttzyapi.com/api.php/provide/vod/'],
  ['暴风', 'https://bfzyapi.com/api.php/provide/vod/'],
  ['樱花', 'https://m3u8.apiyhzy.com/api.php/provide/vod/'],
  ['速播', 'https://subocaiji.com/api.php/provide/vod/'],
  ['极速', 'https://jszyapi.com/api.php/provide/vod/'],
  ['天空', 'http://m3u8.tiankongapi.com/api.php/provide/vod/'],
  ['卧龙', 'https://collect.wolongzyw.com/api.php/provide/vod/'],
  ['暴风2', 'https://api.bfzyapi.com/api.php/provide/vod/'],
  ['如意3', 'https://bycj.rytvapi.com/api.php/provide/vod/'],
  ['红牛2', 'https://api.hongniuzy2.com/api.php/provide/vod/'],
  ['360备用', 'https://api.360zy.com/api.php/provide/vod/'],
  ['奥斯卡', 'https://api.1080zyku.com/inc/api.php'],
  ['海外看', 'https://haiwaikan.com/api.php/provide/vod'],
  ['快帆', 'https://api.kuaifan.tv/api.php/provide/vod'],
  ['索尼', 'https://suoniapi.com/api.php/provide/vod'],
  ['乐视', 'https://leshiapi.com/api.php/provide/vod'],
  ['快车', 'https://caiji.kczyapi.com/api.php/provide/vod/'],
  ['优之', 'https://api.yzzy-api.com/inc/apijson.php'],
  ['优质', 'https://api.1080zyapi.com/api.php/provide/vod/'],
  ['猫台', 'https://api.maotaizy.cc/api.php/provide/vod/'],
  ['新浪', 'https://api.xinlangapi.com/api.php/provide/vod/'],
  ['旺旺', 'https://api.wwzy.tv/api.php/provide/vod/'],
  ['海盗', 'https://api.hhzyapi.com/api.php/provide/vod/'],
];
const UA = 'Mozilla/5.0 (iPhone; CPU iPhone OS 15_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148';
const runtimeCache = new Map();

function normTitle(t) {
  return String(t || '').replace(/[\s·:：\-—/（）()《》\[\]【】.!！?？,，]/g, '').toLowerCase();
}

function pickMatch(list, title) {
  const variants = [title];
  const first = String(title || '').split(/\s+/)[0];
  if (first && first !== title && first.length >= 2) variants.push(first);
  const nts = variants.map(normTitle);
  let best = null;
  for (const x of list) {
    const name = x.vod_name || '';
    if (name.includes('解说')) continue;
    const nn = normTitle(name);
    if (nts.includes(nn)) return x;
    if (!best && nts.some(nt => nn.startsWith(nt) && nn.length - nt.length <= 2)) best = x;
  }
  return best;
}

function extractPlay(item, label) {
  const froms = String(item.vod_play_from || '').split('$$$');
  const urls = String(item.vod_play_url || '').split('$$$');
  const out = [];
  for (let i = 0; i < froms.length && i < urls.length; i++) {
    const u = urls[i].trim();
    if (!u || !u.includes('$')) continue;
    if (!/\.(m3u8|mp4)(\?|$)/i.test(u)) continue;
    out.push([label, u]);
  }
  return out;
}

async function fetchSource(name, api, title) {
  const variants = [title];
  const first = title.split(/\s+/)[0];
  if (first && first !== title && first.length >= 2) variants.push(first);
  for (const wd of variants) {
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), 5000);
    try {
      const r = await fetch(api + '?ac=videolist&wd=' + encodeURIComponent(wd), {
        headers: { 'User-Agent': UA },
        signal: ctrl.signal,
      });
      const d = await r.json();
      const hit = pickMatch(d.list || [], title);
      if (hit) {
        const groups = extractPlay(hit, name);
        if (groups.length) return groups;
      }
    } catch (e) {
      // 该源失败则直接放弃
      return null;
    } finally {
      clearTimeout(timer);
    }
  }
  return null;
}

async function resolveRuntime(m) {
  const key = String(m.id);
  if (playMap[key]) return playMap[key];
  if (runtimeCache.has(key)) return runtimeCache.get(key);
  const results = await Promise.all(SOURCES.map(([n, u]) => fetchSource(n, u, m.title)));
  const seen = new Set();
  const from = [];
  const url = [];
  for (const r of results) {
    if (!r) continue;
    for (const [label, u] of r) {
      if (seen.has(u)) continue;
      seen.add(u);
      from.push(label);
      url.push(u);
      if (from.length >= 5) break;
    }
    if (from.length >= 5) break;
  }
  const entry = from.length ? { from: from.join('$$$'), url: url.join('$$$'), title: m.title } : null;
  runtimeCache.set(key, entry);
  return entry;
}

function typeName(gi) {
  return '国产战争片 ' + (gi + 1) + '/' + groups.length;
}

function toVod(m, gi, play) {
  const p = play !== undefined ? play : playMap[String(m.id)] || null;
  return {
    vod_id: m.id,
    vod_name: m.title,
    type_id: gi + 1,
    type_name: typeName(gi),
    vod_year: String(m.year || ''),
    vod_area: m.region || '',
    vod_score: String(m.rate || ''),
    vod_remarks: m.rate ? m.rate + '分' : '',
    vod_pic: m.cover || '',
    vod_director: (m.directors || []).join('、'),
    vod_actor: (m.actors || []).join('、'),
    vod_content: [
      m.year ? m.year + '年' : '',
      m.region,
      (m.types || []).join('/'),
      m.rate ? '评分 ' + m.rate : '',
      m.duration,
      m.directors && m.directors.length ? '导演：' + m.directors.join('、') : '',
      m.actors && m.actors.length ? '主演：' + m.actors.join('、') : '',
      m.url ? '豆瓣：' + m.url : ''
    ].filter(Boolean).join('｜'),
    vod_play_from: p ? p.from : '',
    vod_play_url: p ? p.url : '',
    vod_time: new Date().toISOString().slice(0, 10)
  };
}

function classList() {
  return groups.map((g, i) => ({ type_id: i + 1, type_name: typeName(i) }));
}

function respond(res, obj) {
  const body = JSON.stringify(obj);
  res.writeHead(200, {
    'Content-Type': 'application/json; charset=utf-8',
    'Access-Control-Allow-Origin': '*',
    'Cache-Control': 'no-cache'
  });
  res.end(body);
}

const server = http.createServer(async (req, res) => {
  const url = new URL(req.url, 'http://localhost');
  const q = url.searchParams;
  const ac = q.get('ac') || '';

  // 健康检查
  if (url.pathname === '/' && !ac) {
    return respond(res, { ok: true, total: movies.length, groups: groups.length, pageSize: PAGE_SIZE, withPlay: Object.keys(playMap).length });
  }

  // 调试：查看各上游源可达性
  if (url.pathname === '/debug/sources') {
    const wd = q.get('wd') || '大决战之辽沈战役';
    const results = await Promise.all(SOURCES.map(async ([name, api]) => {
      const ctrl = new AbortController();
      const timer = setTimeout(() => ctrl.abort(), 6000);
      try {
        const r = await fetch(api + '?ac=videolist&wd=' + encodeURIComponent(wd), { headers: { 'User-Agent': UA }, signal: ctrl.signal });
        const d = await r.json();
        const hit = pickMatch(d.list || [], wd);
        return { name, status: r.status, count: (d.list || []).length, hit: !!hit, play: hit ? extractPlay(hit, name).length : 0 };
      } catch (e) {
        return { name, error: String(e && e.message || e).slice(0, 80) };
      } finally { clearTimeout(timer); }
    }));
    return respond(res, { wd, results });
  }

  // 搜索
  const wd = (q.get('wd') || '').trim();
  if (wd) {
    const kw = wd.toLowerCase();
    const hit = [];
    for (let gi = 0; gi < groups.length; gi++) {
      for (const m of groups[gi]) {
        const hay = [m.title, (m.directors || []).join(' '), (m.actors || []).join(' '), m.year, m.region].join(' ').toLowerCase();
        if (hay.includes(kw)) hit.push(toVod(m, gi));
      }
    }
    return respond(res, { code: 1, msg: 'success', page: 1, pagecount: 1, limit: String(PAGE_SIZE), total: hit.length, list: hit });
  }

  // 详情（静态未收录播放源时，实时向上游源解析并缓存）
  const ids = (q.get('ids') || '').trim();
  if (ids) {
    const want = ids.split(',').map(s => s.trim()).filter(Boolean);
    const targets = [];
    for (let gi = 0; gi < groups.length; gi++) {
      for (const m of groups[gi]) {
        if (want.includes(String(m.id))) targets.push({ m, gi });
      }
    }
    const plays = await Promise.all(targets.map(t => resolveRuntime(t.m).catch(() => null)));
    const out = targets.map((t, i) => toVod(t.m, t.gi, plays[i]));
    return respond(res, { code: 1, msg: 'success', page: 1, pagecount: 1, limit: String(PAGE_SIZE), total: out.length, list: out });
  }

  // 分类/首页
  if (ac === 'list') {
    return respond(res, { code: 1, msg: 'success', page: 1, pagecount: 1, limit: String(PAGE_SIZE), total: movies.length, class: classList(), list: [] });
  }

  const t = parseInt(q.get('t') || '1', 10);
  const gi = Number.isFinite(t) && t >= 1 && t <= groups.length ? t - 1 : 0;
  const pg = Math.max(1, parseInt(q.get('pg') || '1', 10) || 1);
  const arr = groups[gi];
  const pagecount = Math.max(1, Math.ceil(arr.length / PAGE_SIZE));
  const start = (pg - 1) * PAGE_SIZE;
  const list = arr.slice(start, start + PAGE_SIZE).map(m => toVod(m, gi));

  return respond(res, {
    code: 1,
    msg: 'success',
    page: pg,
    pagecount,
    limit: String(PAGE_SIZE),
    total: arr.length,
    class: classList(),
    list
  });
});

server.listen(PORT, '0.0.0.0', () => {
  console.log('war vod api listening on ' + PORT + ', movies=' + movies.length + ', groups=' + groups.length + ', withPlay=' + Object.keys(playMap).length);
});
