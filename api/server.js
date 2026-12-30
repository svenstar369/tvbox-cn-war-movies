const http = require('http');
const fs = require('fs');
const path = require('path');

const PORT = process.env.PORT || 3000;
const movies = JSON.parse(fs.readFileSync(path.join(__dirname, 'war-movies.json'), 'utf8'));
let tvShows = [];
try { tvShows = JSON.parse(fs.readFileSync(path.join(__dirname, 'war-tv.json'), 'utf8')); } catch (e) { tvShows = []; }
const playFile = path.join(__dirname, 'play.json');
let playMap = {};
try { playMap = JSON.parse(fs.readFileSync(playFile, 'utf8')); } catch (e) { playMap = {}; }

const PAGE_SIZE = 20;

// 年代分组：电影 3 组 + 剧集 3 组
const GROUP_DEFS = [
  { name: '🎬电影·经典老片', kind: 'movie', min: 0, max: 1979 },
  { name: '🎬电影·80-90年代', kind: 'movie', min: 1980, max: 1999 },
  { name: '🎬电影·2000年后', kind: 'movie', min: 2000, max: 9999 },
  { name: '📺剧集·经典老剧', kind: 'tv', min: 0, max: 2009 },
  { name: '📺剧集·2010年代', kind: 'tv', min: 2010, max: 2019 },
  { name: '📺剧集·2020年后', kind: 'tv', min: 2020, max: 9999 },
];

function yearOf(m) {
  const y = parseInt(m.year, 10);
  return Number.isFinite(y) ? y : 0;
}

const groups = GROUP_DEFS.map(def => {
  const pool = def.kind === 'tv' ? tvShows : movies;
  const arr = pool.filter(m => {
    const y = yearOf(m);
    return y >= def.min && y <= def.max;
  });
  arr.sort((a, b) => (parseFloat(b.rate) || 0) - (parseFloat(a.rate) || 0) || yearOf(b) - yearOf(a));
  return { name: def.name, kind: def.kind, items: arr };
});

// 运行时兜底解析源（静态 play.json 未收录时按片名实时搜索）
const SOURCES = [
  ['非凡A', 'http://ffzy.tv/api.php/provide/vod'],
  ['非凡B', 'https://api.ffzyapi.com/api.php/provide/vod'],
  ['光速', 'https://api.guangsuapi.com/api.php/provide/vod'],
  ['巨量', 'https://api.juliang.live/api/provide/vod'],
  ['极速', 'https://jszyapicj.com/api.php/provide/vod'],
  ['红牛', 'https://www.hongniuzy2.com/api.php/provide/vod'],
  ['烂大街', 'https://www.huyaapi.com/api.php/provide/vod'],
  ['百度', 'https://api.apibdzy.com/api.php/provide/vod'],
  ['魔都A', 'https://caiji.moduapi.cc/api.php/provide/vod'],
  ['魔都B', 'https://www.mdzyapi.com/api.php/provide/vod'],
  ['速播', 'https://subocj.com/api.php/provide/vod'],
  ['豪华', 'https://hhzyapi.com/api.php/provide/vod'],
  ['360A', 'https://360zy.com/api.php/provide/vod'],
  ['360B', 'https://360zy.com/api.php/seaxml/vod'],
  ['金鹰A', 'https://jyzyapi.com/api.php/provide/vod'],
  ['金鹰B', 'https://jyzyapi.com/provide/vod'],
  ['量子', 'https://lzzyapi.com/api.php/provide/vod'],
  ['暴风A', 'https://apibfzy.com/api.php/provide/vod'],
  ['暴风B', 'https://bfzyapi.com/api.php/provide/vod'],
  ['ckzy', 'https://ckzy.me/api.php/provide/vod'],
  ['如意', 'https://cj.rytvapi.com/api.php/provide/vod/'],
];
const UA = 'Mozilla/5.0 (iPhone; CPU iPhone OS 15_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148';
const runtimeCache = new Map();

function normTitle(t) {
  return String(t || '').replace(/[\s·:：\-—/（）()《》\[\]【】.!！?？,，]/g, '').toLowerCase();
}

function pickMatch(list, title, kind) {
  const variants = [title];
  const first = String(title || '').split(/\s+/)[0];
  if (first && first !== title && first.length >= 2) variants.push(first);
  const nts = variants.map(normTitle);
  let best = null;
  for (const x of list) {
    const name = x.vod_name || '';
    if (name.includes('解说')) continue;
    const tn = String(x.type_name || '');
    if (kind === 'tv' && tn.includes('片') && !tn.includes('剧')) continue;
    if (kind === 'movie' && tn.includes('剧') && !tn.includes('片')) continue;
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

async function fetchSource(name, api, title, kind) {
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
      const hit = pickMatch(d.list || [], title, kind);
      if (hit) {
        const groups = extractPlay(hit, name);
        if (groups.length) return groups;
      }
    } catch (e) {
      return null;
    } finally {
      clearTimeout(timer);
    }
  }
  return null;
}

