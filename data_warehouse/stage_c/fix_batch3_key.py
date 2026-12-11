# -*- coding: utf-8 -*-
"""修正：auction_oc 主键改为 (code, trade_date, src_tag) + 更新 manifest"""
import os
import json

STAGE3 = r'E:\A股量化数据仓库\03_标准化数据\staging\c3_batch3_auction'
AUD = r'E:\A股量化数据仓库\06_备份与校验\stage_c\c3_batch3'

# 1. 更新 manifest：记录 auction_oc 双记录结构与正确主键
mp = os.path.join(STAGE3, 'manifest.json')
with open(mp, encoding='utf-8') as f:
    man = json.load(f)

man['primary_keys'] = {
    'auction_detail': ['code', 'trade_date'],
    'auction_open': ['code', 'trade_date'],
    'auction_oc': ['code', 'trade_date', 'src_tag'],
}
man['auction_oc_structure'] = dict(
    note='auction_oc 每个(股票,交易日)有 2 条记录',
    src_tag_values=['stk_auction_o（开盘集合竞价）',
                    'stk_auction_c（收盘集合竞价）'],
    evidence='原始 auction_oc/2026.parquet 同股同日 2 行，src 字段区分',
    implication='主键必须含 src_tag；开盘/收盘竞价不可混同',
)
man['corrections'] = man.get('corrections', []) + [dict(
    at='2026-12-11',
    issue='初版审计用 (code, trade_date) 作 auction_oc 主键，误报 12 组重复',
    root_cause='auction_oc 含开盘/收盘两种竞价，每(股,日)2条',
    fix='主键改为 (code, trade_date, src_tag)；数据本身正确无需重转',
)]
with open(mp, 'w', encoding='utf-8') as f:
    json.dump(man, f, ensure_ascii=False, indent=1)
print('manifest 已更新: %s' % mp)

# 2. 生成修正后的覆盖报告
import sys
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\.pylibs')
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
import pandas as pd

a1 = pd.read_parquet(os.path.join(STAGE3, 'auction_detail.parquet'))
a2 = pd.read_parquet(os.path.join(STAGE3, 'auction_open.parquet'))
a3 = pd.read_parquet(os.path.join(STAGE3, 'auction_oc.parquet'))

rows = []
for nm, d, key in [('auction_detail', a1, ['code', 'trade_date']),
                   ('auction_open', a2, ['code', 'trade_date']),
                   ('auction_oc', a3, ['code', 'trade_date', 'src_tag'])]:
    rows.append(dict(
        source=nm, rows=len(d),
        key=','.join(key),
        dup_on_key=int(d.duplicated(key).sum()),
        unique_key=d[key].drop_duplicates().shape[0],
        n_stock=d['code'].nunique(),
        n_day=d['trade_date'].nunique(),
        days=','.join(sorted(d['trade_date'].unique())),
        volume_unit=','.join(sorted(d['volume_unit'].unique())),
    ))
rdf = pd.DataFrame(rows)
os.makedirs(AUD, exist_ok=True)
p = os.path.join(AUD, 'c3_batch3_auction_audit_corrected.csv')
rdf.to_csv(p, index=False, encoding='utf-8-sig')
print('\n修正后覆盖报告:')
print(rdf.to_string(index=False))
print('\n已写: %s' % p)
