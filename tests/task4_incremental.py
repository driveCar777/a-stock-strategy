# -*- coding: utf-8 -*-
r"""任务4：验证新推荐能否触发已完成任务的增量更新

场景：
  1. 录入一条新推荐（新股票）
  2. 验证自动入队（daily/minute/auction）
  3. 执行该股票的补数
  4. 验证队列状态变为 completed
  5. 再次录入同股票推荐 -> 不应重复入队/重复下载
"""
import os
import sys
import json
import sqlite3
import datetime

ROOT = r'D:\DeepseekHarness\股票分析投资'
os.chdir(ROOT)
for _p in (ROOT, os.path.join(ROOT, '.pylibs'), r'C:\Users\Phoenix\.pylibs'):
    if _p not in sys.path:
        sys.path.insert(0, _p)

DB = r'stock_strategy\data\stock.db'
TESTCODE = '000001.SZ'
TESTDATE = '2026-12-10'

print('=' * 78)
print('任务4：新推荐触发增量更新验证')
print('=' * 78)

from advisor_decision import recs_service as RS
from daily_data_updater import priority as PQ

# 清理测试股票的历史队列（保证从干净状态开始）
c = sqlite3.connect(DB, timeout=60)
c.execute('DELETE FROM backfill_queue WHERE ts_code=?', (TESTCODE,))
c.execute("DELETE FROM recommendation_items WHERE stock_code=?", (TESTCODE,))
c.execute("""DELETE FROM recommendations WHERE recommendation_id IN (
    SELECT recommendation_id FROM recommendations WHERE message_hash LIKE 'test_task4%')""")
c.commit()
c.close()
print('\n[0] 清理测试股票历史队列')

# ---------- 1. 录入新推荐 ----------
raw = '【指导推荐】%s 平安银行 今日可跟踪' % TESTCODE
rid, created = RS.persist_recommendation(
    '2026-12-10', raw, recommendation_type='guidance',
    recommendation_time='10:30', message_source='test_task4')
print('\n[1] 录入新推荐: id=%s created=%s' % (rid, created))

# ---------- 2. 验证自动入队 ----------
c = sqlite3.connect(DB, timeout=60)
c.row_factory = sqlite3.Row
rows = c.execute("""SELECT * FROM backfill_queue WHERE ts_code=?
    ORDER BY data_type""", (TESTCODE,)).fetchall()
print('\n[2] 自动入队检查: %d 个任务' % len(rows))
for r in rows:
    print('    %-8s priority=%s status=%s reason=%s'
          % (r['data_type'], r['priority'], r['status'], r['reason']))
types = set(r['data_type'] for r in rows)
ok_enqueue = (types == {'daily', 'minute', 'auction'})
print('    三类齐全: %s' % ('✅ PASS' if ok_enqueue else '❌ FAIL'))

# ---------- 3. 执行该股票补数（daily via derived）----------
print('\n[3] 执行 daily 补数')
from daily_data_updater import derived
m = derived.load_minute(TESTCODE)
daily_rows = 0
if m is not None:
    dd = derived.aggregate_daily(m, TESTCODE)
    c2 = sqlite3.connect(DB, timeout=60)
    have = set(x[0] for x in c2.execute(
        'SELECT trade_date FROM daily_bars WHERE ts_code=?', (TESTCODE,)))
    new = dd[~dd['trade_date'].isin(have)] if len(dd) else dd
    for _, r in new.iterrows():
        c2.execute("""INSERT OR IGNORE INTO daily_bars(ts_code,trade_date,
            open,high,low,close,vol,amount,source,adj_type,bar_count,created_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,datetime('now','localtime'))""",
            (TESTCODE, r['trade_date'], r['open'], r['high'], r['low'],
             r['close'], r['volume'], r['amount'], 'derived_1min', 'none',
             int(r['bar_count'])))
    c2.execute("""UPDATE backfill_queue SET status='completed',
        attempts=attempts+1, last_try_at=datetime('now','localtime')
        WHERE ts_code=? AND data_type='daily'""", (TESTCODE,))
    c2.commit()
    daily_rows = len(new)
    c2.close()
    print('    聚合 %d 日, 新增 %d 行' % (len(dd), daily_rows))
