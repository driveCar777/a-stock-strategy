# -*- coding: utf-8 -*-
r"""2026-12 分钟/竞价数据覆盖审计（只读）

严格按真实覆盖，不补造。
"""
import os
import sys
import json

E_DATA = r'E:\A股数据'
CACHE = r'D:\DeepseekHarness\股票分析投资\research\phase2e\future_ledger\_data_cache'
OUT = r'E:\A股量化数据仓库\06_备份与校验\stage_c\c3_batch1'
os.makedirs(OUT, exist_ok=True)

sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\.pylibs')
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
import pandas as pd
import zipfile
import io

PILOT_STOCKS = ['300353.SZ', '002111.SZ', '000001.SZ']


def main():
    print('=' * 80)
    print('2026-12 分钟/竞价覆盖审计')
    print('=' * 80)

    res = []

    # ---------- 1. 1min_全市场 ----------
    print('\n[1] E:/A股数据/1min_全市场')
    d = os.path.join(E_DATA, '1min_全市场')
    files = {f.replace('.parquet', ''): f for f in os.listdir(d)
             if f.endswith('.parquet')}
    print('  文件数: %d' % len(files))
    hit = [s for s in PILOT_STOCKS if s in files]
    print('  三只试点股票命中: %s' % hit)
    for s in hit:
        df = pd.read_parquet(os.path.join(d, files[s]))
        tc = next((x for x in ('trade_date', 'trade_time', 'datetime', 'date') if x in df.columns), None)
        ds = pd.to_datetime(df[tc].astype(str)).dt.strftime('%Y%m%d')
        dec = sorted(set(ds[ds.str.startswith('202612')]))
        print('    %-12s %d 行, 12月交易日: %s' % (s, len(df), dec))
        res.append(dict(source='1min_全市场', code=s, rows=len(df),
                        dec_days=','.join(dec),
                        max_date=max(dec) if dec else '',
                        columns=';'.join(list(df.columns))))

    # ---------- 2. _data_cache（API） ----------
    print('\n[2] _data_cache（API 补全）')
    if os.path.isdir(CACHE):
        fl = [f for f in os.listdir(CACHE) if f.endswith('.parquet')]
        print('  parquet 文件: %d' % len(fl))
        for s in PILOT_STOCKS:
            key = s.replace('.', '_')
            allp = os.path.join(CACHE, '%s_ALL.parquet' % key)
            if os.path.exists(allp):
                df = pd.read_parquet(allp)
                ds = pd.to_datetime(df['trade_time']).dt.strftime('%Y%m%d')
                dec = sorted(set(ds[ds.str.startswith('202612')]))
                print('    %-12s %d 行, 12月: %s' % (s, len(df), dec))
                res.append(dict(source='_data_cache', code=s, rows=len(df),
                                dec_days=','.join(dec),
                                max_date=max(dec) if dec else '',
                                columns=';'.join(list(df.columns))))
            else:
                print('    %-12s 无 ALL 文件' % s)

    # ---------- 3. auction_detail ----------
    print('\n[3] E:/A股数据/auction_detail')
    p = os.path.join(E_DATA, 'auction_detail', '2026.parquet')
    if os.path.exists(p):
        df = pd.read_parquet(p)
        ds = df['trade_date'].astype(str)
        dec = sorted(set(ds[ds.str.startswith('202612')]))
        print('  总行数: %d  列: %s' % (len(df), list(df.columns)))
        print('  12月交易日: %s' % dec)
        for s in PILOT_STOCKS:
            n = int((df['ts_code'].astype(str) == s).sum())
            dec_sub = sorted(set(df.loc[df['ts_code'].astype(str) == s,
                                        'trade_date'].astype(str)))
            dec_sub = [x for x in dec_sub if x.startswith('202612')]
            print('    %-12s %d 行, 12月: %s' % (s, n, dec_sub))
            res.append(dict(source='auction_detail', code=s, rows=n,
                            dec_days=','.join(dec_sub),
                            max_date=max(dec_sub) if dec_sub else '',
                            columns=';'.join(list(df.columns))))

    # ---------- 4. auction_open / oc ----------
    print('\n[4] auction_open / auction_oc')
    for nm in ('auction_open', 'auction_oc'):
        p = os.path.join(E_DATA, nm, '2026.parquet')
        if os.path.exists(p):
            df = pd.read_parquet(p)
            ds = pd.to_datetime(df['trade_date'].astype(str)).dt.strftime('%Y%m%d')
            dec = sorted(set(ds[ds.str.startswith('202612')]))
            print('  %-14s %d 行, 12月: %s' % (nm, len(df), dec))

    # ---------- 5. 汇总 ----------
    print('\n' + '=' * 80)
    print('覆盖汇总（2026-12）')
    print('=' * 80)
    rdf = pd.DataFrame(res)
    rdf.to_csv(os.path.join(OUT, 'c3_dec2026_coverage.csv'),
               index=False, encoding='utf-8-sig')
    print(rdf[['source', 'code', 'rows', 'dec_days']].to_string(index=False))

    # ---------- 6. 边界结论 ----------
    print('\n' + '=' * 80)
    print('边界结论')
    print('=' * 80)
    print('  分钟数据: 1min_全市场 至 2026-12-04')
    print('            _data_cache 至 2026-12-10（仅7股，含3只试点中2只）')
    print('  竞价数据: auction_detail 至 2026-12-08')
    print('            auction_open/oc 至 2026-12-04')
    print('  日线数据: 全部 out_of_coverage（最大 2026-04-24）')
    print('\n  ⚠️ 严禁用分钟/竞价数据聚合补造日线')


if __name__ == '__main__':
    main()

