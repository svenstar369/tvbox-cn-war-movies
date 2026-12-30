#!/usr/bin/env python3
"""【历史归档 v3】把 311 部切成 vod-1..8.json（每组 40 部 ≈30KB），生成 8 个静态分组站点。

阶段: v3「静态分组」。起因: 一次性加载 231KB/311 部在盒子上超时；站点 api 改走 gh-proxy。
局限: TVBox 首页只显示 indexs=1 的站点，其余 7 组只能在切换站点里找到 → 促成 v4 动态 API。
产物: vod-1.json ~ vod-8.json、tvbox-v3.json（均存档）。
"""
import datetime
import json
import os

ROOT = os.environ.get('TVBOX_ROOT', os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
GP = 'https://gh-proxy.org/https://raw.githubusercontent.com/svenstar369/tvbox-cn-war-movies/main'
movies = json.load(open(ROOT + '/war-movies.json'))
SIZE = 40
groups = [movies[i:i + SIZE] for i in range(0, len(movies), SIZE)]
N = len(groups)


def item(m):
    return {'vod_id': m['id'], 'vod_name': m['title'], 'type_id': 1, 'type_name': '国产战争片',
            'vod_year': str(m['year']), 'vod_area': m['region'], 'vod_score': str(m['rate']),
            'vod_remarks': (str(m['rate']) + '分') if m['rate'] else '', 'vod_pic': m['cover'],
            'vod_director': '、'.join(m['directors']), 'vod_actor': '、'.join(m['actors']),
            'vod_content': '｜'.join(filter(None, [
                m['year'] + '年', m['region'], '/'.join(m['types']),
                ('评分 ' + str(m['rate'])) if m['rate'] else '', m['duration'],
                '导演：' + '、'.join(m['directors']), '主演：' + '、'.join(m['actors']),
                '豆瓣：' + m['url']])),
            'vod_play_from': '', 'vod_play_url': '', 'vod_time': datetime.date.today().isoformat()}


for i, g in enumerate(groups, 1):
    label = '国产战争片 %d/%d' % (i, N)
    d = {'code': 1, 'msg': 'success', 'page': 1, 'pagecount': 1, 'limit': str(len(g)), 'total': len(g),
         'class': [{'type_id': 1, 'type_name': label}], 'list': [item(m) for m in g]}
    json.dump(d, open(ROOT + '/vod-%d.json' % i, 'w'), ensure_ascii=False, indent=1)

cfg = json.load(open(ROOT + '/tvbox.json'))
others = [s for s in cfg['sites'] if s['type'] != 1 or s.get('key') != 'WarList']
sites = []
for i in range(1, N + 1):
    sites.append({'key': 'WarList%d' % i, 'name': '🎖️国产战争片┃%d/%d' % (i, N), 'type': 1,
                  'api': GP + '/vod-%d.json' % i, 'searchable': 1, 'quickSearch': 1,
                  'filterable': 0, 'indexs': 1 if i == 1 else 0})
cfg['sites'] = sites + others
json.dump(cfg, open(ROOT + '/tvboxv3.tmp.json', 'w'), ensure_ascii=False, indent=1)
print('groups', N, 'sites', len(cfg['sites']))
