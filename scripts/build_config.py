#!/usr/bin/env python3
"""生成新的 TVBox 仓配置版本（tvbox-vN.json）并更新 urls.txt。

用法:
  python3 scripts/build_config.py --version 8
  python3 scripts/build_config.py --version 8 --api-base https://xxx --sharecode ABCD

背景:
  TVBox 会按 URL 缓存配置，所以每次改动都换文件名（tvbox-v7 → tvbox-v8）让客户端重新拉取。
  仓结构固定: sites[0] = 动态片单站点（type 1，indexs 1，指向 workbuddy 托管 API），
  其后为 53 个 csp_*Guard 站点（沿用摸鱼线路的 spider jar，保证 api 与 jar 匹配）。

脚本从仓库里已有的最高版本 tvbox-vN.json 复制站点列表，仅替换首页站点与 urls.txt。
"""
import argparse
import glob
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = 'https://raw.githubusercontent.com/svenstar369/tvbox-cn-war-movies/main'
DEFAULT_API = 'https://war-movies-vod.app.workbuddy.host/api.php/provide/vod/'
DEFAULT_SHARECODE = 'GURUV55JD7'
FTY = ('https://www.iyouhun.com/tv/fty', '🍚饭太硬┃游魂线路')


def latest_template():
    best = None
    for p in glob.glob(os.path.join(ROOT, 'tvbox-v*.json')):
        m = re.search(r'tvbox-v(\d+)\.json$', p)
        if m and (best is None or int(m.group(1)) > best[0]):
            best = (int(m.group(1)), p)
    if not best:
        raise SystemExit('没有找到 tvbox-vN.json 模板')
    return best[1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--version', type=int, required=True)
    ap.add_argument('--api-base', default=DEFAULT_API)
    ap.add_argument('--sharecode', default=DEFAULT_SHARECODE)
    ap.add_argument('--template', default='')
    args = ap.parse_args()

    tpl = args.template or latest_template()
    cfg = json.load(open(tpl, encoding='utf-8'))

    home = {
        'key': 'WarVod',
        'name': '🎖️国产战争片',
        'type': 1,
        'api': args.api_base + '?sharecode=' + args.sharecode,
        'searchable': 1,
        'quickSearch': 1,
        'filterable': 0,
        'indexs': 1,
    }
    others = [s for s in cfg['sites'] if s.get('key') != 'WarVod' and s.get('api') != home['api']]
    cfg['sites'] = [home] + others

    fn = 'tvbox-v%d.json' % args.version
    out = os.path.join(ROOT, fn)
    json.dump(cfg, open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

    urls = {'urls': [
        {'url': RAW + '/' + fn, 'name': '🎖️国产战争片┃自建仓'},
        {'url': FTY[0], 'name': FTY[1]},
    ]}
    json.dump(urls, open(os.path.join(ROOT, 'urls.txt'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=4)

    print('模板', os.path.basename(tpl), '-> 生成', fn, '| sites', len(cfg['sites']))
    print('首页', home['name'], home['api'])
    print('urls.txt 已指向', RAW + '/' + fn)


if __name__ == '__main__':
    main()
