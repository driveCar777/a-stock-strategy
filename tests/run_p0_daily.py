# -*- coding: utf-8 -*-
r"""执行 P0 推荐股票日线补数（derived from 1min，本地计算无API消耗）"""
import os
import sys
import json

ROOT = r'D:\DeepseekHarness\股票分析投资'
for _p in (ROOT, os.path.join(ROOT, '.pylibs'), r'C:\Users\Phoenix\.pylibs'):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import sqlite3
from daily_data_updater import priority as P

DB = os.path.join(ROOT, 'stock_strategy', 'data', 'stock.db')

print('=' * 78)
print('P0 推荐股票日线补数（derived from 1min）')
print('=' * 78)

c = sqlite3.connect(DB, timeout=60)
before = c.execute('SELECT COUNT(DISTINCT ts_code),COUNT(*) FROM daily_bars').fetchone()
print('\n补数前 daily_bars: %d 股, %d 行' % (before[0], before[1]))
c.close()

# 只取 P0 daily 任务
c = sqlite3.connect(DB, timeout=60)
c.row_factory = sqlite3.Row
rows = c.execute("""SELECT * FROM backfill_queue
    WHERE priority='P0' AND data_type='daily' AND status='pending'
    ORDER BY queue_id""").fetchall()
c.close()
print('待处理 P0 日线任务: %d' % len(rows))

from daily_data_updater import derived

ok = skip = fail = 0
total_rows = 0
ins_rows = 0
detail = []
c = sqlite3.connect(DB, timeout=120)
for i, t in enumerate(rows, 1):
    code = t['ts_code']
    qid = t['queue_id']
    try:
        m = derived.load_minute(code)
        if m is None:
            c.execute("""UPDATE backfill_queue SET status='source_unavailable',
                last_error='no_1min_file', attempts=attempts+1,
                last_try_at=datetime('now','localtime') WHERE queue_id=?""", (qid,))
            skip += 1
            continue
        dd = derived.aggregate_daily(m, code)
        if not len(dd):
            c.execute("""UPDATE backfill_queue SET status='source_empty',
                attempts=attempts+1 WHERE queue_id=?""", (qid,))
            skip += 1
            continue
        # 批量插入（已存在则跳过）
        existing = set(r[0] for r in c.execute(
            'SELECT trade_date FROM daily_bars WHERE ts_code=?', (code,)))
        new = dd[~dd['trade_date'].isin(existing)]
        for _, r in new.iterrows():
            c.execute("""INSERT INTO daily_bars(ts_code,trade_date,open,high,
                low,close,vol,amount,source,adj_type,bar_count,created_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,datetime('now','localtime'))""",
                (code, r['trade_date'], r['open'], r['high'], r['low'],
                 r['close'], r['volume'], r['amount'], 'derived_1min',
                 'none', int(r['bar_count'])))
        c.execute("""UPDATE backfill_queue SET status='completed',
            attempts=attempts+1, last_try_at=datetime('now','localtime')
            WHERE queue_id=?""", (qid,))
        ok += 1
        total_rows += len(dd)
        ins_rows += len(new)
        if len(detail) < 5:
            detail.append(dict(code=code, days=len(dd), inserted=len(new)))
    except Exception as e:
        c.execute("""UPDATE backfill_queue SET status='failed',
            last_error=?, attempts=attempts+1 WHERE queue_id=?""",
            (str(e)[:150], qid))
        fail += 1
    if i % 100 == 0:
        c.commit()
        print('  进度 %d/%d  ok=%d skip=%d fail=%d 新增行=%d'
              % (i, len(rows), ok, skip, fail, ins_rows))
c.commit()

print('\n' + '=' * 78)
print('P0 日线补数结果')
print('=' * 78)
print('  股票: ok=%d skip=%d fail=%d' % (ok, skip, fail))
print('  生成日线 %d 行, 新增入库 %d 行' % (total_rows, ins_rows))
print('  样例: %s' % detail)

after = c.execute('SELECT COUNT(DISTINCT ts_code),COUNT(*) FROM daily_bars').fetchone()
print('\n补数后 daily_bars: %d 股, %d 行' % (after[0], after[1]))
rng = c.execute('SELECT MIN(trade_date),MAX(trade_date) FROM daily_bars').fetchone()
print('日期范围: %s ~ %s' % (rng[0], rng[1]))
src = c.execute("""SELECT source, COUNT(*) FROM daily_bars
    GROUP BY source""").fetchall()
print('来源分布: %s' % src)
c.close()

json.dump(dict(ok=ok, skip=skip, fail=fail, generated=total_rows,
               inserted=ins_rows, before=list(before),
               after=list(after), detail=detail),
          open(os.path.join(ROOT, 'runtime', 'p0_daily_backfill.json'), 'w',
               encoding='utf-8'), ensure_ascii=False, indent=1)
print('\n已写 runtime/p0_daily_backfill.json')
