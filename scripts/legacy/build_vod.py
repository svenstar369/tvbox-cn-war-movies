#!/usr/bin/env python3
"""【历史归档 v2】把 311 部电影写进单个静态 vod.json，首页一次性展示全片单。

阶段: v2「首页静态全片单」。TVBox 静态 type 1 站点忽略 query，首页/分类/搜索都返回同一份 311 条。
产物: vod.json（仍保留在仓库中作为存档）；已被 v4 起的动态 API 取代。
依赖: war-movies.json、tvbox.json（v1 配置）。
"""
import datetime
import json
import os

ROOT = os.environ.get('TVBOX_ROOT', os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
JSDELIVR = 'https://cdn.jsdelivr.net/gh/svenstar369/tvbox-cn-war-movies@main'
movies = json.load(open(ROOT + '/war-movies.json'))
lst = []
for m in movies:
    lst.append({
        'vod_id': m['id'], 'vod_name': m['title'], 'type_id': 1, 'type_name': '国产战争片',
        'vod_year': str(m['year']), 'vod_area': m['region'], 'vod_score': str(m['rate']),
        'vod_remarks': (str(m['rate']) + '分') if m['rate'] else '',
        'vod_pic': m['cover'], 'vod_director': '、'.join(m['directors']), 'vod_actor': '、'.join(m['actors']),
        'vod_content': '｜'.join(filter(None, [
            m['year'] + '年', m['region'], '/'.join(m['types']),
            ('评分 ' + str(m['rate'])) if m['rate'] else '', m['duration'],
            '导演：' + '、'.join(m['directors']), '主演：' + '、'.join(m['actors']), '豆瓣：' + m['url']])),
        'vod_play_from': '', 'vod_play_url': '', 'vod_time': datetime.date.today().isoformat(),
    })
vod = {'code': 1, 'msg': 'success', 'page': 1, 'pagecount': 1, 'limit': str(len(lst)), 'total': len(lst),
       'class': [{'type_id': 1, 'type_name': '国产战争片'}], 'list': lst}
json.dump(vod, open(ROOT + '/vod.json', 'w'), ensure_ascii=False, indent=1)

cfg = json.load(open(ROOT + '/tvbox.json'))
site = {'key': 'WarList', 'name': '🎖️国产战争片┃全片单311', 'type': 1, 'api': JSDELIVR + '/vod.json',
        'searchable': 1, 'quickSearch': 1, 'filterable': 0, 'indexs': 1, 'style': {'type': 'list'}}
cfg['sites'] = [s for s in cfg['sites'] if s['api'] == 'csp_PianDan'][:1] + [site] + \
               [s for s in cfg['sites'] if s['api'] != 'csp_PianDan']
cfg['sites'][0]['indexs'] = 0
cfg['sites'][0]['name'] = '🎖️国产战争片┃片单(豆瓣)'
json.dump(cfg, open(ROOT + '/tvbox.json', 'w'), ensure_ascii=False, indent=1)
print('vod.json', len(lst), 'sites', len(cfg['sites']))
