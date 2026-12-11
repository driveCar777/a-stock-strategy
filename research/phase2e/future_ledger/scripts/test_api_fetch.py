# -*- coding: utf-8 -*-
"""测试 API 拉取最新行情（查漏补缺验证）"""
import sys
import os

sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\.pylibs')
import pandas as pd

try:
    import apiclient as ac
except Exception as e:
    print('导入失败:', e)
    sys.exit(1)

print('=' * 70)
print('API 连通性测试')
print('=' * 70)

CASES = [
    ('002111.SZ', '2026-12-11', '今日新推荐'),
    ('002111.SZ', '2026-12-10', '昨日'),
    ('002111.SZ', '2026-12-08', '12-08'),
    ('300353.SZ', '2026-12-08', '东土科技 12-08'),
    ('002272.SZ', '2026-12-10', '川润股份 12-10'),
]

for code, date, label in CASES:
    try:
        d = ac.call('stk_mins', {'ts_code': code, 'freq': '1min',
                                 'start_date': date + ' 09:00:00',
                                 'end_date': date + ' 15:30:00'})
        df = ac.to_df(d)
        if len(df) == 0:
            print('  %-12s %s [%s]: 0 行（无数据）' % (code, date, label))
        else:
            df['trade_time'] = pd.to_datetime(df['trade_time'])
            print('  %-12s %s [%s]: %d 行, %s ~ %s'
                  % (code, date, label, len(df),
                     df['trade_time'].min(), df['trade_time'].max()))
            print('      首行: O=%.2f H=%.2f L=%.2f C=%.2f'
                  % (float(df.iloc[0]['open']), float(df.iloc[0]['high']),
                     float(df.iloc[0]['low']), float(df.iloc[0]['close'])))
    except Exception as e:
        print('  %-12s %s [%s]: 错误 %s' % (code, date, label, str(e)[:100]))

print('\n' + '=' * 70)
print('测试日线接口')
print('=' * 70)
for code, date in [('002111.SZ', '2026-12-11'), ('002111.SZ', '2026-12-10')]:
    for api in ('stk_daily', 'daily'):
        try:
            d = ac.call(api, {'ts_code': code, 'trade_date': date})
            df = ac.to_df(d)
            print('  %s %s [%s]: %d 行' % (api, code, date, len(df)))
            if len(df):
                print('      %s' % df.head(1).to_string())
            break
        except Exception as e:
            print('  %s %s [%s]: %s' % (api, code, date, str(e)[:80]))
