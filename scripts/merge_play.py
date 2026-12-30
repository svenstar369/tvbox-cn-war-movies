#!/usr/bin/env python3
"""把一次重筛结果合并进 api/play.json，并打印覆盖率/来源分布/仍无源片单。

用法:
  python3 scripts/merge_play.py /tmp/refilter_all.json

合并策略: 以新结果为准覆盖同 id，旧条目保留（只用新结果做加法，避免某次源抖动导致覆盖率下降）。
"""
import argparse
import collections
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('refilter', nargs='?', default='/tmp/refilter_all.json')
    ap.add_argument('--play', default=os.path.join(ROOT, 'api', 'play.json'))
    args = ap.parse_args()

    new = json.load(open(args.refilter, encoding='utf-8'))
    old = {}
    if os.path.exists(args.play):
        old = json.load(open(args.play, encoding='utf-8'))
    mv = json.load(open(os.path.join(ROOT, 'war-movies.json'), encoding='utf-8'))
    tv = json.load(open(os.path.join(ROOT, 'war-tv.json'), encoding='utf-8'))

    titles = {str(m['id']): m['title'] for m in mv + tv}
    kind = {str(m['id']): 'movie' for m in mv}
    kind.update({str(m['id']): 'tv' for m in tv})

    merged = dict(old)
    merged.update(new)

    miss = [i for i in titles if i not in merged]
    miss_mv = [i for i in miss if kind[i] == 'movie']
    miss_tv = [i for i in miss if kind[i] == 'tv']

    print('本次重筛 %d | 旧 %d | 合并后 %d / %d' % (len(new), len(old), len(merged), len(titles)))
    print('覆盖: 电影 %d/%d, 剧集 %d/%d' % (
        sum(1 for i in titles if kind[i] == 'movie' and i in merged), len(mv),
        sum(1 for i in titles if kind[i] == 'tv' and i in merged), len(tv)))
    cnt = collections.Counter()
    for v in merged.values():
        for f in v['from'].split('$$$'):
            cnt[f] += 1
    print('来源分布:', dict(cnt.most_common()))
    if miss:
        names = '、'.join(titles[i] for i in miss[:30]) + (' 等' if len(miss) > 30 else '')
        print('仍无源 %d 部: %s' % (len(miss), names))
        print('  (电影 %d, 剧集 %d)' % (len(miss_mv), len(miss_tv)))

    json.dump(merged, open(args.play, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('写入', args.play)


if __name__ == '__main__':
    main()
