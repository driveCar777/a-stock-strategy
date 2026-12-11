# -*- coding: utf-8 -*-
r"""真实竞价历史缺口补数（28 日 × 1 次调用）

串行、单进程、staging -> 校验 -> 事务入库 -> 缺口状态更新
"""
import os
import sys
import json
import time
import sqlite3
import datetime

ROOT = r'D:\DeepseekHarness\股票分析投资'
DB = os.path.join(ROOT, 'stock_strategy', 'data', 'stock.db')
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, '.pylibs'))
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
from daily_data_updater import core as U
from daily_data_updater import downloader as DL

OUT = os.path.join(ROOT, 'runtime')
os.makedirs(OUT, exist_ok=True)

print('=' * 78)
print('竞价历史缺口真实补数')
print('=' * 78)

cal = U.load_calendar()
today = datetime.date.today().strftime('%Y-%m-%d')
recent = [x for x in cal if x <= today][-30:]
c = sqlite3.connect(DB, timeout=30)
have = set(r[0] for r in c.execute(
    'SELECT DISTINCT trade_date FROM auction_data'))
c.close()
missing = [x for x in recent if x not in have]
print('  应有 %d 日，已有 %d 日，缺 %d 日'
      % (len(recent), len(recent) - len(missing), len(missing)))
print('  待补: %s' % missing)

result = dict(started_at=U.now(), days=missing, done=[], failed=[],
              total_rows=0, inserted=0, replaced=0)
t0 = time.time()
for i, d in enumerate(missing, 1):
    print('\n  [%d/%d] %s' % (i, len(missing), d))
    U.register_gap('auction_data', d, None, 'backfill')
    U.update_gap_status('auction_data', d, None, 'downloading', 'backfill')
    try:
        r = DL.download_auction(d, 'detail')
        if not r['ok']:
            print('    下载失败: %s' % r.get('error'))
            U.update_gap_status('auction_data', d, None,
                                'source_unavailable', str(r.get('error'))[:80])
            result['failed'].append(dict(day=d, error=r.get('error')))
            continue
        df = r['df']
        cls = DL.classify_auction_nulls(df)
        w = DL.write_auction_db(df, 'detail')
        print('    下载 %d 行 (%d 股), 入库 +%d 更新%d, 空价%d(停牌类%d)'
              % (r['rows'], cls.get('valid', 0) + cls.get('suspended_like', 0),
                 w['inserted'], w['replaced'], cls['null_price'],
                 cls['suspended_like']))
        U.update_gap_status('auction_data', d, None, 'completed',
                            'backfill_verified')
        result['done'].append(dict(day=d, rows=r['rows'],
                                   inserted=w['inserted'],
                                   replaced=w['replaced'],
                                   null_price=cls['null_price']))
        result['total_rows'] += r['rows']
        result['inserted'] += w['inserted']
        result['replaced'] += w['replaced']
    except Exception as e:
        print('    异常: %s' % str(e)[:100])
        U.update_gap_status('auction_data', d, None, 'failed', str(e)[:80])
        result['failed'].append(dict(day=d, error=str(e)[:120]))

elapsed = time.time() - t0
result['elapsed_sec'] = round(elapsed, 1)
result['finished_at'] = U.now()

print('\n' + '=' * 78)
print('补数结果')
print('=' * 78)
print('  成功 %d 日 / 失败 %d 日' % (len(result['done']),
                                     len(result['failed'])))
print('  下载 %d 行, 新增 %d, 更新 %d'
      % (result['total_rows'], result['inserted'], result['replaced']))
print('  耗时 %.1f 秒 (%.2f 秒/日)' % (elapsed, elapsed / max(1, len(missing))))

# 验证
c = sqlite3.connect(DB, timeout=30)
r = c.execute('SELECT COUNT(DISTINCT ts_code),MIN(trade_date),'
              'MAX(trade_date),COUNT(DISTINCT trade_date),COUNT(*) '
              'FROM auction_data').fetchone()
print('\n  补数后 auction_data: %d 股, %s ~ %s, %d 日, %d 行'
      % (r[0], r[1], r[2], r[3], r[4]))
# 仍缺
have2 = set(x[0] for x in c.execute('SELECT DISTINCT trade_date FROM auction_data'))
still = [x for x in recent if x not in have2]
print('  近30日仍缺: %d 日 %s' % (len(still), still))
result['final'] = dict(stocks=r[0], min=r[1], max=r[2], days=r[3],
                       rows=r[4], still_missing=still)
c.close()

p = os.path.join(OUT, 'auction_backfill_result.json')
json.dump(result, open(p, 'w', encoding='utf-8'),
          ensure_ascii=False, indent=1)
print('\n已写 %s' % p)
