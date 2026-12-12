# -*- coding: utf-8 -*-
r"""补齐 68 个被截断的竞价日（改用 stk_auction_o，A股完整源）

策略：
  * 识别截断日（detail 类型当日 A股 < 5000 或总行数=8000）
  * 用 stk_auction_o 重新下载 -> 存 auction_type='oc'
  * 记录到修复日志
"""
import os
import sys
import json
import time
import sqlite3
import datetime
import re

ROOT = r'D:\DeepseekHarness\股票分析投资'
os.chdir(ROOT)
for _p in (ROOT, os.path.join(ROOT, '.pylibs'), r'C:\Users\Phoenix\.pylibs'):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import pandas as pd
import apiclient as ac

DB = r'stock_strategy\data\stock.db'
A_PREFIX = {'SH': ('600', '601', '603', '605', '688', '689'),
            'SZ': ('000', '001', '002', '003', '300', '301'),
            'BJ': ('430', '830', '831', '832', '833', '834', '835', '836',
                   '837', '838', '839', '870', '871', '872', '873', '874',
                   '875', '876', '877', '878', '879', '920')}


def is_a(code):
    m = re.match(r'^(\d{6})\.(SH|SZ|BJ)$', str(code))
    return bool(m) and any(m.group(1).startswith(p)
                           for p in A_PREFIX[m.group(2)])


def now():
    return datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')


def main():
    print('=' * 78)
    print('补齐被截断的竞价日（stk_auction_o）')
    print('=' * 78)
    c = sqlite3.connect(DB, timeout=120)
    c.row_factory = sqlite3.Row

    # 1. 找出截断日：detail 当日 A股 < 5000
    days = c.execute("""SELECT DISTINCT trade_date FROM auction_data
        WHERE auction_type='detail' ORDER BY trade_date""").fetchall()
    trunc = []
    for r in days:
        d = r['trade_date']
        cs = [x[0] for x in c.execute(
            """SELECT DISTINCT ts_code FROM auction_data
               WHERE trade_date=? AND auction_type='detail'""", (d,))]
        na = sum(1 for x in cs if is_a(x))
        if na < 5000:
            trunc.append(d)
    print('  截断日（A股<5000）: %d' % len(trunc))
    print('  %s' % trunc[:10])

    # 2. 逐日重新下载 stk_auction_o
    ok = fail = 0
    rows_total = 0
    detail = []
    t0 = time.time()
    for i, d in enumerate(trunc, 1):
        d8 = d.replace('-', '')
        try:
            r = ac.call('stk_auction_o', {'trade_date': d8}, retries=2)
            it = r.get('items') or []
            f = r.get('fields') or []
            if not it:
                fail += 1
                detail.append(dict(day=d, error='empty'))
                continue
            df = pd.DataFrame(it, columns=f)
            # 只保留 A 股
            df = df[df['ts_code'].astype(str).apply(is_a)]
            n = 0
            c.execute('BEGIN')
            for _, x in df.iterrows():
                c.execute("""INSERT OR REPLACE INTO auction_data(
                    ts_code, trade_date, auction_type, open, high, low,
                    close, vol, amount, vwap, pre_close, turnover_rate,
                    volume_ratio, float_share, source, fetched_at)
                    VALUES (?,?,'oc',?,?,?,?,?,?,?,NULL,NULL,NULL,NULL,?,?)""",
                    (str(x['ts_code']), d, x.get('open'), x.get('high'),
                     x.get('low'), x.get('close'), x.get('vol'),
                     x.get('amount'), x.get('vwap'), 'stk_auction_o',
                     now()))
                n += 1
            c.commit()
            ok += 1
            rows_total += n
            detail.append(dict(day=d, a_stocks=n))
        except Exception as e:
            try:
                c.rollback()
            except Exception:
                pass
            fail += 1
            detail.append(dict(day=d, error=str(e)[:100]))
        if i % 10 == 0:
            print('    %d/%d ok=%d fail=%d 行=%d %.0fs'
                  % (i, len(trunc), ok, fail, rows_total, time.time() - t0))
        time.sleep(0.36)

    print('\n  结果: ok=%d fail=%d 写入行=%d 耗时%.0fs'
          % (ok, fail, rows_total, time.time() - t0))

    # 3. 验证修复效果
    print('\n[验证] 修复后每日 A 股数（抽样）')
    for d in trunc[:6]:
        cs = [x[0] for x in c.execute(
            """SELECT DISTINCT ts_code FROM auction_data
               WHERE trade_date=? AND auction_type IN ('detail','oc')""",
            (d,))]
        na = sum(1 for x in cs if is_a(x))
        print('    %s  A股 %d %s' % (d, na,
                                     '✅' if na >= 5000 else '❌ 仍不足'))

    # 4. 最终统计
    print('\n[最终] auction_data 统计')
    r = c.execute("""SELECT COUNT(*) FROM auction_data""").fetchone()[0]
    print('    总行数: %d' % r)
    for r in c.execute("""SELECT auction_type, COUNT(*) n,
        COUNT(DISTINCT trade_date) d FROM auction_data
        GROUP BY auction_type"""):
        print('    %-14s %8d 行 %3d 日' % (r['auction_type'], r['n'], r['d']))
    # 每日 A 股覆盖
    days2 = c.execute("""SELECT DISTINCT trade_date FROM auction_data
        ORDER BY trade_date""").fetchall()
    good = 0
    bad = []
    for r in days2:
        cs = [x[0] for x in c.execute(
            """SELECT DISTINCT ts_code FROM auction_data
               WHERE trade_date=?""", (r['trade_date'],))]
        na = sum(1 for x in cs if is_a(x))
        if na >= 5000:
            good += 1
        else:
            bad.append((r['trade_date'], na))
    print('\n    日期总数: %d, A股>=5000的天数: %d, 不足: %d'
          % (len(days2), good, len(bad)))
    if bad:
        print('    不足日期: %s' % bad[:10])

    c.close()
    json.dump(dict(truncated_days=len(trunc), ok=ok, fail=fail,
                   rows=rows_total,
                   elapsed=round(time.time() - t0, 1),
                   good_days=good, bad_days=bad,
                   detail=detail),
              open('runtime/auction_truncation_fix.json', 'w',
                   encoding='utf-8'), ensure_ascii=False, indent=1,
              default=str)
    print('\n已写 runtime/auction_truncation_fix.json')


if __name__ == '__main__':
    main()
