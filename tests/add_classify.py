# -*- coding: utf-8 -*-
p = r'D:\DeepseekHarness\股票分析投资\daily_data_updater\downloader.py'
s = open(p, encoding='utf-8').read()
if 'def classify_auction_nulls' not in s:
    s += '''

def classify_auction_nulls(df):
    """区分空价格的真实原因（停牌/无竞价），不当作错误"""
    import pandas as pd
    n = len(df)
    if 'price' in df.columns:
        null_px = df['price'].isna()
    else:
        null_px = pd.Series([False] * n, index=df.index)
    if 'vol' in df.columns:
        zero_vol = (pd.to_numeric(df['vol'], errors='coerce').fillna(0) == 0)
    else:
        zero_vol = pd.Series([False] * n, index=df.index)
    suspended = int((null_px & zero_vol).sum())
    invalid = int((null_px & ~zero_vol).sum())
    return dict(total=n, null_price=int(null_px.sum()),
                suspended_like=suspended, invalid=invalid,
                valid=int((~null_px).sum()),
                note='空价格+零量=疑似停牌/无竞价（保持NULL不补造）；'
                     '空价格但有量=异常需复核')
'''
    open(p, 'w', encoding='utf-8').write(s)
    print('✅ 已添加 classify_auction_nulls')
else:
    print('ℹ️ 已存在')

# 验证
import sys, os
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\.pylibs')
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
from daily_data_updater import downloader as DL
print('验证:', hasattr(DL, 'classify_auction_nulls'))
