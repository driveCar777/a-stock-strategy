# -*- coding: utf-8 -*-
r"""C3 第一批：日线数据源 staging 转换（小样本）

严格：
  * 不同复权口径分别存表，不混合
  * adj_factor 单独保留
  * SRC012/013 adjustment_type 保持 unknown
  * o930 不映射为 day_open
  * 只写 staging 目录
"""
import os
import sys
import io
import zipfile
import json
import datetime

BASE = r'E:\A股量化数据仓库\01_原始数据\百度网盘_2000-26.4'
STAGE = r'E:\A股量化数据仓库\03_标准化数据\staging\c3_batch1_daily'
AUD = r'E:\A股量化数据仓库\06_备份与校验\stage_c\c3_batch1'
os.makedirs(STAGE, exist_ok=True)
os.makedirs(AUD, exist_ok=True)

sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\.pylibs')
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
import pandas as pd
import numpy as np

STOCKS = ['300353', '002111', '000001']
# 样本窗口1：2025-12（None/Fwd/Bwd 覆盖）
W1 = ['2025-12-01', '2025-12-02', '2025-12-03', '2025-12-04',
      '2025-12-05', '2025-12-08', '2025-12-09', '2025-12-10']
# 样本窗口2：1995-01（仅 BDP_Daily_All 覆盖，验证早期历史路径）
W2 = ['1995-01-03', '1995-01-04', '1995-01-05', '1995-01-06']


def read_zip_csv(zp, member):
    with zipfile.ZipFile(zp) as z:
        raw = z.read(member)
    for enc in ('utf-8-sig', 'gbk', 'gb18030'):
        try:
            return pd.read_csv(io.BytesIO(raw), encoding=enc)
        except Exception:
            continue
    raise RuntimeError('decode')


def find_member(zp, code6):
    with zipfile.ZipFile(zp) as z:
        for n in z.namelist():
            if not n.endswith('/') and code6 in n:
                return n
    return None


