const http = require('http');
const fs = require('fs');
const path = require('path');

const PORT = process.env.PORT || 3000;
const movies = JSON.parse(fs.readFileSync(path.join(__dirname, 'war-movies.json'), 'utf8'));

const GROUP_SIZE = 40;
const PAGE_SIZE = 20;
const groups = [];
for (let i = 0; i < movies.length; i += GROUP_SIZE) groups.push(movies.slice(i, i + GROUP_SIZE));

function typeName(gi) {
  return '国产战争片 ' + (gi + 1) + '/' + groups.length;
}

function toVod(m, gi) {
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
    vod_play_from: '',
    vod_play_url: '',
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

const server = http.createServer((req, res) => {
  const url = new URL(req.url, 'http://localhost');
  const q = url.searchParams;
  const ac = q.get('ac') || '';

  // 健康检查
  if (url.pathname === '/' && !ac) {
    return respond(res, { ok: true, total: movies.length, groups: groups.length, pageSize: PAGE_SIZE });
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

  // 详情
  const ids = (q.get('ids') || '').trim();
  if (ids) {
    const want = ids.split(',').map(s => s.trim()).filter(Boolean);
    const out = [];
    for (let gi = 0; gi < groups.length; gi++) {
      for (const m of groups[gi]) {
        if (want.includes(String(m.id))) out.push(toVod(m, gi));
      }
    }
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
  console.log('war vod api listening on ' + PORT + ', movies=' + movies.length + ', groups=' + groups.length);
});
