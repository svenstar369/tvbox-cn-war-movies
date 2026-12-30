#!/usr/bin/env python3
"""豆瓣「选影视」抓取 + 摘要清洗 → 片单 JSON。

用法:
  python3 scripts/fetch_douban.py movie                 # 全量（战争+军旅/抗战/谍战/革命）写 war-movies.json
  python3 scripts/fetch_douban.py tv                    # 全量写 war-tv.json
  python3 scripts/fetch_douban.py movie --extra         # 只抓新增标签，增量合并进现有 war-movies.json
  python3 scripts/fetch_douban.py tv --extra            # 同上（剧集）
  python3 scripts/fetch_douban.py tv --limit 5 --out /tmp/t.json   # 快速自测

口径:
  1. 列表: movie.douban.com/j/new_search_subjects，tags = 类型,题材,地区，多排序分页去重。
     - 战争（原有口径）：大陆/香港/台湾/华语
     - 新增题材：军旅、抗战、谍战、革命（豆瓣"革命历史"标签无结果，用"革命"近似）
  2. 详情: movie.douban.com/j/subject_abstract?subject_id=<id>，保留 region 属中国大陆/香港/台湾 且：
     - types 含「战争」；或
     - 来源标签含 军旅/抗战/谍战（标签即题材，地区过滤后直接收录）；或
     - 来源标签含「革命」且 types 含 战争/历史/传记（剔除借革命标签误入的喜剧/犯罪片）。
  3. 清洗标题里的 (年份)、U+200E 等字符；按评分降序、年份降序输出。

注意: 豆瓣接口有频率限制（触发后返回 r=1 "检测到有异常请求…"），list 请求间隔 1.2s，
abstract 并发 2、全局最小间隔 0.25s，失败指数退避；个人使用请勿提速。
"""
import argparse
import concurrent.futures
import json
import os
import random
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

UA_LIST = (
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 '
    '(KHTML, like Gecko) Chrome/120.0 Safari/537.36'
)
H_LIST = {'User-Agent': UA_LIST, 'Referer': 'https://movie.douban.com/'}
H_ABS = {'User-Agent': UA_LIST, 'Referer': 'https://movie.douban.com/'}

KINDS = {
    'movie': {
        'base_tags': ['电影,战争,中国大陆', '电影,战争,香港', '电影,战争,台湾'],
        'extra_tags': ['电影,军旅,中国大陆', '电影,抗战,中国大陆',
                       '电影,谍战,中国大陆', '电影,革命,中国大陆'],
        'max_start': 1000,
        'extra_max_start': 600,
        'sorts': ('T', 'S', 'R', 'U'),
        'extra_sorts': ('T', 'R'),
        'out': 'war-movies.json',
    },
    'tv': {
        'base_tags': ['电视剧,战争,中国大陆', '电视剧,战争,香港',
                      '电视剧,战争,台湾', '电视剧,战争,华语'],
        'extra_tags': ['电视剧,军旅,中国大陆', '电视剧,抗战,中国大陆',
                       '电视剧,谍战,中国大陆', '电视剧,革命,中国大陆'],
        'max_start': 400,
        'extra_max_start': 200,
        'sorts': ('T', 'S', 'R', 'U'),
        'extra_sorts': ('T', 'S', 'R'),
        'out': 'war-tv.json',
    },
}
CN_REGIONS = ('中国大陆', '中国香港', '中国台湾')
THEME_TAGS = {'军旅', '抗战', '谍战', '革命'}
REVOLUTION_TYPES = {'战争', '历史', '传记'}
LIST_SLEEP = 1.2          # 列表请求最小间隔（秒）
ABS_MIN_INTERVAL = 0.25   # 摘要请求全局最小间隔
ABS_WORKERS = 2

_rate_lock = threading.Lock()
_last_abs = [0.0]


def _throttle():
    with _rate_lock:
        wait = _last_abs[0] + ABS_MIN_INTERVAL - time.time()
        if wait > 0:
            time.sleep(wait)
        _last_abs[0] = time.time()


def fetch_list(tags, start, sort):
    q = urllib.parse.urlencode({'sort': sort, 'range': '0,10', 'tags': tags, 'start': start})
    url = 'https://movie.douban.com/j/new_search_subjects?' + q
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers=H_LIST)
            body = urllib.request.urlopen(req, timeout=20).read().decode()
            d = json.loads(body)
            if 'data' not in d:
                raise RuntimeError('豆瓣风控: %s' % str(d.get('msg'))[:60])
            return d
        except Exception as e:
            if attempt == 3:
                raise
            print('  list retry %d %s' % (attempt + 1, e), file=sys.stderr)
            time.sleep(5 * (attempt + 1) + random.random() * 2)
    raise RuntimeError('unreachable')


def fetch_abstract(subject_id):
    url = 'https://movie.douban.com/j/subject_abstract?subject_id=%s' % subject_id
    for attempt in range(4):
        _throttle()
        try:
            req = urllib.request.Request(url, headers=H_ABS)
            d = json.loads(urllib.request.urlopen(req, timeout=15).read().decode())
            if d.get('r') == 0:
                return d['subject']
            raise RuntimeError('豆瓣风控: %s' % str(d.get('msg'))[:60])
        except Exception as e:
            if attempt == 3:
                print('  abstract fail', subject_id, e, file=sys.stderr)
                return None
            time.sleep(5 * (attempt + 1) + random.random() * 2)
    return None


