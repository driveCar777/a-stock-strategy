# -*- coding: utf-8 -*-
p = r'D:\DeepseekHarness\股票分析投资\data_warehouse\stage_c\c3_batch3_auction.py'
s = open(p, encoding='utf-8').read()
old = "DAYS = ['20261201', '20261202', '20261203', '20261204',\n        '20261205', '20261208']"
new = "DAYS = ['20261201', '20261202', '20261203', '20261204',\n        '20261207', '20261208']   # 12-05 为周末非交易日"
assert old in s, 'not found'
s = s.replace(old, new)
open(p, 'w', encoding='utf-8').write(s)
print('已修正 DAYS：12-05 -> 12-07')
