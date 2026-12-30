#!/usr/bin/env python3
"""按题材标签（军旅/抗战/谍战/革命）增量抓豆瓣条目，合并进 war-movies.json / war-tv.json。

用法:
  python3 scripts/fetch_douban_tags.py --dry-run     # 只抓取+打印新增清单，不写文件
  python3 scripts/fetch_douban_tags.py               # 抓取并合并（同时写 api/ 副本）
  python3 scripts/fetch_douban_tags.py --kinds tv    # 只做剧集

数据源:
  豆瓣移动端选影视接口 m.douban.com/rexxar/api/v2/{movie,tv}/recommend?tags=<题材>,中国大陆
  （比 PC 的 j/new_search_subjects 抗风控，条目自带 year/地区/类型/评分/封面，无需再查 abstract；
   PC 接口触发风控时返回 {"r":1,"msg":"检测到有异常请求…"}，重试退避也慢，所以新增题材走这里。）

口径:
  1. 只收地区含 中国大陆/中国香港/中国台湾 的条目。
  2. 收录规则:
     - types 含「战争」；或
     - 来源标签含 军旅/抗战/谍战（标签即题材）；或
     - 来源标签含「革命」且 types 含 战争/历史/传记（剔除借革命标签误入的喜剧/犯罪片）。
  3. 与现有片单按豆瓣 id 去重，合并后按 评分降序、年份降序 排序。

注意:
  - 豆瓣"革命历史"标签无结果，用"革命"近似；"军旅/抗战/谍战"是有效标签。
  - 推荐接口单标签最多返回 150 条（start 0..140）；单请求间隔 1s，失败重试 3 次。
  - 每部电影/剧集仍只按标题+年份出现在一个分组的年代筛选里，由 api/server.js 按年份自动归组。
"""
import argparse
import json
import os
import random
import re
import sys
import time
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

UA = ('Mozilla/5.0 (iPhone; CPU iPhone OS 15_0 like Mac OS X) AppleWebKit/605.1.15 '
      '(KHTML, like Gecko) Version/15.0 Mobile/15E148 Safari/604.1')
HEADERS = {'User-Agent': UA, 'Referer': 'https://m.douban.com/'}

THEMES = ['军旅', '抗战', '谍战', '革命']
CN_REGIONS = ('中国大陆', '中国香港', '中国台湾')
REVOLUTION_TYPES = {'战争', '历史', '传记'}
NON_DRAMA_TYPES = {'纪录片', '短片', '真人秀', '脱口秀', '舞台艺术', '动画', '音乐'}
TYPE_VOCAB = {
    '剧情', '喜剧', '动作', '爱情', '科幻', '动画', '悬疑', '惊悚', '恐怖', '犯罪',
    '同性', '音乐', '歌舞', '历史', '战争', '传记', '冒险', '灾难', '武侠', '古装',
    '运动', '家庭', '儿童', '纪录片', '短片', '真人秀', '奇幻', '情色', '西部',
    '黑色电影', '脱口秀', '舞台艺术', '戏曲', '荒诞', '鬼怪',
}
MAX_YEAR = 2026
OUT = {'movie': 'war-movies.json', 'tv': 'war-tv.json'}
MAX_TOTAL = 150
PAGE = 20
SLEEP = 1.0


def fetch_page(kind, theme, start):
    q = urllib.parse.urlencode({'tags': theme + ',中国大陆', 'start': start,
                                'count': PAGE, 'refresh': 0})
    url = 'https://m.douban.com/rexxar/api/v2/%s/recommend?%s' % (kind, q)
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            d = json.loads(urllib.request.urlopen(req, timeout=20).read().decode())
            if 'items' not in d:
                raise RuntimeError('bad resp: %s' % str(d)[:100])
            return d
        except Exception as e:
            if attempt == 2:
                print('  err', kind, theme, start, e, file=sys.stderr)
                return None
            time.sleep(3 * (attempt + 1) + random.random())
    return None


def collect(cache=None):
    """返回 {'movie': {id: [item, themes]}, 'tv': {...}}；cache 文件存在则直接读。"""
    if cache and os.path.exists(cache):
        raw = json.load(open(cache, encoding='utf-8'))
        return {k: {sid: (v[0], set(v[1])) for sid, v in d.items()} for k, d in raw.items()}
    res = {'movie': {}, 'tv': {}}
    for kind in ('movie', 'tv'):
        for theme in THEMES:
            got = 0
            for start in range(0, MAX_TOTAL, PAGE):
                d = fetch_page(kind, theme, start)
                if not d:
                    break
                items = d.get('items') or []
                if not items:
                    break
                for it in items:
                    sid = str(it['id'])
                    if sid not in res[kind]:
                        res[kind][sid] = [it, set()]
                    res[kind][sid][1].add(theme)
                    got += 1
                if len(items) < PAGE:
                    break
                time.sleep(SLEEP + random.random() * 0.3)
            print('  %s %s -> %d（本地去重后 %d）' % (kind, theme, got, len(res[kind])), flush=True)
    if cache:
        json.dump({k: {sid: [v[0], sorted(v[1])] for sid, v in d.items()} for k, d in res.items()},
                  open(cache, 'w', encoding='utf-8'), ensure_ascii=False)
    return {k: {sid: (v[0], set(v[1])) for sid, v in d.items()} for k, d in res.items()}


