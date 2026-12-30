#!/usr/bin/env python3
"""离线预解析播放源：按片名并发查询公开苹果CMS 采集源 → 写入 api/play.json。

用法:
  python3 scripts/resolve_play.py movie [--max-groups 5] [--workers 16]
  python3 scripts/resolve_play.py tv    [--max-groups 3] [--workers 16]

说明:
  - 片单来自 war-movies.json / war-tv.json，源列表为按优先级排好的 21 个采集接口
    （线上服务 api/server.js 的 SOURCES 与此保持一致；改这里也要同步改 server.js）。
  - 匹配规则: 标题归一化（去空格标点）后精确相等；或前缀匹配且长度差 ≤ 2；跳过含「解说」的条目；
    剧集要求 type_name 含「剧」且不含「片」，电影反之。
  - 只保留 .m3u8/.mp4 直链（需要网页解析器的采集线路丢弃）；电影每部最多 max-groups 条线路
    （同一源最多 2 条），剧集每个源取 1 条（含完整分集串）。
  - 结果与已有 api/play.json 合并（新结果覆盖同 id），不会丢掉上次解析到的条目。

历史: 这是 v5/v6 阶段的解析脚本（7 源版本）。v7 起改为调用云端 /debug/refilter
（见 scripts/refilter_all.py）批量重筛，本脚本保留用于本地/离线补跑。
"""
import argparse
import concurrent.futures
import json
import os
import re
import subprocess
import time
import urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

UA = 'Mozilla/5.0 (iPhone; CPU iPhone OS 15_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148'

# 与 api/server.js 中 SOURCES 同序：排前面的优先
SOURCES = [
    ('非凡A', 'http://ffzy.tv/api.php/provide/vod'),
    ('非凡B', 'https://api.ffzyapi.com/api.php/provide/vod'),
    ('光速', 'https://api.guangsuapi.com/api.php/provide/vod'),
    ('巨量', 'https://api.juliang.live/api/provide/vod'),
    ('极速', 'https://jszyapicj.com/api.php/provide/vod'),
    ('红牛', 'https://www.hongniuzy2.com/api.php/provide/vod'),
    ('烂大街', 'https://www.huyaapi.com/api.php/provide/vod'),
    ('百度', 'https://api.apibdzy.com/api.php/provide/vod'),
    ('魔都A', 'https://caiji.moduapi.cc/api.php/provide/vod'),
    ('魔都B', 'https://www.mdzyapi.com/api.php/provide/vod'),
    ('速播', 'https://subocj.com/api.php/provide/vod'),
    ('豪华', 'https://hhzyapi.com/api.php/provide/vod'),
    ('360A', 'https://360zy.com/api.php/provide/vod'),
    ('360B', 'https://360zy.com/api.php/seaxml/vod'),
    ('金鹰A', 'https://jyzyapi.com/api.php/provide/vod'),
    ('金鹰B', 'https://jyzyapi.com/provide/vod'),
    ('量子', 'https://lzzyapi.com/api.php/provide/vod'),
    ('暴风A', 'https://apibfzy.com/api.php/provide/vod'),
    ('暴风B', 'https://bfzyapi.com/api.php/provide/vod'),
    ('ckzy', 'https://ckzy.me/api.php/provide/vod'),
    ('如意', 'https://cj.rytvapi.com/api.php/provide/vod/'),
]

NORM_RE = re.compile(r'[\s·:：\-—/（）()《》\[\]【】.!！?？,，\u200e\u200f]')


def norm(t):
    return NORM_RE.sub('', t or '').lower()


def variants(title):
    vs = [title]
    t = re.split(r'\s{2,}', title)[0].strip()
    if t != title:
        vs.append(t)
    t2 = title.split(' ')[0].strip()
    if t2 and t2 not in vs and len(t2) >= 2:
        vs.append(t2)
    t3 = re.sub(r'[（(].*?[)）]', '', title).strip()
    if t3 and t3 not in vs:
        vs.append(t3)
    return vs


