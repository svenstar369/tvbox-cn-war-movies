#!/usr/bin/env python3
"""探测各 CMS 接口是否可用、能否搜到战争片，用于筛出可用采集源。

用法:
  python3 scripts/probe_sources.py [--dir /tmp/tvbox-pipeline]

输入: <dir>/cms_apis.json（由 harvest_sources.py 生成）
输出: <dir>/probe_results.json，按命中数降序，每项 {ok, api, res:{测试词: 返回条数或 'ERR'}}

筛选规则:
  - 剔除 127.0.0.1、短剧/银派/taopian 等已知无效接口，去掉 /from/<x>、/at/json/ 等路径修饰后按接口去重。
  - 用 4 个测试词并发查询（每接口 16 并发上限），全部超时/报错的视为不可用。
  - 注意还要检查「搜索失效」的源：用乱码词（如 zzqqxxyy123）查询，仍返回大量结果的源不可信，
    最终 21 个可用源即为：可达 + 搜索正常 + 至少命中部分测试词。
"""
import argparse
import concurrent.futures
import json
import os
import re
import subprocess
import time
import urllib.parse

UA = 'Mozilla/5.0 (iPhone; CPU iPhone OS 15_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148'
TESTS = ['亮剑', '高山下的花环', '战长沙', '地道战']
DROP_MARKERS = [
    '127.0.0.1', 'yinpai.xyz', 'duanju.php', 'yinpai', 'doube.eu.org',
    'zhangqun1818', '/inc/apijson', '/inc/api_mac10', 'taopianapi', 'klhj',
]


def norm_api(u):
    u = u.split('?')[0]
    if any(x in u for x in DROP_MARKERS):
        return None
    u = re.sub(r'/from/[^/]+', '', u)
    u = re.sub(r'/at/(json|xml|m3u8|josn)/?$', '', u)
    return u.rstrip('/')


def query(api, wd):
    sep = '&' if '?' in api else '?'
    url = api + sep + 'ac=videolist&wd=' + urllib.parse.quote(wd)
    t0 = time.time()
    try:
        r = subprocess.run(['curl', '-sSL', '--max-time', '12', '-A', UA, url],
                           capture_output=True, timeout=15)
        d = json.loads(r.stdout.decode('utf-8', 'ignore'))
        return d.get('list') or [], round(time.time() - t0, 2)
    except Exception:
        return None, round(time.time() - t0, 2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dir', default='/tmp/tvbox-pipeline')
    ap.add_argument('--workers', type=int, default=16)
    args = ap.parse_args()

    cms = json.load(open(os.path.join(args.dir, 'cms_apis.json'), encoding='utf-8'))
    apis = {}
    for u, names in cms.items():
        n = norm_api(u)
        if n:
            apis.setdefault(n, names)
    print('apis', len(apis))

    def probe(api):
        res = {}
        for t in TESTS:
            lst, _ = query(api, t)
            res[t] = len(lst) if lst is not None else 'ERR'
            if lst is None:
                break
        return api, res

    rows = []
    with concurrent.futures.ThreadPoolExecutor(args.workers) as ex:
        for api, res in ex.map(probe, list(apis)):
            ok = sum(1 for v in res.values() if v not in ('ERR', 0))
            rows.append((ok, api, res))
    rows.sort(key=lambda x: -x[0])

    out = [{'ok': ok, 'api': api, 'res': res} for ok, api, res in rows]
    json.dump(out, open(os.path.join(args.dir, 'probe_results.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    print('total working', sum(1 for ok, _, _ in rows if ok > 0), '/', len(rows))


if __name__ == '__main__':
    main()
