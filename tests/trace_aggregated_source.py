# -*- coding: utf-8 -*-
r"""深挖 aggregated_from_1min 的真实来源（先前已有数据）

问题：该来源覆盖到 2026-12-08，但 1min_全市场 只到 12-04
必须查清它到底从哪里聚合来的
"""
import os
import sys
import sqlite3
import json

ROOT = r'D:\DeepseekHarness\股票分析投资'
os.chdir(ROOT)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, '.pylibs'))
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
import pandas as pd

DB = r'stock_strategy\data\stock.db'
CACHE = os.path.join(ROOT, 'research', 'phase2e', 'future_ledger',
                     '_data_cache')

print('=' * 78)
print('深挖 aggregated_from_1min 来源')
print('=' * 78)

c = sqlite3.connect(DB, timeout=60)
c.row_factory = sqlite3.Row

# ---------- 1. 该来源的完整日期清单 ----------
print('\n[1] aggregated_from_1min 日期清单')
rows = c.execute("""SELECT trade_date, COUNT(*) n, GROUP_CONCAT(ts_code) codes
    FROM daily_bars WHERE source='aggregated_from_1min'
    GROUP BY trade_date ORDER BY trade_date""").fetchall()
for r in rows:
    print('    %s  %d股  %s' % (r['trade_date'], r['n'], r['codes']))

# ---------- 2. 12-07/12-08 的完整记录 ----------
print('\n[2] 2026-12-07 / 12-08 完整记录')
rows = c.execute("""SELECT * FROM daily_bars
    WHERE trade_date IN ('2026-12-06','2026-12-07','2026-12-08')
    ORDER BY trade_date, ts_code""").fetchall()
for r in rows:
    print('    %s %-12s O=%.2f H=%.2f L=%.2f C=%.2f vol=%.0f amt=%.0f src=%s bars=%s'
          % (r['trade_date'], r['ts_code'], r['open'], r['high'],
             r['low'], r['close'], r['vol'], r['amount'], r['source'],
             r['bar_count']))

# ---------- 3. 检查 _data_cache 是否有对应分钟数据 ----------
print('\n[3] _data_cache 分钟数据覆盖（API补全缓存）')
if os.path.isdir(CACHE):
    files = sorted(os.listdir(CACHE))
    print('  文件数: %d' % len(files))
    for f in files:
        if f.endswith('_ALL.parquet'):
            df = pd.read_parquet(os.path.join(CACHE, f),
                                 columns=['trade_time'])
            ds = pd.to_datetime(df['trade_time'].astype(str)).dt.strftime('%Y-%m-%d')
            dec = sorted(set(x for x in ds if x >= '2026-12-01'))
            print('    %-20s %s ~ %s  12月: %s'
                  % (f, ds.min(), ds.max(), dec))

# ---------- 4. 关键验证：用 stk_mins API 核对 12-08 ----------
print('\n[4] 用 stk_mins API 独立核对 2026-12-08')
import apiclient as ac
try:
    r = ac.call('stk_mins', {
        'ts_code': '000001.SZ', 'freq': '1min',
        'start_date': '2026-12-08 09:00:00',
        'end_date': '2026-12-08 15:30:00'})
    items = r.get('items') or []
    fields = r.get('fields') or []
    print('  API 返回 %d 根' % len(items))
    if items:
        df = pd.DataFrame(items, columns=fields)
        # 按 API 规则聚合
        df['trade_time'] = pd.to_datetime(df['trade_time'].astype(str))
        df = df.sort_values('trade_time')
        agg = dict(
            open=float(df.iloc[0]['open']),
            high=float(df['high'].max()),
            low=float(df['low'].min()),
            close=float(df.iloc[-1]['close']),
            vol=float(df['vol'].sum()),
            amount=float(df['amount'].sum()),
            bars=len(df))
        print('  API聚合: O=%.2f H=%.2f L=%.2f C=%.2f vol=%.0f bars=%d'
              % (agg['open'], agg['high'], agg['low'], agg['close'],
                 agg['vol'], agg['bars']))
        # 对比 DB
        row = c.execute("""SELECT * FROM daily_bars
            WHERE ts_code='000001.SZ' AND trade_date='2026-12-08'""").fetchone()
        if row:
            print('  DB记录:  O=%.2f H=%.2f L=%.2f C=%.2f vol=%.0f bars=%s'
                  % (row['open'], row['high'], row['low'], row['close'],
                     row['vol'], row['bar_count']))
            diffs = dict(
                open=abs(row['open'] - agg['open']),
                high=abs(row['high'] - agg['high']),
                low=abs(row['low'] - agg['low']),
                close=abs(row['close'] - agg['close']),
                vol_rel=abs(row['vol'] / agg['vol'] - 1) if agg['vol'] else None)
            print('  差异: %s' % diffs)
            ok = all(v < 1e-6 for k, v in diffs.items()
                     if k != 'vol_rel' and v is not None)
            print('  价格一致: %s' % ('✅ 是（来源可信）' if ok else '❌ 否'))
        else:
            print('  ⚠️ DB 无 000001.SZ 12-08 记录')
except Exception as e:
    print('  API 调用失败: %s' % str(e)[:120])

# ---------- 5. 结论 ----------
print('\n' + '=' * 78)
print('来源判定')
print('=' * 78)
print('  derived_1min（本次，84,040行/377股）:')
print('    来源 = E:\\A股数据\\1min_全市场（2026-01-05~12-04）')
print('    已逐日核对：derived日期集合 == 源日期集合（000333: 223=223）')
print('    12-05 无数据（非交易日）✅')
print()
print('  aggregated_from_1min（先前已有，390行/3股）:')
print('    来源 = 待确认（覆盖到12-08，超出1min_全市场范围）')
print('    推测来自 _data_cache(API) 或 stk_mins 直接聚合')
print('    需用 API 独立核对（见[4]）')
c.close()
