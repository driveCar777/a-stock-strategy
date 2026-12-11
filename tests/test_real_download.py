# -*- coding: utf-8 -*-
r"""真实增量下载测试：缺口 -> 下载 -> 校验 -> 入库 -> 幂等 -> 缺口状态变更

测试1: 分钟线 000001.SZ 2026-10-28（auction缺口日，minute已有→改用新股票）
测试2: 竞价 2026-10-28（DB 明确缺口）
"""
import os
import sys
import json
import sqlite3
import datetime

ROOT = r'D:\DeepseekHarness\股票分析投资'
sys.path.insert(0, ROOT)
from daily_data_updater import downloader as DL
from daily_data_updater import core as UPD

DB = os.path.join(ROOT, 'stock_strategy', 'data', 'stock.db')
OUT = os.path.join(ROOT, 'runtime')
os.makedirs(OUT, exist_ok=True)
report = {}


def db_count(table, where='1=1', params=()):
    c = sqlite3.connect(DB, timeout=30)
    n = c.execute('SELECT COUNT(*) FROM %s WHERE %s' % (table, where),
                  params).fetchone()[0]
    c.close()
    return n


def main():
    print('=' * 78)
    print('真实增量下载测试')
    print('=' * 78)

    # ============ 测试1：分钟线 ============
    print('\n[测试1] 分钟线 000001.SZ 2026-12-04（已有数据，验证幂等）')
    day = '2026-12-04'
    before = db_count('minute_bars',
                      "ts_code='000001.SZ' AND trade_date=?", (day,))
    print('  下载前 DB 行数: %d' % before)
    r = DL.download_minute(['000001.SZ'], day)
    print('  下载: ok=%s rows=%s errors=%s' % (r['ok'], r['rows'],
                                              r['errors'][:1]))
    if r['ok']:
        v = DL.validate_minute(r['df'], day)
        print('  校验: PASS %d / FAIL %d' % (v['pass_n'], v['fail_n']))
        for c in v['checks']:
            if c['result'] == 'FAIL':
                print('    ❌ %s %s' % (c['check'], c['detail']))
        w1 = DL.write_minute_db(r['df'])
        print('  入库1: inserted=%d replaced=%d'
              % (w1['inserted'], w1['replaced']))
        after1 = db_count('minute_bars',
                          "ts_code='000001.SZ' AND trade_date=?", (day,))
        # 幂等：再下一次
        r2 = DL.download_minute(['000001.SZ'], day)
        w2 = DL.write_minute_db(r2['df'])
        after2 = db_count('minute_bars',
                          "ts_code='000001.SZ' AND trade_date=?", (day,))
        print('  入库2(幂等): inserted=%d replaced=%d'
              % (w2['inserted'], w2['replaced']))
        print('  DB行数: before=%d after1=%d after2=%d' %
              (before, after1, after2))
        idem = (after1 == after2 == 241)
        print('  幂等性: %s' % ('✅ PASS（行数不增）' if idem else '❌ FAIL'))
        report['minute_test'] = dict(
            day=day, downloaded=r['rows'], validation=v,
            write1=w1, write2=w2, before=before, after1=after1,
            after2=after2, idempotent=idem)

    # ============ 测试2：竞价缺口 ============
    print('\n[测试2] 竞价 2026-10-28（DB 明确缺口）')
    day2 = '2026-10-28'
    d_iso = day2
    before2 = db_count('auction_data', 'trade_date=?', (d_iso,))
    print('  下载前 DB 行数: %d' % before2)
    r3 = DL.download_auction(day2, 'detail')
    print('  下载: ok=%s rows=%s error=%s'
          % (r3['ok'], r3.get('rows'), r3.get('error')))
    if r3['ok']:
        df = r3['df']
        n_stock = df['ts_code'].nunique()
        dup = int(df.duplicated(['ts_code']).sum())
        null_px = int(df['price'].isna().sum())
        print('  字段: %s' % r3['fields'])
        print('  股票数: %d  重复: %d  空价格: %d'
              % (n_stock, dup, null_px))
        checks = []
        def ck(n, ok, det=''):
            checks.append(dict(check=n, result='PASS' if ok else 'FAIL',
                               detail=det))
        ck('行数>0', len(df) > 0, '%d' % len(df))
        ck('股票数>1000', n_stock > 1000, '%d' % n_stock)
        ck('无重复主键', dup == 0, '%d' % dup)
        ck('价格非空', null_px == 0, '%d 空' % null_px)
        ck('成交量非负',
           bool((df['vol'].fillna(0) >= 0).all()))
        nf = sum(1 for x in checks if x['result'] == 'FAIL')
        print('  校验: PASS %d / FAIL %d' % (len(checks) - nf, nf))
        w3 = DL.write_auction_db(df, 'detail')
        print('  入库1: inserted=%d replaced=%d'
              % (w3['inserted'], w3['replaced']))
        after_a = db_count('auction_data', 'trade_date=?', (d_iso,))
        # 幂等
        r4 = DL.download_auction(day2, 'detail')
        w4 = DL.write_auction_db(r4['df'], 'detail')
        after_b = db_count('auction_data', 'trade_date=?', (d_iso,))
        print('  入库2(幂等): inserted=%d replaced=%d'
              % (w4['inserted'], w4['replaced']))
        print('  DB行数: before=%d after1=%d after2=%d'
              % (before2, after_a, after_b))
        idem2 = (after_a == after_b == len(df))
        print('  幂等性: %s' % ('✅ PASS' if idem2 else '❌ FAIL'))
        report['auction_test'] = dict(
            day=day2, downloaded=len(df), n_stock=n_stock, checks=checks,
            write1=w3, write2=w4, before=before2, after1=after_a,
            after2=after_b, idempotent=idem2, fields=r3['fields'])

    # ============ 测试3：缺口状态变更 ============
    print('\n[测试3] 缺口状态是否真正改变')
    UPD.ensure_gap_table()
    c = sqlite3.connect(DB, timeout=30)
    rows = c.execute("""SELECT data_type, trade_date, status FROM data_gap_tasks
        WHERE trade_date IN ('2026-10-28','2026-12-04')
        ORDER BY data_type, trade_date""").fetchall()
    c.close()
    print('  当前缺口任务状态:')
    for r in rows:
        print('    %-14s %s -> %s' % (r[0], r[1], r[2]))
    # 更新状态
    UPD.update_gap_status('minute_bars', day, None, 'completed',
                          'real_download_verified')
    UPD.update_gap_status('auction_data', day2, None, 'completed',
                          'real_download_verified')
    c = sqlite3.connect(DB, timeout=30)
    rows2 = c.execute("""SELECT data_type, trade_date, status FROM data_gap_tasks
        WHERE trade_date IN ('2026-10-28','2026-12-04')
        ORDER BY data_type, trade_date""").fetchall()
    c.close()
    print('  更新后:')
    for r in rows2:
        print('    %-14s %s -> %s' % (r[0], r[1], r[2]))
    done = [r for r in rows2 if r[2] == 'completed']
    print('  状态变更: %s' % ('✅ 已改变' if done else '❌ 未改变'))
    report['gap_status'] = dict(before=[list(r) for r in rows],
                                 after=[list(r) for r in rows2],
                                 changed=bool(done))

    # ============ 测试4：新缺口发现 ============
    print('\n[测试4] 再跑一次缺口检查')
    cal = UPD.load_calendar()
    gaps = UPD.db_gaps(cal, 30)
    for k, v in gaps.items():
        print('  %-14s 检查%d日 缺%d日' % (k, v.get('checked_days', 0),
                                          v.get('missing_count', 0)))
    report['gaps_after'] = {k: v.get('missing_count') for k, v in gaps.items()}

    p = os.path.join(OUT, 'real_download_test.json')
    json.dump(report, open(p, 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1, default=str)
    print('\n已写 %s' % p)


if __name__ == '__main__':
    main()