def collect_raw(kind, tags_list, max_start, sorts, limit=None, skip_ids=None):
    raw = {}
    for tags in tags_list:
        for sort in sorts:
            for start in range(0, max_start, 20):
                try:
                    d = fetch_list(tags, start, sort)
                except Exception as e:
                    print('  list err', tags, sort, start, e, file=sys.stderr)
                    break
                arr = d.get('data') or []
                if not arr:
                    break
                for x in arr:
                    sid = str(x['id'])
                    if skip_ids and sid in skip_ids:
                        continue
                    if sid not in raw:
                        x = dict(x)
                        x['_tags'] = set()
                        raw[sid] = x
                    raw[sid]['_tags'].add(tags.split(',')[1])
                if limit and len(raw) >= limit:
                    return raw
                if len(arr) < 20:
                    break
                time.sleep(LIST_SLEEP + random.random() * 0.4)
        print('  tag %s -> 累计候选 %d 条' % (tags, len(raw)), flush=True)
    return raw


def keep_subject(tagset, types, region):
    if not any(r in region for r in CN_REGIONS):
        return False
    t = set(types or [])
    if '战争' in t:
        return True
    if tagset & {'军旅', '抗战', '谍战'}:
        return True
    if '革命' in tagset and (t & REVOLUTION_TYPES):
        return True
    return False


def clean(kind, raw, skip_ids=None):
    ids = list(raw)
    abstracts = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=ABS_WORKERS) as ex:
        for i, s in enumerate(ex.map(fetch_abstract, ids)):
            if s is None:
                continue
            abstracts.append(s)
            if (i + 1) % 50 == 0:
                print('  abstract %d/%d' % (i + 1, len(ids)), flush=True)

    out = []
    for s in abstracts:
        sid = str(s['id'])
        if skip_ids and sid in skip_ids:
            continue
        region = str(s.get('region', ''))
        types = s.get('types') or []
        tagset = raw.get(sid, {}).get('_tags', set())
        if not keep_subject(tagset, types, region):
            continue
        title = s.get('title', '').replace('\u200e', '').replace('\u200f', '')
        title = re.sub(r'\s*\(\d{4}\)\s*$', '', title).strip()
        r = raw.get(sid, {})
        out.append({
            'id': sid,
            'title': title,
            'year': s.get('release_year', ''),
            'rate': s.get('rate', ''),
            'region': region,
            'types': types,
            'duration': s.get('duration', ''),
            'directors': s.get('directors', []),
            'actors': (s.get('actors') or [])[:8],
            'url': s.get('url', ''),
            'cover': r.get('cover', ''),
        })
    out.sort(key=lambda x: (-float(x['rate'] or 0),
                            -(int(x['year']) if str(x['year']).isdigit() else 0)))
    return out


def sort_items(items):
    items.sort(key=lambda x: (-float(x['rate'] or 0),
                              -(int(x['year']) if str(x['year']).isdigit() else 0)))
    return items


def write_json(path, items):
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(items, f, ensure_ascii=False, indent=1)
    print('写入', path, len(items))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('kind', choices=['movie', 'tv'])
    ap.add_argument('--extra', action='store_true', help='只抓新增标签并增量合并进现有文件')
    ap.add_argument('--limit', type=int, default=0, help='只抓前 N 条（自测用）')
    ap.add_argument('--out', default='', help='输出路径（默认写仓库 war-movies.json / war-tv.json）')
    args = ap.parse_args()

    cfg = KINDS[args.kind]
    out_path = args.out or os.path.join(ROOT, cfg['out'])
    existing = []
    if args.extra:
        if not os.path.exists(out_path):
            raise SystemExit('增量模式需要已有 ' + out_path)
        existing = json.load(open(out_path, encoding='utf-8'))
    skip_ids = {str(x['id']) for x in existing}
    print('已有 %d 条，%s' % (len(existing), '增量模式只抓新标签' if args.extra else '全量模式'))

    tags = cfg['extra_tags'] if args.extra else cfg['base_tags'] + cfg['extra_tags']
    max_start = cfg['extra_max_start'] if args.extra else cfg['max_start']
    sorts = cfg['extra_sorts'] if args.extra else cfg['sorts']

    raw = collect_raw(args.kind, tags, max_start, sorts, args.limit or None, skip_ids=skip_ids)
    print('新增候选去重后', len(raw), flush=True)
    added = clean(args.kind, raw, skip_ids=skip_ids)
    print('清洗后新增', len(added), flush=True)

    merged = existing + [x for x in added if str(x['id']) not in skip_ids]
    sort_items(merged)

    write_json(out_path, merged)
    if not args.out and not args.limit:
        api_path = os.path.join(ROOT, 'api', cfg['out'])
        write_json(api_path, merged)


if __name__ == '__main__':
    main()
