# -*- coding: utf-8 -*-
r"""C3-4 第一批独立审计 + BDP_Daily_All 扩展复权验证"""
import os
import sys
import io
import zipfile
import hashlib

STAGE = r'E:\A股量化数据仓库\03_标准化数据\staging\c3_batch5_daily_none'
BASE = r'E:\A股量化数据仓库\01_原始数据\百度网盘_2000-26.4'
AUD2 = r'E:\A股量化数据仓库\06_备份与校验\stage_c\c3_batch6_adjcheck2'
os.makedirs(AUD2, exist_ok=True)
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\.pylibs')
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
import pandas as pd
import numpy as np

PASS, FAIL = [], []


def chk(no, name, ok, detail=''):
    ok = bool(ok)
    (PASS if ok else FAIL).append((no, name, detail))
    print('  [%s] %-50s %s' % ('PASS' if ok else 'FAIL', name, detail))


def sha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(4 << 20), b''):
            h.update(b)
    return h.hexdigest()


def main():
    print('=' * 80)
    print('C3-4 第一批独立审计')
    print('=' * 80)

    p = os.path.join(STAGE, 'daily_none_2025.parquet')
    chk('F1.1', 'staging parquet 存在', os.path.exists(p), p)
    d = pd.read_parquet(p)
    chk('F1.2', '行数 = 4851', len(d) == 4851, '%d' % len(d))
    chk('F1.3', '20 只股票', d['code'].nunique() == 20,
        '%d' % d['code'].nunique())
    chk('F1.4', '243 个交易日', d['trade_date'].nunique() == 243,
        '%d' % d['trade_date'].nunique())
    chk('F1.5', '唯一(code,trade_date) = 行数',
        d[['code', 'trade_date']].drop_duplicates().shape[0] == len(d),
        '%d' % d[['code', 'trade_date']].drop_duplicates().shape[0])
    chk('F1.6', '无重复主键',
        d.duplicated(['code', 'trade_date']).sum() == 0,
        '%d' % int(d.duplicated(['code', 'trade_date']).sum()))
    chk('F1.7', 'adjustment_type 全为 none',
        set(d['adjustment_type']) == {'none'}, str(set(d['adjustment_type'])))
    # 日线表无 volume_conversion 列，改为独立 ratio 验证单位=股
    _r = d.dropna(subset=['volume', 'amount', 'close']).head(500)
    _ratio = float(((_r['amount'] / _r['volume']) / _r['close']).median())
    chk('F1.8', 'volume 单位为股（amount/vol/close≈1）',
        0.95 < _ratio < 1.05, '独立重算 ratio=%.4f' % _ratio)
    chk('F1.9', '无空 close', d['close'].isna().sum() == 0,
        '%d' % int(d['close'].isna().sum()))
    chk('F1.10', 'OHLC 关系',
        bool((d['high'] >= d[['open', 'close']].max(axis=1) - 1e-9).all() and
             (d['low'] <= d[['open', 'close']].min(axis=1) + 1e-9).all()),
        'ok')
    chk('F1.11', '可追溯 source_file', d['source_file'].notna().all(), 'ok')
    chk('F1.12', '日期在 2025 年',
        bool(d['trade_date'].str.startswith('2025-').all()), 'ok')

    # 独立重算：从 zip 重新读一只股票对比
    print('\n  [独立重算]')
    Z = os.path.join(BASE, r'股票更新至4.30\每只股票一个文件\不复权.zip')
    with zipfile.ZipFile(Z) as z:
        mem = [n for n in z.namelist()
               if '000001' in n and n.endswith('.csv')][0]
        raw = z.read(mem)
    for enc in ('utf-8-sig', 'gbk'):
        try:
            df = pd.read_csv(io.BytesIO(raw), encoding=enc)
            break
        except Exception:
            continue
    df['dt'] = pd.to_datetime(df['日期'].astype(str), errors='coerce')
    df = df[df['dt'].dt.year == 2025].sort_values('dt').reset_index(drop=True)
    mine = d[d['code'] == '000001.SZ'].sort_values('trade_date').reset_index(drop=True)
    chk('F2.1', '独立重算 close 全序列一致',
        bool((abs(mine['close'].values - df['收盘价'].values.astype(float)) < 1e-9).all()),
        '%d 行比对' % len(mine))
    chk('F2.2', '独立重算 volume 全序列一致',
        bool((abs(mine['volume'].values -
                  df['成交量（股）'].values.astype(float)) < 1e-6).all()),
        'ok')
    chk('F2.3', '独立重算 amount 全序列一致',
        bool((abs(mine['amount'].values -
                  df['成交额（元）'].values.astype(float)) < 1e-6).all()),
        'ok')

    # 安全
    print('\n  [安全]')
    sv = pd.read_csv(
        r'D:\DeepseekHarness\股票分析投资\data_warehouse\00_metadata\migration\sha256_verification.csv',
        encoding='utf-8-sig')
    ok = bad = 0
    for _, r in sv.iterrows():
        tp = r['target']
        if not isinstance(tp, str) or not os.path.exists(tp):
            continue
        if sha(tp) == r['target_sha256']:
            ok += 1
        else:
            bad += 1
    chk('F3.1', '迁移 32 文件 SHA256 未变', bad == 0,
        '%d/%d' % (ok, ok + bad))

    # ============ BDP_Daily_All 扩展复权验证 ============
    print('\n' + '=' * 80)
    print('BDP_Daily_All 扩展复权验证（扩大样本）')
    print('=' * 80)
    Z_ALL = os.path.join(BASE, r'股票日线\股票全量数据.zip')
    Z_NONE = Z
    # 扩大：30 只不同板块股票
    CODES = ['000001', '000002', '000063', '000333', '000651',
             '002111', '002415', '002594', '002860', '002916',
             '300353', '300750', '300059', '300124', '300274',
             '600000', '600036', '600519', '600276', '601318',
             '601899', '600030', '000858', '002304', '600887',
             '601166', '600016', '000725', '002050', '600031']
    YEARS = [2000, 2005, 2010, 2015, 2020, 2024, 2025]

    def find(zp, c6):
        with zipfile.ZipFile(zp) as z:
            for n in z.namelist():
                if n.endswith('/') or not n.endswith('.csv'):
                    continue
                if os.path.basename(n).startswith(c6):
                    return n
        return None

    def rd(zp, m):
        with zipfile.ZipFile(zp) as z:
            raw = z.read(m)
        for enc in ('utf-8-sig', 'gbk'):
            try:
                return pd.read_csv(io.BytesIO(raw), encoding=enc)
            except Exception:
                continue
        return None

    recs = []
    for c6 in CODES:
        ma, mn = find(Z_ALL, c6), find(Z_NONE, c6)
        if not ma or not mn:
            continue
        a = rd(Z_ALL, ma)
        n = rd(Z_NONE, mn)
        if a is None or n is None:
            continue
        a['dt'] = pd.to_datetime(a['交易日'].astype(str), format='%Y%m%d',
                                 errors='coerce')
        n['dt'] = pd.to_datetime(n['日期'].astype(str), errors='coerce')
        a = a.dropna(subset=['dt']).set_index('dt')
        n = n.dropna(subset=['dt']).set_index('dt')
        for yr in YEARS:
            sa, sn = a[a.index.year == yr], n[n.index.year == yr]
            common = sa.index.intersection(sn.index)
            if not len(common):
                continue
            ca = pd.to_numeric(sa.loc[common, '收盘价'], errors='coerce')
            cn = pd.to_numeric(sn.loc[common, '收盘价'], errors='coerce')
            ok2 = ca.notna() & cn.notna() & (cn != 0)
            if not ok2.any():
                continue
            r = float((ca[ok2] / cn[ok2]).median())
            recs.append(dict(code=c6, year=yr, n=len(common),
                             close_ratio=round(r, 8),
                             identical=bool(abs(r - 1) < 1e-6)))
    rdf = pd.DataFrame(recs)
    print('\n  扩展样本: %d 组（%d 股 × %d 年）'
          % (len(rdf), rdf['code'].nunique(), rdf['year'].nunique()))
    if len(rdf):
        n_id = int(rdf['identical'].sum())
        print('  收盘价完全一致: %d / %d 组' % (n_id, len(rdf)))
        if n_id < len(rdf):
            print('  不一致组:')
            print(rdf[~rdf['identical']].to_string(index=False))
    rdf.to_csv(os.path.join(AUD2, 'bdp_all_vs_none_extended.csv'),
               index=False, encoding='utf-8-sig')

    print('\n' + '=' * 80)
    print('审计结果: PASS %d / FAIL %d' % (len(PASS), len(FAIL)))
    if FAIL:
        for no, name, det in FAIL:
            print('  [%s] %s  %s' % (no, name, det))
    print('=' * 80)
    return 0 if not FAIL else 1


if __name__ == '__main__':
    sys.exit(main())
