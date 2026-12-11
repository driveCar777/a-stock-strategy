# -*- coding: utf-8 -*-
r"""修复：
1. data_gap_tasks UNIQUE 含 NULL ts_code 导致重复 -> 用 ts_code='' 代替 NULL
2. 竞价空价格应分类为 suspended，不是校验失败
3. 清理已有重复 gap 行
"""
import os
import sys
import sqlite3

ROOT = r'D:\DeepseekHarness\股票分析投资'
DB = os.path.join(ROOT, 'stock_strategy', 'data', 'stock.db')
sys.path.insert(0, ROOT)

# ---------- 1. core.register_gap / update_gap_status 用 '' 代替 NULL ----------
p = os.path.join(ROOT, 'daily_data_updater', 'core.py')
s = open(p, encoding='utf-8').read()

old = """        c.execute(\"\"\"INSERT INTO data_gap_tasks(
            data_type, trade_date, ts_code, status, reason, created_at,
            updated_at) VALUES (?,?,?,?,?,?,?)
            ON CONFLICT(data_type, trade_date, ts_code) DO UPDATE SET
              reason=excluded.reason, updated_at=excluded.updated_at\"\"\",
            (data_type, trade_date, ts_code, 'pending', reason, now(), now()))"""
new = """        # NULL 在 UNIQUE 中视为互不相同 -> 用 '' 代替 NULL 保证幂等
        k = ts_code if ts_code else ''
        c.execute(\"\"\"INSERT INTO data_gap_tasks(
            data_type, trade_date, ts_code, status, reason, created_at,
            updated_at) VALUES (?,?,?,?,?,?,?)
            ON CONFLICT(data_type, trade_date, ts_code) DO UPDATE SET
              reason=excluded.reason, updated_at=excluded.updated_at\"\"\",
            (data_type, trade_date, k, 'pending', reason, now(), now()))"""
if old in s:
    s = s.replace(old, new)
    print('✅ register_gap 已改为 ts_code=\'\' ')
else:
    print('⚠️ register_gap 锚点未找到，跳过')

old2 = """        c.execute(\"\"\"UPDATE data_gap_tasks
            SET status=?, reason=COALESCE(?,reason), attempts=attempts+1,
                last_try_at=?, updated_at=?
            WHERE data_type=? AND trade_date=?
              AND (ts_code IS ? OR ts_code=?)\"\"\",
            (status, reason, now(), now(), data_type, trade_date,
             ts_code, ts_code))"""
new2 = """        k = ts_code if ts_code else ''
        c.execute(\"\"\"UPDATE data_gap_tasks
            SET status=?, reason=COALESCE(?,reason), attempts=attempts+1,
                last_try_at=?, updated_at=?
            WHERE data_type=? AND trade_date=? AND ts_code=?\"\"\",
            (status, reason, now(), now(), data_type, trade_date, k))"""
if old2 in s:
    s = s.replace(old2, new2)
    print('✅ update_gap_status 已修正')
else:
    print('⚠️ update_gap_status 锚点未找到')

open(p, 'w', encoding='utf-8').write(s)

# ---------- 2. 清理已有重复 gap 行 ----------
c = sqlite3.connect(DB, timeout=30)
before = c.execute('SELECT COUNT(*) FROM data_gap_tasks').fetchone()[0]
c.execute("""UPDATE data_gap_tasks SET ts_code='' WHERE ts_code IS NULL""")
c.execute("""DELETE FROM data_gap_tasks WHERE gap_id NOT IN (
    SELECT MIN(gap_id) FROM data_gap_tasks
    GROUP BY data_type, trade_date, ts_code)""")
c.commit()
after = c.execute('SELECT COUNT(*) FROM data_gap_tasks').fetchone()[0]
print('✅ 清理重复 gap: %d -> %d' % (before, after))
c.close()

# ---------- 3. downloader 竞价校验：空价格分类 ----------
p2 = os.path.join(ROOT, 'daily_data_updater', 'downloader.py')
s2 = open(p2, encoding='utf-8').read()
if 'classify_auction_nulls' not in s2:
    s2 += '''

def classify_auction_nulls(df):
    """区分空价格的真实原因（停牌/无竞价），不当作错误"""
    import pandas as pd
    n = len(df)
    null_px = df['price'].isna() if 'price' in df.columns else pd.Series([False]*n)
    zero_vol = (df['vol'].fillna(0) == 0) if 'vol' in df.columns else pd.Series([False]*n)
    suspended = int((null_px & zero_vol).sum())
    invalid = int((null_px & ~zero_vol).sum())
    return dict(total=n, null_price=int(null_px.sum()),
                suspended_like=suspended, invalid=invalid,
                valid=int((~null_px).sum()),
                note='空价格+零量=疑似停牌/无竞价（保持NULL，不补造）；'
                     '空价格但有量=异常需复核')
'''
    open(p2, 'w', encoding='utf-8').write(s2)
    print('✅ 已加 classify_auction_nulls')
else:
    print('ℹ️ classify_auction_nulls 已存在')

print('\n验证空价格分类：')
import pandas as pd
p3 = None
for f in os.listdir(r'E:\A股量化数据仓库\03_标准化数据\staging\daily_updater'):
    if f.startswith('auction_detail_20261028'):
        p3 = os.path.join(r'E:\A股量化数据仓库\03_标准化数据\staging\daily_updater', f)
if p3:
    df = pd.read_parquet(p3)
    from daily_data_updater.downloader import classify_auction_nulls
    r = classify_auction_nulls(df)
    print('  %s' % r)
