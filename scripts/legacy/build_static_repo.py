#!/usr/bin/env python3
"""【历史归档 v1】最初的建仓脚本：清洗片单、生成 piandan.json、tvbox.json、片单 Markdown、README。

阶段: v1「片单站点 + 摸鱼 jar 站点」。现已不参与当前流程，仅作过程记录。
依赖（当时放在 /tmp，已不存在）:
  /tmp/war_movies_final.json   清洗后的 311 部电影
  /tmp/douban_piandan.json     csp_PianDan 的默认 handlers 配置
  /tmp/cang_moyu.bin           摸鱼线路配置（提供 spider jar 与 53 个搜索站点）
当前对应的产物:
  war-movies.json、piandan.json、tvbox.json（v1 配置已存档）、国产战争片.md
"""
import json, re, os

ROOT = os.environ.get('TVBOX_ROOT', os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
REPO = 'tvbox-cn-war-movies'
USER = 'svenstar369'
RAW = f'https://raw.githubusercontent.com/{USER}/{REPO}/main'
JSDELIVR = f'https://cdn.jsdelivr.net/gh/{USER}/{REPO}@main'


def build_movies():
    movies = json.load(open('/tmp/war_movies_final.json'))
    for m in movies:
        m['title'] = re.sub(r'\s*\(\d{4}\)\s*$', '', m['title'].replace('\u200e', '').replace('\u200f', '')).strip()
    movies.sort(key=lambda x: (-float(x['rate'] or 0), -(int(x['year']) if str(x['year']).isdigit() else 0)))
    json.dump(movies, open(ROOT + '/war-movies.json', 'w'), ensure_ascii=False, indent=1)
    return movies


def build_piandan():
    src = json.load(open('/tmp/douban_piandan.json'))
    f_movie = src['filters']['db_movie']
    f_tv = src['filters']['db_tv']
    classes = [
        {'id': 'db_war_cn', 'name': '🎖️国产战争片┃全部', 'handler': 'movie', 'defaults': {'类型': '战争', '地区': '中国大陆', 'sort': 'T'}},
        {'id': 'db_war_cn_top', 'name': '⭐国产战争片┃高分', 'handler': 'movie', 'defaults': {'类型': '战争', '地区': '中国大陆', 'sort': 'S'}},
        {'id': 'db_war_cn_new', 'name': '🆕国产战争片┃新片', 'handler': 'movie', 'defaults': {'类型': '战争', '地区': '中国大陆', 'sort': 'R'}},
        {'id': 'db_war_tv', 'name': '📺国产战争剧┃剧集', 'handler': 'tv', 'defaults': {'类型': '战争', '地区': '中国大陆', 'sort': 'T'}},
    ]
    filters = {c['id']: (f_tv if c['handler'] == 'tv' else f_movie) for c in classes}
    json.dump({'mode': 'douban', 'classes': classes, 'filters': filters},
              open(ROOT + '/piandan.json', 'w'), ensure_ascii=False, indent=1)


def build_tvbox():
    base = json.load(open('/tmp/cang_moyu.bin'))
    KW = ['4K', '影视', 'APP', '磁力', '搜索', '盘搜']

    def keep(s):
        n = str(s.get('name', ''))
        return s.get('searchable') == 1 and any(k in n for k in KW) and not any(
            k in n for k in ['短剧', '动漫', '少儿', '音乐', '体育', '有声'])

    sites = [{
        'key': 'WarMovies', 'name': '🎖️国产战争片┃片单', 'type': 3, 'api': 'csp_PianDan',
        'searchable': 1, 'quickSearch': 1, 'filterable': 1, 'indexs': 1,
        'ext': {'home': {'douban': JSDELIVR + '/piandan.json',
                         'tmdb': 'https://tc-new.z.wiki/autoupload/k2fxc/20260918/yAKC/tmdb.json'}},
    }] + [s for s in base['sites'] if keep(s)]
    cfg = {'spider': base['spider'], 'wallpaper': 'https://www.loliapi.com/acg/', 'logo': base['logo'],
           'sites': sites, 'flags': base.get('flags', []), 'ijk': base.get('ijk', [])}
    json.dump(cfg, open(ROOT + '/tvbox.json', 'w'), ensure_ascii=False, indent=1)


def build_markdown(movies):
    lines = ['# 国产战争片片单（%d 部）' % len(movies), '',
             '口径：豆瓣「电影 + 战争 + 中国大陆/中国香港/中国台湾」，已剔除外国片与非战争类型。按评分降序。', '',
             '数据文件：[war-movies.json](war-movies.json)', '',
             '| # | 片名 | 年份 | 评分 | 地区 | 导演 |', '|---|---|---|---|---|---|']
    for i, m in enumerate(movies, 1):
        lines.append(f"| {i} | [{m['title']}]({m['url']}) | {m['year']} | {m['rate']} | {m['region']} | {'、'.join(m['directors'][:2])} |")
    open(ROOT + '/国产战争片.md', 'w').write('\n'.join(lines) + '\n')


if __name__ == '__main__':
    movies = build_movies()
    build_piandan()
    build_tvbox()
    build_markdown(movies)
    print('v1 产物已生成，movies =', len(movies))