def main():
    print('=' * 80)
    print('C3 第一批：日线 staging 转换')
    print('=' * 80)

    manifest = dict(
        batch='c3_batch1_daily',
        created_at=datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        stocks=STOCKS,
        windows=dict(w1='2025-12-01~2025-12-10', w2='1995-01-03~1995-01-06'),
        datasets={},
        rules=dict(
            no_mixed_adjustment=True,
            adj_factor_separate=True,
            src012_013_unknown_preserved=True,
            o930_not_day_open=True,
            volume_unit='股', amount_unit='元',
            missing_kept_null=True,
        ),
    )

    # ---------- 1. BDP_Daily_None / Fwd / Bwd ----------
    for adj, zname, label in [
        ('none', '不复权.zip', 'BDP_Daily_None'),
        ('forward', '前复权.zip', 'BDP_Daily_Fwd'),
        ('backward', '后复权.zip', 'BDP_Daily_Bwd'),
    ]:
        zp = os.path.join(BASE, r'股票更新至4.30\每只股票一个文件', zname)
        rows = []
        for code in STOCKS:
            mem = find_member(zp, code)
            if mem is None:
                continue
            df = read_zip_csv(zp, mem)
            df['dt'] = pd.to_datetime(df['日期'].astype(str), errors='coerce')
            sub = df[df['dt'].dt.strftime('%Y-%m-%d').isin(W1)]
            for _, r in sub.iterrows():
                rows.append(dict(
                    trade_date=r['dt'].strftime('%Y-%m-%d'),
                    code=code + ('.SH' if code.startswith('6') else '.SZ'),
                    name=str(r['名称']),
                    open=float(r['开盘价']), high=float(r['最高价']),
                    low=float(r['最低价']), close=float(r['收盘价']),
                    pre_close=float(r['前收盘价'])
                    if pd.notna(r['前收盘价']) else None,
                    volume=float(r['成交量（股）']),
                    amount=float(r['成交额（元）']),
                    adj_factor=None,
                    adjustment_type=adj,
                    source_id=label, source_file=mem,
                    data_status='normal', quality_flags=''))
        out = pd.DataFrame(rows)
        p = os.path.join(STAGE, 'daily_%s.parquet' % adj)
        if len(out):
            out.to_parquet(p, index=False)
        manifest['datasets'][label] = dict(
            rows=len(out), path=p, adjustment=adj,
            file_exists=os.path.exists(p))
        print('  %-16s %3d 行 -> %s' % (label, len(out), p))

    # ---------- 2. BDP_1d_price ----------
    print('\n  BDP_1d_price')
    Z1D = os.path.join(BASE, r'A股分钟数据\1d_price.zip')
    rows = []
    with zipfile.ZipFile(Z1D) as z:
        names = {os.path.basename(n)[:8]: n for n in z.namelist()
                 if n.endswith('.parquet')}
        for d8 in [d.replace('-', '') for d in W1]:
            if d8 not in names:
                continue
            df = pd.read_parquet(io.BytesIO(z.read(names[d8])))
            sub = df[df['code'].astype(str).str[:6].isin(STOCKS)]
            for _, r in sub.iterrows():
                rows.append(dict(
                    trade_date='%s-%s-%s' % (d8[:4], d8[4:6], d8[6:]),
                    code=str(r['code']), name=None,
                    open=float(r['open']), high=float(r['high']),
                    low=float(r['low']), close=float(r['close']),
                    pre_close=float(r['pre_close'])
                    if pd.notna(r['pre_close']) else None,
                    volume=float(r['vol']), amount=float(r['amount']),
                    adj_factor=float(r['adj_factor'])
                    if pd.notna(r['adj_factor']) else None,
                    adjustment_type='none',
                    source_id='BDP_1d_price', source_file=names[d8],
                    data_status='normal',
                    quality_flags='prices_unadjusted;adj_factor_separate'))
    out = pd.DataFrame(rows)
    p = os.path.join(STAGE, 'daily_bdp1d.parquet')
    if len(out):
        out.to_parquet(p, index=False)
    manifest['datasets']['BDP_1d_price'] = dict(
        rows=len(out), path=p, adjustment='none', file_exists=os.path.exists(p))
    print('  BDP_1d_price     %3d 行 -> %s' % (len(out), p))

    # ---------- 3. BDP_Daily_All（早期历史窗口 W2）----------
    print('\n  BDP_Daily_All（1995 窗口）')
    Z_ALL = os.path.join(BASE, r'股票日线\股票全量数据.zip')
    rows = []
    for code in STOCKS:
        for mem in [n for n in zipfile.ZipFile(Z_ALL).namelist()
                    if code in n and n.endswith('.csv')]:
            df = read_zip_csv(Z_ALL, mem)
            df['dt'] = pd.to_datetime(df['交易日'].astype(str),
                                      format='%Y%m%d', errors='coerce')
            sub = df[df['dt'].dt.strftime('%Y-%m-%d').isin(W2)]
            for _, r in sub.iterrows():
                rows.append(dict(
                    trade_date=r['dt'].strftime('%Y-%m-%d'),
                    code=code + ('.SH' if code.startswith('6') else '.SZ'),
                    name=str(r['股票名称']),
                    open=float(r['开盘价']), high=float(r['最高价']),
                    low=float(r['最低价']), close=float(r['收盘价']),
                    pre_close=float(r['前收盘价'])
                    if pd.notna(r['前收盘价']) else None,
                    volume=float(r['成交量（手）']) * 100,   # 手->股
                    amount=float(r['成交额（千元）']) * 1000,  # 千元->元
                    adj_factor=None, adjustment_type='unknown',
                    source_id='BDP_Daily_All', source_file=mem,
                    data_status='normal',
                    quality_flags='vol_from_lot_x100;amt_from_kilo_yuan_x1000'))
            break
    out = pd.DataFrame(rows)
    p = os.path.join(STAGE, 'daily_bdpall_1995.parquet')
    if len(out):
        out.to_parquet(p, index=False)
    manifest['datasets']['BDP_Daily_All_1995'] = dict(
        rows=len(out), path=p, adjustment='unknown',
        file_exists=os.path.exists(p))
    print('  BDP_Daily_All    %3d 行 -> %s' % (len(out), p))

    # ---------- 4. 校验 ----------
    print('\n' + '=' * 80)
    print('staging 校验')
    print('=' * 80)
    allrows = []
    for f in sorted(os.listdir(STAGE)):
        if not f.endswith('.parquet'):
            continue
        p = os.path.join(STAGE, f)
        d = pd.read_parquet(p)
        allrows.append(d)
        dup = d.duplicated(subset=['code', 'trade_date']).sum()
        print('  %-28s %3d 行  adj=%s  重复%d  空close%d'
              % (f, len(d),
                 ','.join(sorted(d['adjustment_type'].unique())),
                 dup, int(d['close'].isna().sum())))
    cat = pd.concat(allrows, ignore_index=True)
    cat.to_csv(os.path.join(AUD, 'c3_batch1_staging_check.csv'),
               index=False, encoding='utf-8-sig')

    mp = os.path.join(STAGE, 'manifest.json')
    with open(mp, 'w', encoding='utf-8') as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1)
    print('\n  manifest: %s' % mp)
    print('  总计 %d 行' % len(cat))


if __name__ == '__main__':
    main()