async function resolveRuntime(m, kind) {
  const key = String(m.id);
  if (playMap[key]) return playMap[key];
  if (runtimeCache.has(key)) return runtimeCache.get(key);
  const results = await Promise.all(SOURCES.map(([n, u]) => fetchSource(n, u, m.title, kind)));
  const maxGroups = kind === 'tv' ? 3 : 5;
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
      if (from.length >= maxGroups) break;
    }
    if (from.length >= maxGroups) break;
  }
  const entry = from.length ? { from: from.join('$$$'), url: url.join('$$$'), title: m.title } : null;
  runtimeCache.set(key, entry);
  return entry;
}

function toVod(m, gi, play) {
  const g = groups[gi];
  const p = play !== undefined ? play : playMap[String(m.id)] || null;
  return {
    vod_id: m.id,
    vod_name: m.title,
    type_id: gi + 1,
    type_name: g.name,
    vod_year: String(m.year || ''),
    vod_area: m.region || '',
    vod_score: String(m.rate || ''),
    vod_remarks: (m.rate ? m.rate + '分' : '') + (g.kind === 'tv' ? ' · 剧集' : ''),
    vod_pic: m.cover || '',
    vod_director: (m.directors || []).join('、'),
    vod_actor: (m.actors || []).join('、'),
    vod_content: [
      m.year ? m.year + '年' : '',
      m.region,
      (m.types || []).join('/'),
      m.rate ? '评分 ' + m.rate : '',
      m.duration,
      g.kind === 'tv' ? '类型：电视剧' : '类型：电影',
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
  return groups.map((g, i) => ({ type_id: i + 1, type_name: g.name }));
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
    return respond(res, {
      ok: true,
      movies: movies.length,
      tv: tvShows.length,
      total: movies.length + tvShows.length,
      groups: groups.map(g => ({ name: g.name, count: g.items.length })),
      pageSize: PAGE_SIZE,
      withPlay: Object.keys(playMap).length
    });
  }


  // 调试：按优先顺序重新筛选播放源（不读已缓存 play.json）
  if (url.pathname === '/debug/refilter') {
    const ids2 = (q.get('ids') || '').split(',').map(s => s.trim()).filter(Boolean);
    const maxG = Math.max(1, parseInt(q.get('max') || '5', 10) || 5);
    const targets = [];
    for (let gi = 0; gi < groups.length; gi++) {
      for (const m of groups[gi].items) {
        if (ids2.includes(String(m.id))) targets.push({ m, kind: groups[gi].kind });
      }
    }
    const out = {};
    await Promise.all(targets.map(async tgt => {
      const res2 = await Promise.all(SOURCES.map(([n, u]) => fetchSource(n, u, tgt.m.title, tgt.kind)));
      const from = []; const uu = []; const seen = new Set();
      for (const r of res2) {
        if (!r) continue;
        const g0 = r[0];
        if (!g0) continue;
        if (seen.has(g0[1])) continue;
        seen.add(g0[1]);
        from.push(g0[0]); uu.push(g0[1]);
        if (from.length >= maxG) break;
      }
      if (from.length) out[String(tgt.m.id)] = { title: tgt.m.title, from: from.join('$$$'), url: uu.join('$$$'), src: from };
    }));
    return respond(res, { total: targets.length, resolved: Object.keys(out).length, map: out });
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

  // 搜索（电影 + 剧集）
  const wd = (q.get('wd') || '').trim();
  if (wd) {
    const kw = wd.toLowerCase();
    const hit = [];
    for (let gi = 0; gi < groups.length; gi++) {
      for (const m of groups[gi].items) {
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
      for (const m of groups[gi].items) {
        if (want.includes(String(m.id))) targets.push({ m, gi, kind: groups[gi].kind });
      }
    }
    const plays = await Promise.all(targets.map(t => resolveRuntime(t.m, t.kind).catch(() => null)));
    const out = targets.map((t, i) => toVod(t.m, t.gi, plays[i]));
    return respond(res, { code: 1, msg: 'success', page: 1, pagecount: 1, limit: String(PAGE_SIZE), total: out.length, list: out });
  }

  // 分类列表
  if (ac === 'list') {
    return respond(res, {
      code: 1, msg: 'success', page: 1, pagecount: 1, limit: String(PAGE_SIZE),
      total: movies.length + tvShows.length, class: classList(), list: []
    });
  }

  // 分类内容（t = 1..6，pg = 页码）
  const t = parseInt(q.get('t') || '1', 10);
  const gi = Number.isFinite(t) && t >= 1 && t <= groups.length ? t - 1 : 0;
  const pg = Math.max(1, parseInt(q.get('pg') || '1', 10) || 1);
  const arr = groups[gi].items;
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
  console.log('war vod api listening on ' + PORT + ', movies=' + movies.length + ', tv=' + tvShows.length + ', groups=' + groups.length + ', withPlay=' + Object.keys(playMap).length);
});
