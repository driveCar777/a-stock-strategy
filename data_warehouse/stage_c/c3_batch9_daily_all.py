# -*- coding: utf-8 -*-
r"""C3-4 batch9: BDP_Daily_All staging（2025 全年 + 1995/2005 早期抽样）+ 审计"""
import os
import sys
import io
import json
import time
import zipfile
import datetime

BASE = r'E:\A股量化数据仓库\01_原始数据\百度网盘_2000-26.4'
Z_ALL = os.path.join(BASE, r'股票日线\股票全量数据.zip')
STAGE = r'E:\A股量化数据仓库\03_标准化数据\staging\c3_batch9_daily_all'
AUD = r'E:\A股量化数据仓库\06_备份与校验\stage_c\c3_batch9'
for p in (STAGE, AUD):
    os.makedirs(p, exist_ok=True)
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\.pylibs')
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
import pandas as pd

STOCKS = ['000001', '000002', '000063', '000333', '000651',
          '002111', '002415', '002594', '002860', '002916',
          '300353', '300750', '300059', '300124', '300274',
          '600000', '600036', '600519', '600276', '601318']
EARLY_YEARS = [1995, 2005]


def rd(zp, member):
    with zipfile.ZipFile(zp) as z:
        raw = z.read(member)
    for enc in ('utf-8-sig', 'gbk', 'gb18030'):
        try:
            return pd.read_csv(io.BytesIO(raw), encoding=enc)
        except Exception:
            continue
    raise RuntimeError('decode')


