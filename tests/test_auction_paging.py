# -*- coding: utf-8 -*-
r"""测试 stk_auction 分页/过滤能力 + 验证截断日修复可能"""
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

DAY = '20250319'   # 一个截断日

print('=' * 78)
print('stk_auction 分页/过滤能力测试')
print('=' * 78)

variants = [
    ('默认', {'trade_date': DAY}),
    ('limit=20000', {'trade_date': DAY, 'limit': 20000}),
    ('offset=8000', {'trade_date': DAY, 'offset': 8000}),
    ('page=2', {'trade_date': DAY, 'page': 2}),
    ('exchange=SH', {'trade_date': DAY, 'exchange': 'SH'}),
    ('ts_code=000001.SZ', {'trade_date': DAY, 'ts_code': '000001.SZ'}),
]
for label, params in variants:
    try:
        r = ac.call('stk_auction', params, retries=1)
        it = r.get('items') or []
        f = r.get('fields') or []
        print('  %-22s %5d 条  fields=%s' % (label, len(it), f[:4]))
        if label == 'ts_code=000001.SZ' and it:
            print('      -> 单股过滤 %s' % ('✅ 支持' if len(it) <= 2
                                            else '❌ 不支持(返回%d)' % len(it)))
    except Exception as e:
        print('  %-22s ❌ %s' % (label, str(e)[:70]))

# ---------- 关键：检查截断日实际内容 ----------
print('\n[分析] 截断日 2025-03-19 返回内容的代码类型分布')
try:
    r = ac.call('stk_auction', {'trade_date': DAY}, retries=1)
    it = r.get('items') or []
    f = r.get('fields') or []
    df = pd.DataFrame(it, columns=f)
    print('  返回 %d 条' % len(df))
    import re
    A_PREFIX = {'SH': ('600', '601', '603', '605', '688', '689'),
                'SZ': ('000', '001', '002', '003', '300', '301'),
                'BJ': ('430', '830', '831', '832', '833', '834', '835',
                       '836', '837', '838', '839', '870', '871', '872',
                       '873', '874', '875', '876', '877', '878', '879',
                       '920')}
    def is_a(code):
        m = re.match(r'^(\d{6})\.(SH|SZ|BJ)$', str(code))
        return bool(m) and any(m.group(1).startswith(p)
                               for p in A_PREFIX[m.group(2)])
    codes = df['ts_code'].astype(str).tolist()
    a = sum(1 for x in codes if is_a(x))
    print('  A股 %d, 非A股 %d' % (a, len(codes) - a))
    # 非A股前缀分布
    from collections import Counter
    pref = Counter()
    for x in codes:
        if not is_a(x):
            pref[str(x)[:4]] += 1
    print('  非A股前缀Top10: %s' % pref.most_common(10))
    print('  样例非A股: %s' % [x for x in codes if not is_a(x)][:8])
except Exception as e:
    print('  失败: %s' % str(e)[:100])