def parse_types(parts):
    """card_subtitle 偶尔缺字段（导演顶到类型位），用类型词表判定。"""
    if len(parts) > 2 and parts[2] and all(p in TYPE_VOCAB for p in parts[2].split()):
        return parts[2].split(), 3
    return [], 2


def parse_item(kind, it, themes):
    sub = str(it.get('card_subtitle') or '')
    parts = [p.strip() for p in sub.split(' / ')]
    year = str(it.get('year') or (parts[0] if parts else '')).strip()
    regions = parts[1].split() if len(parts) > 1 else []
    types, nxt = parse_types(parts)
    directors = parts[nxt].split() if len(parts) > nxt else []
    actors = parts[nxt + 1].split() if len(parts) > nxt + 1 else []

    # 地区第一项必须是华语地区（挡掉《碟中谍》《谍影重重》这类美国合拍片）
    if not regions or regions[0] not in CN_REGIONS:
        return None
    if year.isdigit() and int(year) > MAX_YEAR:
        return None
    type_set = set(types)
    if type_set & {'纪录片', '真人秀', '短片'}:
        return None
    if type_set and type_set <= NON_DRAMA_TYPES:
        return None
    if '古装' in type_set and '战争' not in type_set:
        return None
    if '战争' in type_set:
        pass
    elif themes & {'军旅', '抗战', '谍战'}:
        pass
    elif '革命' in themes and (type_set & REVOLUTION_TYPES):
        pass
    else:
        return None

    title = str(it.get('title') or '').replace('\u200e', '').replace('\u200f', '')
    title = re.sub(r'\s*\(\d{4}\)\s*$', '', title).strip()
    rating = it.get('rating') or {}
    rate = rating.get('value')
    rate = '' if rate in (None, 0) else ('%.1f' % float(rate))
    pic = it.get('pic') or {}
    sid = str(it['id'])
    return {
        'id': sid,
        'title': title,
        'year': year,
        'rate': rate,
        'region': ' '.join(regions),
        'types': types,
        'duration': '',
        'directors': directors,
        'actors': actors[:8],
        'url': 'https://movie.douban.com/subject/%s/' % sid,
        'cover': pic.get('large') or pic.get('normal') or '',
        '_themes': sorted(themes),
    }


def item_key(x):
    return (-float(x['rate'] or 0),
            -(int(x['year']) if str(x['year']).isdigit() else 0))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dry-run', action='store_true', help='只打印新增清单，不写文件')
    ap.add_argument('--kinds', default='movie,tv')
    ap.add_argument('--cache', default='/tmp/douban_tags_raw.json', help='原始抓取缓存（便于调整过滤重跑）')
    args = ap.parse_args()
    kinds = [k.strip() for k in args.kinds.split(',') if k.strip() in OUT]

    raw = collect(args.cache)
    for kind in kinds:
        path = os.path.join(ROOT, OUT[kind])
        existing = json.load(open(path, encoding='utf-8'))
        old_ids = {str(x['id']) for x in existing}
        # 同名同年的条目标题也视为重复（避免豆瓣重复条目混入）
        old_names = {(x['title'], str(x['year'])) for x in existing}

        added, dropped = [], []
        for sid, (it, themes) in raw[kind].items():
            if sid in old_ids:
                continue
            x = parse_item(kind, it, themes)
            if not x:
                continue
            if (x['title'], str(x['year'])) in old_names:
                dropped.append(x)
                continue
            added.append(x)
        added.sort(key=item_key)
        print('\n== %s: 已有 %d，新增 %d（同名同年跳过 %d）' % (kind, len(existing), len(added), len(dropped)))
        for x in added:
            print('  + [%s] %s (%s) %s | %s | %s' % (
                '/'.join(x['_themes']), x['title'], x['year'], x['rate'] or '-',
                '/'.join(x['types']), x['region']))
        if args.dry_run:
            continue
        for x in added:
            x.pop('_themes', None)
        merged = existing + added
        merged.sort(key=item_key)
        for p in (path, os.path.join(ROOT, 'api', OUT[kind])):
            with open(p, 'w', encoding='utf-8') as f:
                json.dump(merged, f, ensure_ascii=False, indent=1)
            print('写入', p, len(merged))


if __name__ == '__main__':
    main()