def main():
    t0 = time.time()
    print('=' * 78)
    print('C3-4 batch9: BDP_Daily_All')
    print('=' * 78)
    with zipfile.ZipFile(Z_ALL) as z:
        idx = {}
        for n in z.namelist():
            if n.endswith('/') or not n.endswith('.csv'):
                continue
            c6 = os.path.basename(n).split('.')[0]
            if c6.isdigit() and len(c6) == 6:
                idx[c6] = n
    print('  ZIP索引: %d' % len(idx))

    rows = []
    stats = []
    for c6 in STOCKS:
        # 股票全量数据.zip 成员名是 GBK mojibake，用 code 子串匹配
        cand = [n for n in idx.values() if c6 in n]
        if not cand:
            print('  ⚠️ %s 未找到' % c6)
            continue
        mem = cand[0]
        df = rd(Z_ALL, mem)
        df['dt'] = pd.to_datetime(df['交易日'].astype(str),
                                  format='%Y%m%d', errors='coerce')
        df = df.dropna(subset=['dt'])
        full = df  # 全部历史用于早期抽样
        y = df[df['dt'].dt.year == 2025]
        n_out = 0
        for _, r in y.iterrows():
            rows.append(dict(
                trade_date=r['dt'].strftime('%Y-%m-%d'),
                code=c6 + ('.SH' if c6.startswith('6') else '.SZ'),
                name=str(r['股票名称']),
                open=float(r['开盘价']), high=float(r['最高价']),
                low=float(r['最低价']), close=float(r['收盘价']),
                pre_close=float(r['前收盘价'])
                if pd.notna(r['前收盘价']) else None,
                volume=float(r['成交量（手）']) * 100,      # 手 -> 股
                amount=float(r['成交额（千元）']) * 1000,   # 千元 -> 元
                adj_factor=None, adjustment_type='none',
                source_id='BDP_Daily_All', source_file=mem,
                data_status='normal',
                quality_flags='vol_from_lot_x100;amt_from_kilo_yuan_x1000',
                data_window='2025'))
            n_out += 1
        # 早期抽样
        for yr in EARLY_YEARS:
            ey = full[full['dt'].dt.year == yr]
            for _, r in ey.iterrows():
                rows.append(dict(
                    trade_date=r['dt'].strftime('%Y-%m-%d'),
                    code=c6 + ('.SH' if c6.startswith('6') else '.SZ'),
                    name=str(r['股票名称']),
                    open=float(r['开盘价']), high=float(r['最高价']),
                    low=float(r['最低价']), close=float(r['收盘价']),
                    pre_close=float(r['前收盘价'])
                    if pd.notna(r['前收盘价']) else None,
                    volume=float(r['成交量（手）']) * 100,
                    amount=float(r['成交额（千元）']) * 1000,
                    adj_factor=None, adjustment_type='none',
                    source_id='BDP_Daily_All', source_file=mem,
                    data_status='normal',
                    quality_flags='vol_from_lot_x100;amt_from_kilo_yuan_x1000',
                    data_window=str(yr)))
                n_out += 1
        stats.append(dict(code=c6, member=mem[:40], full_rows=len(full),
                          out_rows=n_out))
    out = pd.DataFrame(rows).sort_values(
        ['trade_date', 'code']).reset_index(drop=True)
    p = os.path.join(STAGE, 'daily_all_2025_early.parquet')
    out.to_parquet(p, index=False)
    print('  输出: %d 行 -> %s' % (len(out), p))

    print('\n[独立审计]')
    d = pd.read_parquet(p)
    chk = []
    def c(n, ok, det=''):
        chk.append(dict(check=n, result='PASS' if ok else 'FAIL', detail=det))
        print('  [%s] %-46s %s' % ('PASS' if ok else 'FAIL', n, det))
    d25 = d[d['data_window'] == '2025']
    c('20股全覆盖', d['code'].nunique() == 20, '%d' % d['code'].nunique())
    c('2025行数 = 源实际（4851）', len(d25) == 4851, '%d' % len(d25))
    c('0重复主键(窗口内)', d.duplicated(['code', 'trade_date']).sum() == 0,
      '%d' % int(d.duplicated(['code', 'trade_date']).sum()))
    c('adjustment全none（已批准ADJ-2026-12-11-001）',
      set(d['adjustment_type']) == {'none'}, str(set(d['adjustment_type'])))
    c('adj_factor=NULL（该源不提供）', d['adj_factor'].isna().all(), 'ok')
    # 单位：手+千元 -> 股+元
    r = d.dropna(subset=['volume', 'close', 'amount']).head(500)
    ratio = float(((r['amount'] / r['volume']) / r['close']).median())
    c('单位换算正确（手/千元->股/元, ratio≈1）', 0.95 < ratio < 1.05,
      'ratio=%.4f' % ratio)
    # 与 batch5 交叉核验
    d5 = pd.read_parquet(r'E:\A股量化数据仓库\03_标准化数据\staging\c3_batch5_daily_none\daily_none_2025.parquet')
    m = d5.merge(d25, on=['code', 'trade_date'], suffixes=('_5', '_a'))
    c('与batch5可对比行=4851', len(m) == 4851, '%d' % len(m))
    if len(m):
        rc = float((m['close_a'] / m['close_5'] - 1).abs().max())
        c('close 与batch5完全一致', rc < 1e-9, '最大相对差 %.2e' % rc)
        rv = float((((m['volume_a'] - m['volume_5']).abs()) /
                    m['volume_5']).max())
        c('volume 与batch5一致（<0.01%）', rv < 1e-4,
          '最大相对差 %.2e' % rv)
    # 早期窗口
    early = d[d['data_window'] != '2025']
    c('早期历史有数据（1995/2005）', len(early) > 0,
      '%d 行, 年份=%s' % (len(early),
                          sorted(early['data_window'].unique())))
    c('可追溯source_file', d['source_file'].notna().all(), 'ok')
    nf = sum(1 for x in chk if x['result'] == 'FAIL')
    print('\n  审计: PASS %d / FAIL %d' % (len(chk) - nf, nf))

    man = dict(batch='c3_batch9_daily_all',
               created_at=datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
               source='BDP_Daily_All（股票全量数据.zip）', source_zip=Z_ALL,
               stocks=STOCKS, windows=dict(main=2025, early=EARLY_YEARS),
               rows=len(out), rows_2025=len(d25), rows_early=len(early),
               adjustment_type='none',
               adjustment_change_id='ADJ-2026-12-11-001',
               volume_unit='股', amount_unit='元',
               volume_conversion='手×100', amount_conversion='千元×1000',
               primary_key=['code', 'trade_date'],
               status_scope='STATE: pilot_completed（20股试点，非全市场）',
               load_stats=dict(total_sec=round(time.time() - t0, 1),
                               concurrency=1, zip_fully_extracted=False),
               audit=chk)
    with open(os.path.join(STAGE, 'manifest.json'), 'w', encoding='utf-8') as f:
        json.dump(man, f, ensure_ascii=False, indent=1)
    pd.DataFrame(chk).to_csv(os.path.join(AUD, 'batch9_audit.csv'),
                             index=False, encoding='utf-8-sig')
    print('  manifest 已写')
    return 0 if nf == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
