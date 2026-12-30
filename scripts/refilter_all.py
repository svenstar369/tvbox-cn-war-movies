#!/usr/bin/env python3
"""调用云端 /debug/refilter，按优先级重筛全部影片的播放源（v7 起的主方案）。

用法:
  python3 scripts/refilter_all.py [--out /tmp/refilter_all.json] [--workers 4] [--batch 10]
环境变量:
  TVBOX_API_BASE  默认 https://war-movies-vod.app.workbuddy.host
  TVBOX_SHARECODE 默认 GURUV55JD7

原理:
  线上 API 的 /debug/refilter?ids=<豆瓣id,...>&max=<每组最多线路数> 会对每个 id 并发查询
  server.js 里 SOURCES 的 21 个采集源（server 侧并发，不受本地带宽限制），返回 {id: {from,url}}。
  脚本按每批 10 个 id、4 并发把 511 部（电影 max=5，剧集 max=3）全部过一遍，写出结果文件；
  再把结果合并进 api/play.json 后重新部署即可。

合并: 见 scripts/merge_play.py（或直接 python3 - <<EOF 读取 refilter_all.json 与现有 play.json 取并集）。
"""
import argparse
import concurrent.futures
import json
import os
import subprocess
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
API_BASE = os.environ.get('TVBOX_API_BASE', 'https://war-movies-vod.app.workbuddy.host')
SHARECODE = os.environ.get('TVBOX_SHARECODE', 'GURUV55JD7')
URL_TPL = API_BASE + '/debug/refilter?sharecode=' + SHARECODE + '&max={maxg}&ids='


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default='/tmp/refilter_all.json')
    ap.add_argument('--workers', type=int, default=4)
    ap.add_argument('--batch', type=int, default=10)
    ap.add_argument('--only-missing', action='store_true',
                    help='只筛 api/play.json 里还没有源（或 --force-ids 指定）的 id')
    ap.add_argument('--ids', default='', help='只筛这些豆瓣 id（逗号分隔）')
    args = ap.parse_args()

    mv = json.load(open(os.path.join(ROOT, 'api', 'war-movies.json'), encoding='utf-8'))
    tv = json.load(open(os.path.join(ROOT, 'api', 'war-tv.json'), encoding='utf-8'))
    mv_ids = [str(m['id']) for m in mv]
    tv_ids = [str(m['id']) for m in tv]
    play_path = os.path.join(ROOT, 'api', 'play.json')
    done_ids = set(json.load(open(play_path, encoding='utf-8'))) if os.path.exists(play_path) else set()
    if args.ids:
        want = set(x.strip() for x in args.ids.split(',') if x.strip())
        mv_ids = [i for i in mv_ids if i in want]
        tv_ids = [i for i in tv_ids if i in want]
    elif args.only_missing:
        mv_ids = [i for i in mv_ids if i not in done_ids]
        tv_ids = [i for i in tv_ids if i not in done_ids]
    print('待筛: 电影 %d, 剧集 %d' % (len(mv_ids), len(tv_ids)), flush=True)

    def batch(task):
        chunk, kind = task
        maxg = 3 if kind == 'tv' else 5
        url = URL_TPL.format(maxg=maxg) + ','.join(chunk)
        for _ in range(2):
            try:
                r = subprocess.run(['curl', '-sSL', '--max-time', '90', url],
                                   capture_output=True, timeout=100)
                return json.loads(r.stdout.decode()).get('map', {})
            except Exception:
                time.sleep(2)
        return {}

    tasks = []
    for ids, kind in ((mv_ids, 'movie'), (tv_ids, 'tv')):
        for i in range(0, len(ids), args.batch):
            tasks.append((ids[i:i + args.batch], kind))

    print('batches', len(tasks), flush=True)
    res = {}
    t0 = time.time()
    done = 0
    with concurrent.futures.ThreadPoolExecutor(args.workers) as ex:
        for m in ex.map(batch, tasks):
            res.update(m)
            done += 1
            if done % 10 == 0 or done == len(tasks):
                print('progress', done, '/', len(tasks), 'resolved', len(res),
                      'elapsed', round(time.time() - t0, 1), flush=True)

    json.dump(res, open(args.out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('DONE resolved', len(res), 'of', len(mv_ids) + len(tv_ids))


if __name__ == '__main__':
    main()
