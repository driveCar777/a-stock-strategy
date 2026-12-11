# -*- coding: utf-8 -*-
"""修复 C1 审计：跨源比对需读全年，不能用 nrows=800"""
p = r'D:\DeepseekHarness\股票分析投资\data_warehouse\stage_c\c1_independent_audit.py'
s = open(p, encoding='utf-8').read()

# 1) BDP_None 读全量
s = s.replace(
    "            df = pd.read_csv(io.BytesIO(raw), encoding=enc, nrows=800)\n            break",
    "            df = pd.read_csv(io.BytesIO(raw), encoding=enc)\n            break")

# 2) BDP_All 读全量
s = s.replace(
    "            df2 = pd.read_csv(io.BytesIO(raw), encoding=enc, nrows=800)\n            break",
    "            df2 = pd.read_csv(io.BytesIO(raw), encoding=enc)\n            break")

# 3) A2 的体积过滤会丢行，改为在 A2 内部用副本过滤
s = s.replace(
    """    df['v'] = pd.to_numeric(df['成交量（股）'], errors='coerce')
    df['a'] = pd.to_numeric(df['成交额（元）'], errors='coerce')
    df['c'] = pd.to_numeric(df['收盘价'], errors='coerce')
    df = df[(df['v'] > 0) & (df['c'] > 0)].dropna()
    r2 = ((df['a'] / df['v']) / df['c']).median()""",
    """    df['v'] = pd.to_numeric(df['成交量（股）'], errors='coerce')
    df['a'] = pd.to_numeric(df['成交额（元）'], errors='coerce')
    df['c'] = pd.to_numeric(df['收盘价'], errors='coerce')
    dq = df[(df['v'] > 0) & (df['c'] > 0)].dropna(subset=['v', 'a', 'c'])
    r2 = ((dq['a'] / dq['v']) / dq['c']).median()""")

s = s.replace(
    """    df2['v'] = pd.to_numeric(df2['成交量（手）'], errors='coerce')
    df2['a'] = pd.to_numeric(df2['成交额（千元）'], errors='coerce')
    df2['c'] = pd.to_numeric(df2['收盘价'], errors='coerce')
    df2 = df2[(df2['v'] > 0) & (df2['c'] > 0)].dropna()
    r3 = ((df2['a'] / df2['v']) / df2['c']).median()""",
    """    df2['v'] = pd.to_numeric(df2['成交量（手）'], errors='coerce')
    df2['a'] = pd.to_numeric(df2['成交额（千元）'], errors='coerce')
    df2['c'] = pd.to_numeric(df2['收盘价'], errors='coerce')
    dq2 = df2[(df2['v'] > 0) & (df2['c'] > 0)].dropna(subset=['v', 'a', 'c'])
    r3 = ((dq2['a'] / dq2['v']) / dq2['c']).median()""")

open(p, 'w', encoding='utf-8').write(s)
print('已修正')
