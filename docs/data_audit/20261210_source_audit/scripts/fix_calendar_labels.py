# -*- coding: utf-8 -*-
"""修正交易日历置信度字段

旧字段 confidence = high / candidate（容易被误读为"官方确认"）
新字段：
  observation = multi_source_observed / single_source_candidate
  n_sources   = 来源数量
  sources     = 来源名称（已有）

输出：trading_calendar.csv（覆盖） + trading_calendar_v2.csv（新名）
"""
import os
import csv

P = r'D:\DeepseekHarness\股票分析投资\docs\data_audit\20261210_source_audit\reports\trading_calendar.csv'
rows = list(csv.DictReader(open(P, encoding='utf-8-sig')))
print('原记录: %d' % len(rows))

out = []
for r in rows:
    srcs = r.get('sources', '')
    n = len([s for s in srcs.split('|') if s])
    obs = 'multi_source_observed' if n >= 2 else 'single_source_candidate'
    out.append(dict(
        trade_date=r['trade_date'], year=r['year'], weekday=r['weekday'],
        observation=obs, n_sources=n, sources=srcs,
        note='候选日历，非交易所官方；多源出现≠官方确认',
    ))

P2 = os.path.join(os.path.dirname(P), 'trading_calendar_v2.csv')
with open(P2, 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.DictWriter(f, fieldnames=list(out[0].keys()))
    w.writeheader()
    w.writerows(out)
print('已生成 trading_calendar_v2.csv（%d 行）' % len(out))

from collections import Counter
c = Counter(x['observation'] for x in out)
for k, v in c.items():
    print('  %-26s %d' % (k, v))
