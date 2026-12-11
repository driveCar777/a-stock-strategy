# -*- coding: utf-8 -*-
r"""任务3：按历史推荐日期补齐 P0 分钟线和竞价数据

策略：
  * 竞价：按推荐日期（102天）逐日下载 stk_auction（每日1次调用，全市场）
  * 分钟：按 (股票, 推荐日期) 下载 stk_mins（每日1次调用/股票）
  * 优先竞价（成本低、覆盖面广），分钟按限额分批
"""
import os
import sys
import json
import time
import sqlite3
import datetime

ROOT = r'D:\DeepseekHarness\股票分析投资'
os.chdir(ROOT)
for _p in (ROOT, os.path.join(ROOT, '.pylibs'), r'C:\Users\Phoenix\.pylibs'):
    if _p not in sys.path:
        sys.path.insert(0, _p)
from daily_data_updater import downloader as DL

DB = r'stock_strategy\data\stock.db'
OUT = r'runtime'
os.makedirs(OUT, exist_ok=True)


def main(mode='auction', minute_limit=80):
    print('=' * 78)
    print('任务3：按历史推荐日期补齐（mode=%s）' % mode)
    print('=' * 78)
    c = sqlite3.connect(DB, timeout=60)
    c.row_factory = sqlite3.Row

    rec_dates = [r[0] for r in c.execute(
        'SELECT DISTINCT recommendation_date FROM recommendations ORDER BY 1')]
    print('  推荐日期: %d 个 (%s ~ %s)'
          % (len(rec_dates), rec_dates[0], rec_dates[-1]))

    res = dict(mode=mode, started=datetime.datetime.now().strftime(
        '%Y-%m-%d %H:%M:%S'))

    # ---------- 竞价 ----------
    have_au = set(x[0] for x in c.execute(
        'SELECT DISTINCT trade_date FROM auction_data'))
    miss_au = [d for d in rec_dates if d not in have_au]
    print('\n[1] 竞价：%d 个推荐日期缺数据' % len(miss_au))
    ok_a = fail_a = 0
    rows_a = 0
    t0 = time.time()
    for i, d in enumerate(miss_au, 1):
        try:
            r = DL.download_auction(d, 'detail')
            if not r['ok']:
                fail_a += 1
                continue
            w = DL.write_auction_db(r['df'], 'detail')
            ok_a += 1
            rows_a += r['rows']
        except Exception:
            fail_a += 1
        if i % 20 == 0:
            print('    %d/%d ok=%d fail=%d 行=%d %.0fs'
                  % (i, len(miss_au), ok_a, fail_a, rows_a,
                     time.time() - t0))
        time.sleep(0.36)
    print('  竞价结果: ok=%d fail=%d 新增行=%d 耗时%.0fs'
          % (ok_a, fail_a, rows_a, time.time() - t0))
    res['auction'] = dict(requested=len(miss_au), ok=ok_a, fail=fail_a,
                          rows=rows_a, elapsed=round(time.time() - t0, 1))

    # ---------- 分钟 ----------
    if mode == 'minute':
        pairs = c.execute("""SELECT DISTINCT i.stock_code,
            r.recommendation_date FROM recommendation_items i
            JOIN recommendations r ON r.recommendation_id=i.recommendation_id
            WHERE i.stock_code IS NOT NULL
            ORDER BY r.recommendation_date""").fetchall()
        print('\n[2] 分钟：(股票,推荐日期) 组合 %d 个' % len(pairs))
        have_min = set((x[0], x[1]) for x in c.execute(
            'SELECT DISTINCT ts_code, trade_date FROM minute_bars'))
        todo = [(p['stock_code'], p['recommendation_date']) for p in pairs
                if (p['stock_code'], p['recommendation_date']) not in have_min]
        print('  已覆盖 %d, 需补 %d, 本次限额 %d'
              % (len(pairs) - len(todo), len(todo), minute_limit))
        todo = todo[:minute_limit]
        ok_m = fail_m = 0
        rows_m = 0
        t0 = time.time()
        for i, (code, d) in enumerate(todo, 1):
            try:
                r = DL.download_minute([code], d)
                if not r['ok']:
                    fail_m += 1
                    continue
                v = DL.validate_minute(r['df'], d)
                if not v['ok']:
                    fail_m += 1
                    continue
                DL.write_minute_db(r['df'])
                ok_m += 1
                rows_m += r['rows']
            except Exception:
                fail_m += 1
            if i % 10 == 0:
                print('    %d/%d ok=%d fail=%d 行=%d %.0fs'
                      % (i, len(todo), ok_m, fail_m, rows_m,
                         time.time() - t0))
            time.sleep(0.36)
        print('  分钟结果: ok=%d fail=%d 新增行=%d 耗时%.0fs'
              % (ok_m, fail_m, rows_m, time.time() - t0))
        res['minute'] = dict(todo=len(todo), ok=ok_m, fail=fail_m,
                             rows=rows_m, elapsed=round(time.time() - t0, 1))

    # ---------- 最终覆盖 ----------
    print('\n' + '=' * 78)
    print('最终覆盖')
    print('=' * 78)
    for t in ('auction_data', 'minute_bars', 'daily_bars'):
        r = c.execute('SELECT COUNT(DISTINCT ts_code),COUNT(*),'
                      'MIN(trade_date),MAX(trade_date),'
                      'COUNT(DISTINCT trade_date) FROM %s' % t).fetchone()
        print('  %-14s %5d 股 %8d 行 %s ~ %s (%d日)'
              % (t, r[0], r[1], r[2], r[3], r[4]))
    # 推荐日期覆盖率
    have_au2 = set(x[0] for x in c.execute(
        'SELECT DISTINCT trade_date FROM auction_data'))
    cov = len([d for d in rec_dates if d in have_au2])
    print('\n  推荐日期竞价覆盖: %d/%d (%.1f%%)'
          % (cov, len(rec_dates), 100.0 * cov / len(rec_dates)))
    res['final'] = dict(rec_dates=len(rec_dates),
                        auction_cov=cov)
    c.close()
    json.dump(res, open(os.path.join(OUT, 'task3_result.json'), 'w',
                        encoding='utf-8'), ensure_ascii=False, indent=1)
    print('\n已写 runtime/task3_result.json')


if __name__ == '__main__':
    mode = sys.argv[1] if len(sys.argv) > 1 else 'auction'
    main(mode)
