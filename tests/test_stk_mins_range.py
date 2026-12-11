# -*- coding: utf-8 -*-
r"""测试 stk_mins 多日范围拉取能力（决定55只股票补数成本）"""
import os
import sys
import json

ROOT = r'D:\DeepseekHarness\股票分析投资'
os.chdir(ROOT)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, '.pylibs'))
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
import pandas as pd
import apiclient as ac

print('=' * 78)
print('stk_mins 多日范围能力测试')
print('=' * 78)

tests = [
    ('单日', '2026-12-04 09:00:00', '2026-12-04 15:30:00'),
    ('2日', '2026-12-03 09:00:00', '2026-12-04 15:30:00'),
    ('5交易日', '2026-11-27 09:00:00', '2026-12-04 15:30:00'),
    ('1整月', '2026-11-01 09:00:00', '2026-11-30 15:30:00'),
    ('3个月', '2026-09-01 09:00:00', '2026-11-30 15:30:00'),
]
res = []
for label, s, e in tests:
    try:
        r = ac.call('stk_mins', {'ts_code': '000001.SZ', 'freq': '1min',
                                 'start_date': s, 'end_date': e})
        items = r.get('items') or []
        if items:
            df = pd.DataFrame(items, columns=r['fields'])
            df['d'] = pd.to_datetime(df['trade_time'].astype(str)).dt.strftime('%Y-%m-%d')
            nd = df['d'].nunique()
            print('  %-10s %6d 条  %3d 日  %s ~ %s'
                  % (label, len(items), nd, df['d'].min(), df['d'].max()))
        else:
            nd = 0
            print('  %-10s 0 条' % label)
        res.append(dict(label=label, start=s, end=e, rows=len(items),
                        days=nd))
    except Exception as ex:
        print('  %-10s ❌ %s' % (label, str(ex)[:80]))
        res.append(dict(label=label, error=str(ex)[:100]))

print('\n[结论]')
ok_range = [r for r in res if r.get('days', 0) > 1]
if ok_range:
    print('  ✅ 支持多日范围一次拉取')
    for r in ok_range:
        print('    %s: %d 日 %d 条' % (r['label'], r['days'], r['rows']))
    print('  => 55只股票补数成本大幅降低')
else:
    print('  ❌ 不支持多日范围，只能单日拉取')

json.dump(res, open(os.path.join(ROOT, 'runtime',
                                 'stk_mins_range_test.json'), 'w',
                    encoding='utf-8'), ensure_ascii=False, indent=1)