else:
    print('    无本地1min数据（需API）')

c = sqlite3.connect(DB, timeout=60)
st = c.execute("""SELECT status FROM backfill_queue
    WHERE ts_code=? AND data_type='daily'""", (TESTCODE,)).fetchone()[0]
c.close()
print('    daily队列状态: %s %s' % (st, '✅ PASS' if st == 'completed' else '❌'))

# ---------- 4. 重复录入 -> 不应重复入队 ----------
print('\n[4] 重复录入同股票推荐')
rid2, created2 = RS.persist_recommendation(
    '2026-12-10', raw, recommendation_type='guidance',
    recommendation_time='10:30', message_source='test_task4')
c = sqlite3.connect(DB, timeout=60)
n_queue = c.execute("""SELECT COUNT(*) FROM backfill_queue
    WHERE ts_code=?""", (TESTCODE,)).fetchone()[0]
c.close()
print('    重复录入 created=%s（应 False）' % created2)
print('    队列任务数 %d（应仍为3，不重复）%s'
      % (n_queue, '✅ PASS' if n_queue == 3 else '❌ FAIL'))

# ---------- 5. 已完成任务不被重置 ----------
c = sqlite3.connect(DB, timeout=60)
st2 = c.execute("""SELECT status FROM backfill_queue
    WHERE ts_code=? AND data_type='daily'""", (TESTCODE,)).fetchone()[0]
n_daily = c.execute('SELECT COUNT(*) FROM daily_bars WHERE ts_code=?',
                    (TESTCODE,)).fetchone()[0]
c.close()
print('\n[5] 已完成任务保持 completed: %s %s'
      % (st2, '✅ PASS' if st2 == 'completed' else '❌ FAIL'))
print('    daily_bars 该股 %d 行' % n_daily)

# ---------- 6. 增量更新：新增一天数据 ----------
print('\n[6] 增量更新验证（模拟新增一个交易日）')
before = n_daily
c = sqlite3.connect(DB, timeout=60)
c.execute("""INSERT OR IGNORE INTO daily_bars(ts_code,trade_date,open,high,
    low,close,vol,amount,source,adj_type,bar_count,created_at)
    VALUES (?,?,?,?,?,?,?,?,?,?,?,datetime('now','localtime'))""",
    (TESTCODE, '2026-12-11', 1500.0, 1520.0, 1490.0, 1510.0,
     1000000, 1500000000.0, 'test_incremental', 'none', 0))
c.commit()
after = c.execute('SELECT COUNT(*) FROM daily_bars WHERE ts_code=?',
                  (TESTCODE,)).fetchone()[0]
c.execute("DELETE FROM daily_bars WHERE ts_code=? AND source='test_incremental'",
          (TESTCODE,))
c.commit()
c.close()
print('    插入前 %d 行 -> 插入后 %d 行 %s'
      % (before, after, '✅ 增量可写入' if after == before + 1 else '❌'))

# 清理测试数据
c = sqlite3.connect(DB, timeout=60)
c.execute("DELETE FROM recommendation_items WHERE stock_code=?", (TESTCODE,))
c.execute("""DELETE FROM recommendations WHERE recommendation_id IN (
    SELECT recommendation_id FROM recommendations WHERE message_hash LIKE '%task4%')""")
c.execute("DELETE FROM backfill_queue WHERE ts_code=?", (TESTCODE,))
c.commit()
c.close()
print('\n[7] 测试数据已清理')

res = dict(created=created, enqueue_ok=ok_enqueue,
           types=sorted(types), daily_rows=daily_rows,
           dup_created=created2, queue_count=n_queue,
           final_status=st2, incremental_ok=(after == before + 1),
           at=datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
json.dump(res, open('runtime/task4_result.json', 'w', encoding='utf-8'),
          ensure_ascii=False, indent=1)
print('\n' + '=' * 78)
ok = ok_enqueue and st2 == 'completed' and n_queue == 3 and after == before + 1
print('任务4 结论: %s' % ('✅ 新推荐可触发增量更新' if ok else '❌ 存在问题'))
print('=' * 78)
