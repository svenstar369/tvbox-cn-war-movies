#!/usr/bin/env python3
"""抓取多仓线路配置并提取其中的苹果CMS 采集接口。

用法:
  python3 scripts/harvest_sources.py [--out-dir /tmp/tvbox-pipeline]

输入（硬编码在 ENTRIES，可按需修改）:
  小盒子多仓 http://xhztv.top/dc/
  游魂多仓   https://www.iyouhun.com/tv/dc
  拾光多仓   http://xmbjm.fh4u.org/dc.txt
  饭太硬     https://www.iyouhun.com/tv/fty   （游魂线路里的饭太硬，站点全是 csp_*Guard jar，无 CMS 接口）

流程:
  1. 抓入口（urls 数组）→ 展开每条线路 → 抓线路配置（sites 数组）；若线路本身还是多仓，再展开一层。
  2. 抽取 type ∈ {0,1,2,4} 且 api 以 http 开头的站点，按 api 去重，记录站点名。
  3. 输出 cms_apis.json: { "<api>": ["<站点名>", ...] }，交给 probe_sources.py 探测。

细节: 支持中文域名（转 punycode）、去 BOM、去行注释的宽松 JSON 解析（部分线路配置是 JSON5 风格）。
"""
import argparse
import concurrent.futures
import json
import os
import re
import subprocess
import urllib.parse

UA = 'okhttp/3.15'

ENTRIES = [
    ('小盒子多仓', 'http://xhztv.top/dc/'),
    ('游魂多仓', 'https://www.iyouhun.com/tv/dc'),
    ('拾光多仓', 'http://xmbjm.fh4u.org/dc.txt'),
]
EXTRA_SEEDS = [
    ('游魂┃饭太硬', 'https://www.iyouhun.com/tv/fty'),
]


def to_ascii_url(u):
    p = urllib.parse.urlsplit(u)
    if not p.hostname:
        return u
    try:
        host = p.hostname.encode('idna').decode()
    except Exception:
        host = p.hostname
    netloc = host + ((':' + str(p.port)) if p.port else '')
    return urllib.parse.urlunsplit((p.scheme, netloc, p.path, p.query, p.fragment))


def get(u):
    try:
        r = subprocess.run(['curl', '-sSL', '--max-time', '20', '-A', UA, to_ascii_url(u)],
                           capture_output=True, timeout=25)
        return r.stdout
    except Exception:
        return b''


def parse_json_lenient(b):
    t = b.decode('utf-8', 'ignore').lstrip('\ufeff').strip()
    try:
        return json.loads(t)
    except Exception:
        t2 = re.sub(r'^\s*//.*$', '', t, flags=re.M)
        try:
            return json.loads(t2)
        except Exception:
            return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out-dir', default='/tmp/tvbox-pipeline')
    ap.add_argument('--workers', type=int, default=16)
    args = ap.parse_args()
    os.makedirs(args.out_dir, exist_ok=True)

    def task(u):
        return u, get(u)

    # 1. 抓入口 + 展开多仓
    configs = {}
    with concurrent.futures.ThreadPoolExecutor(args.workers) as ex:
        for u, b in ex.map(task, [u for _, u in ENTRIES]):
            configs[u] = b
    seeds = []
    for _, b in configs.items():
        d = parse_json_lenient(b)
        if isinstance(d, dict):
            for x in d.get('urls', []):
                seeds.append(x.get('url', ''))
    seeds = [s for s in dict.fromkeys(seeds) if s]
    seeds += [u for _, u in EXTRA_SEEDS]
    print('seed urls', len(seeds))

    with concurrent.futures.ThreadPoolExecutor(args.workers) as ex:
        for u, b in ex.map(task, seeds):
            configs[u] = b

    extra = []
    for u, b in list(configs.items()):
        d = parse_json_lenient(b)
        if isinstance(d, dict) and 'urls' in d and 'sites' not in d:
            for x in d['urls']:
                if x.get('url') not in configs:
                    extra.append(x.get('url', ''))
    extra = [u for u in dict.fromkeys(extra) if u and u not in configs]
    print('extra multi-repo urls', len(extra))
    with concurrent.futures.ThreadPoolExecutor(args.workers) as ex:
        for u, b in ex.map(task, extra):
            configs[u] = b

    # 2. 提取 CMS 接口
    cms = {}
    for u, b in configs.items():
        d = parse_json_lenient(b)
        if not isinstance(d, dict) or 'sites' not in d:
            continue
        for s in d.get('sites', []):
            if s.get('type') in (0, 1, 2, 4) and str(s.get('api', '')).startswith('http'):
                api = str(s['api']).split('?')[0]
                cms.setdefault(api, set()).add(s.get('name', ''))

    out = os.path.join(args.out_dir, 'cms_apis.json')
    json.dump({k: sorted(v) for k, v in cms.items()},
              open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('configs fetched', len(configs), 'unique CMS apis', len(cms), '->', out)


if __name__ == '__main__':
    main()
