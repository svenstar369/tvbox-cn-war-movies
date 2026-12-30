#!/usr/bin/env python3
"""豆瓣「选影视」抓取 + 摘要清洗 → 片单 JSON。

用法:
  python3 scripts/fetch_douban.py movie                 # 写 war-movies.json（+ api/war-movies.json）
  python3 scripts/fetch_douban.py tv                    # 写 war-tv.json（+ api/war-tv.json）
  python3 scripts/fetch_douban.py tv --limit 5 --out /tmp/t.json   # 快速自测

口径:
  1. 列表: movie.douban.com/j/new_search_subjects，tags = 类型,战争,地区，多排序(T/S/R/U)分页去重。
  2. 详情: movie.douban.com/j/subject_abstract?subject_id=<id>，保留 region 属中国大陆/香港/台湾
     且 types 含「战争」的条目（剔除外国片与战争背景的非战争类型）。
  3. 清洗标题里的 (年份)、U+200E 等字符；按评分降序、年份降序输出。

注意: 豆瓣接口有频率限制，并发 6、单请求失败重试 3 次；个人使用请勿提速。
"""
import argparse
import concurrent.futures
import json
import os
import random
import re
import sys
import time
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
        'tags': ['电影,战争,中国大陆', '电影,战争,香港', '电影,战争,台湾'],
        'max_start': 1000,
        'out': 'war-movies.json',
    },
    'tv': {
        'tags': ['电视剧,战争,中国大陆', '电视剧,战争,香港', '电视剧,战争,台湾', '电视剧,战争,华语'],
        'max_start': 400,
        'out': 'war-tv.json',
    },
}
CN_REGIONS = ('中国大陆', '中国香港', '中国台湾')


def fetch_list(tags, start, sort):
    q = urllib.parse.urlencode({'sort': sort, 'range': '0,10', 'tags': tags, 'start': start})
    url = 'https://movie.douban.com/j/new_search_subjects?' + q
    req = urllib.request.Request(url, headers=H_LIST)
    return json.loads(urllib.request.urlopen(req, timeout=20).read().decode())


def fetch_abstract(subject_id):
    url = 'https://movie.douban.com/j/subject_abstract?subject_id=%s' % subject_id
    for _ in range(3):
        try:
            req = urllib.request.Request(url, headers=H_ABS)
            d = json.loads(urllib.request.urlopen(req, timeout=15).read().decode())
            if d.get('r') == 0:
                return d['subject']
        except Exception:
            pass
        time.sleep(0.6 + random.random())
    return None


def collect_raw(kind, limit=None):
    cfg = KINDS[kind]
    raw = {}
    for tags in cfg['tags']:
        for sort in ('T', 'S', 'R', 'U'):
            for start in range(0, cfg['max_start'], 20):
                try:
                    d = fetch_list(tags, start, sort)
                except Exception as e:
                    print('  list err', tags, sort, start, e, file=sys.stderr)
                    break
                arr = d.get('data') or []
                if not arr:
                    break
                for x in arr:
                    raw.setdefault(x['id'], dict(x, tags=tags))
                if limit and len(raw) >= limit:
                    return raw
                if len(arr) < 20:
                    break
                time.sleep(0.3)
        print('  tag %s -> %d 条' % (tags, len(raw)))
    return raw


def clean(kind, raw):
    ids = list(raw)
    abstracts = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        for i, s in enumerate(ex.map(fetch_abstract, ids)):
            if s is None:
                continue
            abstracts.append(s)
            if (i + 1) % 50 == 0:
                print('  abstract %d/%d' % (i + 1, len(ids)))

    out = []
    for s in abstracts:
        region = str(s.get('region', ''))
        types = s.get('types') or []
        if not any(r in region for r in CN_REGIONS):
            continue
        if '战争' not in types:
            continue
        title = s.get('title', '').replace('\u200e', '').replace('\u200f', '')
        title = re.sub(r'\s*\(\d{4}\)\s*$', '', title).strip()
        r = raw.get(s['id'], {})
        out.append({
            'id': s['id'],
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('kind', choices=['movie', 'tv'])
    ap.add_argument('--limit', type=int, default=0, help='只抓前 N 条（自测用）')
    ap.add_argument('--out', default='', help='输出路径（默认写仓库 war-movies.json / war-tv.json）')
    args = ap.parse_args()

    raw = collect_raw(args.kind, args.limit or None)
    print('列表去重后', len(raw))
    items = clean(args.kind, raw)
    print('清洗后', len(items))

    out_path = args.out or os.path.join(ROOT, KINDS[args.kind]['out'])
    with open(out_path, 'w', encoding='utf-8') as f:
        json.dump(items, f, ensure_ascii=False, indent=1)
    print('写入', out_path)

    # 同时同步到 api/（服务进程读取的数据副本）
    if not args.out and not args.limit:
        api_path = os.path.join(ROOT, 'api', KINDS[args.kind]['out'])
        with open(api_path, 'w', encoding='utf-8') as f:
            json.dump(items, f, ensure_ascii=False, indent=1)
        print('写入', api_path)


if __name__ == '__main__':
    main()
