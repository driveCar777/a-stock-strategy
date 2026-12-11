# -*- coding: utf-8 -*-
p = r'D:\DeepseekHarness\股票分析投资\data_warehouse\stage_c\c3_dec2026_coverage.py'
s = open(p, encoding='utf-8').read()
bad = "tc = next((x for x in ('trade_date', 'trade_time', 'datetime', 'date')\\n                   if x in df.columns), None)"
good = "tc = next((x for x in ('trade_date', 'trade_time', 'datetime', 'date') if x in df.columns), None)"
assert bad in s, 'pattern not found'
s = s.replace(bad, good)
open(p, 'w', encoding='utf-8').write(s)
print('fixed')
