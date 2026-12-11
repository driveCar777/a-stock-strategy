# -*- coding: utf-8 -*-
r"""重建 gap 表 + 统一 auction_data 日期格式"""
import os
import sys
import sqlite3

ROOT = r'D:\DeepseekHarness\股票分析投资'
DB = os.path.join(ROOT, 'stock_strategy', 'data', 'stock.db')
c = sqlite3.connect(DB, timeout=60)
cur = c.cursor()

print('=' * 70)
print('[1] 重建 data_gap_tasks（派生表，安全重建）')
before = cur.execute('SELECT COUNT(*) FROM data_gap_tasks').fetchone()[0]
cur.execute('DROP TABLE IF EXISTS data_gap_tasks')
cur.execute("""CREATE TABLE data_gap_tasks (
    gap_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    data_type   TEXT NOT NULL,
    trade_date  TEXT NOT NULL,
    ts_code     TEXT NOT NULL DEFAULT '',
    status      TEXT NOT NULL DEFAULT 'pending',
    reason      TEXT,
    attempts    INTEGER DEFAULT 0,
    last_try_at TEXT,
    created_at  TEXT NOT NULL,
    updated_at  TEXT,
    UNIQUE(data_type, trade_date, ts_code)
)""")
c.commit()
print('  已重建（%d 行 -> 0 行，ts_code 改为 NOT NULL DEFAULT \'\'）' % before)

print('\n[2] auction_data 日期格式统一')
rows = cur.execute("SELECT DISTINCT trade_date FROM auction_data").fetchall()
fmts = {}
for (d,) in rows:
    fmts[len(str(d))] = fmts.get(len(str(d)), 0) + 1
print('  格式分布: %s' % fmts)
n8 = cur.execute("SELECT COUNT(*) FROM auction_data WHERE length(trade_date)=8").fetchone()[0]
if n8:
    cur.execute("""DELETE FROM auction_data WHERE rowid IN (
        SELECT a.rowid FROM auction_data a
        JOIN auction_data b
          ON a.ts_code=b.ts_code AND a.auction_type=b.auction_type
         AND b.trade_date = substr(a.trade_date,1,4)||'-'||
            substr(a.trade_date,5,2)||'-'||substr(a.trade_date,7,2)
        WHERE length(a.trade_date)=8)""")
    cur.execute("""UPDATE auction_data
        SET trade_date = substr(trade_date,1,4)||'-'||
            substr(trade_date,5,2)||'-'||substr(trade_date,7,2)
        WHERE length(trade_date)=8""")
    c.commit()
    print('  转换 %d 行' % n8)
rows = cur.execute("SELECT DISTINCT trade_date FROM auction_data ORDER BY 1").fetchall()
print('  统一后: %d 个日期, %s ~ %s' % (len(rows), rows[0][0], rows[-1][0]))

print('\n[3] 最终覆盖')
for t, col in [('daily_bars', 'ts_code'), ('minute_bars', 'ts_code'),
               ('auction_data', 'ts_code')]:
    r = cur.execute('SELECT COUNT(DISTINCT %s),MIN(trade_date),'
                    'MAX(trade_date),COUNT(*) FROM %s' % (col, t)).fetchone()
    print('  %-14s %6d 股  %s ~ %s  %d 行' % (t, r[0], r[1], r[2], r[3]))
c.close()
print('\n✅ 完成')
