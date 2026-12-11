# -*- coding: utf-8 -*-
"""修复 C2：SRC013 补日线行 + BDP_1d_price 口径 + 查询接口空表保护"""

# ---- 1. c2_standardize.py ----
p1 = r'D:\DeepseekHarness\股票分析投资\data_warehouse\stage_c\c2_standardize.py'
s = open(p1, encoding='utf-8').read()

# BDP_1d_price: 价格未复权（adj_factor单独提供）
s = s.replace(
    "                    adj_factor=float(r['adj_factor'])\n"
    "                    if pd.notna(r['adj_factor']) else None,\n"
    "                    adjustment_type='unknown',",
    "                    adj_factor=float(r['adj_factor'])\n"
    "                    if pd.notna(r['adj_factor']) else None,\n"
    "                    adjustment_type='none',")

# SRC013 增加日线行（在快照循环前）
old = """        for _, r in sub.iterrows():
            for fld in IN_SNAPSHOT:
                if fld not in s13.columns:
                    continue"""
new = """        for _, r in sub.iterrows():
            # 日线行（与 SRC012 同结构）
            daily_rows.append(dict(
                trade_date=r['d'], code=code, name=str(r['name']),
                open=None, high=float(r['day_h']), low=float(r['day_l']),
                close=float(r['day_c']), pre_close=None,
                volume=float(r['vol']) * 100, amount=float(r['amount']),
                adj_factor=None, adjustment_type='unknown',
                source_id='SRC013', source_file='2025.parquet',
                source_row=None, data_status='normal',
                quality_flags='no_open;no_pre_close;vol_converted_lot_to_share'))
            for fld in IN_SNAPSHOT:
                if fld not in s13.columns:
                    continue"""
assert old in s
s = s.replace(old, new)
open(p1, 'w', encoding='utf-8').write(s)
print('c2_standardize.py 已修正')

# ---- 2. query_api.py ----
p2 = r'D:\DeepseekHarness\股票分析投资\data_warehouse\05_query\query_api.py'
s2 = open(p2, encoding='utf-8').read()
old2 = """    p = _daily_path(int(trade_date[:4]))
    df = pd.read_parquet(p) if os.path.exists(p) else pd.DataFrame()
    out = []"""
new2 = """    p = _daily_path(int(trade_date[:4]))
    if os.path.exists(p):
        df = pd.read_parquet(p)
    else:
        df = pd.DataFrame(columns=['code', 'trade_date', 'source_id',
                                   'data_status', 'quality_flags'])
    out = []"""
assert old2 in s2
s2 = s2.replace(old2, new2)
open(p2, 'w', encoding='utf-8').write(s2)
print('query_api.py 已修正')
