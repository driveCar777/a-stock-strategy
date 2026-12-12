# -*- coding: utf-8 -*-
r"""验证 stk_auction_o 是否为 A 股完整源（可替代截断的 stk_auction）"""
import os
import sys
import json
import re

ROOT = r'D:\DeepseekHarness\股票分析投资'
os.chdir(ROOT)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, '.pylibs'))
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
import pandas as pd
import apiclient as ac

A_PREFIX = {'SH': ('600', '601', '603', '605', '688', '689'),
            'SZ': ('000', '001', '002', '003', '300', '301'),
            'BJ': ('430', '830', '831', '832', '833', '834', '835', '836',
                   '837', '838', '839', '870', '871', '872', '873', '874',
                   '875', '876', '877', '878', '879', '920')}


def is_a(code):
    m = re.match(r'^(\d{6})\.(SH|SZ|BJ)$', str(code))
    return bool(m) and any(m.group(1).startswith(p) for p in A_PREFIX[m.group(2)])


print('=' * 78)
print('验证 stk_auction_o 是否为 A 股完整源')
print('=' * 78)

for DAY in ['20250319', '20250415', '20260601', '20261204']:
    print('\n[%s]' % DAY)
    for api in ('stk_auction', 'stk_auction_o'):
        try:
            r = ac.call(api, {'trade_date': DAY}, retries=1)
            it = r.get('items') or []
            f = r.get('fields') or []
            if not it:
                print('  %-16s 0 条' % api)
                continue
            df = pd.DataFrame(it, columns=f)
            codes = df['ts_code'].astype(str).tolist()
            a = sum(1 for x in codes if is_a(x))
            print('  %-16s %5d 条  A股%5d  非A股%4d  fields=%s'
                  % (api, len(it), a, len(it) - a,
                     ','.join(f[:6])))
        except Exception as e:
            print('  %-16s ❌ %s' % (api, str(e)[:70]))

print('\n' + '=' * 78)
print('结论')
print('=' * 78)
print('  若 stk_auction_o 在各日都返回 ~5,58x 只 A 股 -> 可作为 A 股竞价完整源')
print('  若 stk_auction 在截断日只返回 ~1,48x A 股 -> 确认截断，不可用作 A 股覆盖统计')