def query(src, wd):
    url = src + '?ac=videolist&wd=' + urllib.parse.quote(wd)
    try:
        r = subprocess.run(['curl', '-sSL', '--max-time', '10', '-A', UA, url],
                           capture_output=True, timeout=14)
        return json.loads(r.stdout.decode('utf-8', 'ignore')).get('list') or []
    except Exception:
        return None


def is_tv_item(x):
    tn = str(x.get('type_name', ''))
    if '片' in tn and '剧' not in tn:
        return False
    if '解说' in str(x.get('vod_name', '')):
        return False
    return True


def pick(lst, title, kind):
    nt = norm(title)
    best = None
    for x in lst:
        name = x.get('vod_name', '') or ''
        if '解说' in name:
            continue
        if kind == 'tv' and not is_tv_item(x):
            continue
        if kind == 'movie' and ('剧' in str(x.get('type_name', '')) and '片' not in str(x.get('type_name', ''))):
            continue
        nn = norm(name)
        if nn == nt:
            return x
        if best is None and nn.startswith(nt) and len(nn) - len(nt) <= 2:
            best = x
    return best


def resolve(m, kind, max_groups):
    got = []
    seen = set()
    per = {}
    for sname, src in SOURCES:
        hit = None
        for wd in variants(m['title']):
            lst = query(src, wd)
            if not lst:
                continue
            hit = pick(lst, m['title'], kind)
            if hit:
                break
        if not hit:
            continue
        fr = str(hit.get('vod_play_from', '') or '')
        ur = str(hit.get('vod_play_url', '') or '')
        if not ur:
            continue
        frs = fr.split('$$$')
        urs = ur.split('$$$')
        for i in range(min(len(frs), len(urs))):
            u = urs[i].strip()
            if not u or '$' not in u:
                continue
            if not re.search(r'\.(m3u8|mp4)(\?|$)', u, re.I):
                continue
            if u in seen:
                continue
            if kind == 'movie':
                per[sname] = per.get(sname, 0) + 1
                if per[sname] > 2:
                    break  # 同一源最多 2 条线路
            seen.add(u)
            got.append((sname, u))
            break  # 每个源取第一条 m3u8 线路：电影为单片地址，剧集为含全部分集的串
        if len(got) >= max_groups:
            break
    if not got:
        return m['id'], None
    got = got[:max_groups]
    return m['id'], {
        'from': '$$$'.join(x[0] for x in got),
        'url': '$$$'.join(x[1] for x in got),
        'title': m['title'],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('kind', choices=['movie', 'tv'])
    ap.add_argument('--max-groups', type=int, default=0)
    ap.add_argument('--workers', type=int, default=16)
    ap.add_argument('--limit', type=int, default=0, help='只处理前 N 部（自测用，不写回）')
    args = ap.parse_args()

    kind = args.kind
    max_groups = args.max_groups or (3 if kind == 'tv' else 5)
    src_json = os.path.join(ROOT, 'war-tv.json' if kind == 'tv' else 'war-movies.json')
    movies = json.load(open(src_json, encoding='utf-8'))
    if args.limit:
        movies = movies[:args.limit]

    res = {}
    miss = []
    t0 = time.time()

    def work(m):
        return m, resolve(m, kind, max_groups)

    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as ex:
        for m, (mid, r) in ex.map(work, movies):
            if r:
                res[str(mid)] = r
            else:
                miss.append(m['title'])

    print('resolved %d/%d in %.1fs' % (len(res), len(movies), time.time() - t0))
    if miss:
        print('无源:', '、'.join(miss))

    if args.limit:
        print('limit 模式，不写回 api/play.json')
        return
    play_path = os.path.join(ROOT, 'api', 'play.json')
    merged = {}
    if os.path.exists(play_path):
        try:
            merged = json.load(open(play_path, encoding='utf-8'))
        except Exception:
            merged = {}
    merged.update(res)
    json.dump(merged, open(play_path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('写入 %s（共 %d 条）' % (play_path, len(merged)))


if __name__ == '__main__':
    main()
