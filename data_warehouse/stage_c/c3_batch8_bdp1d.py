# -*- coding: utf-8 -*-
r"""C3-4 batch8: BDP_1d_price 小批量 staging + 审计"""
import os
import sys
import io
import json
import time
import zipfile
import datetime

BASE = r'E:\A股量化数据仓库\01_原始数据\百度网盘_2000-26.4'
Z1D = os.path.join(BASE, r'A股分钟数据\1d_price.zip')
STAGE = r'E:\A股量化数据仓库\03_标准化数据\staging\c3_batch8_daily_bdp1d'
AUD = r'E:\A股量化数据仓库\06_备份与校验\stage_c\c3_batch8'
for p in (STAGE, AUD):
    os.makedirs(p, exist_ok=True)
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\.pylibs')
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
import pandas as pd

STOCKS = ['000001.SZ', '000002.SZ', '000063.SZ', '000333.SZ', '000651.SZ',
          '002111.SZ', '002415.SZ', '002594.SZ', '002860.SZ', '002916.SZ',
          '300353.SZ', '300750.SZ', '300059.SZ', '300124.SZ', '300274.SZ',
          '600000.SH', '600036.SH', '600519.SH', '600276.SH', '601318.SH']
YEAR = 2025


def main():
    t0 = time.time()
    print('=' * 78)
    print('C3-4 batch8: BDP_1d_price')
    print('=' * 78)
    rows = []
    days = []
    with zipfile.ZipFile(Z1D) as z:
        names = {os.path.basename(n)[:8]: n for n in z.namelist()
                 if n.endswith('.parquet') and os.path.basename(n)[:4] == str(YEAR)}
        print('  2025 成员: %d' % len(names))
        for d8 in sorted(names):
            df = pd.read_parquet(io.BytesIO(z.read(names[d8])))
            sub = df[df['code'].astype(str).isin(STOCKS)]
            if len(sub):
                days.append(d8)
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
    out = pd.DataFrame(rows).sort_values(
        ['trade_date', 'code']).reset_index(drop=True)
    p = os.path.join(STAGE, 'daily_bdp1d_2025.parquet')
    out.to_parquet(p, index=False)
    print('  输出: %d 行, %d 日 -> %s' % (len(out), len(days), p))

    print('\n[独立审计]')
    d = pd.read_parquet(p)
    chk = []
    def c(n, ok, det=''):
        chk.append(dict(check=n, result='PASS' if ok else 'FAIL', detail=det))
        print('  [%s] %-44s %s' % ('PASS' if ok else 'FAIL', n, det))
    c('行数=4860（20股×243日）', len(d) == 4860, '%d' % len(d))
    c('20股', d['code'].nunique() == 20, '%d' % d['code'].nunique())
    c('243日', d['trade_date'].nunique() == 243,
      '%d' % d['trade_date'].nunique())
    c('0重复主键', d.duplicated(['code', 'trade_date']).sum() == 0,
      '%d' % int(d.duplicated(['code', 'trade_date']).sum()))
    c('adjustment全none', set(d['adjustment_type']) == {'none'},
      str(set(d['adjustment_type'])))
    c('adj_factor非空', d['adj_factor'].notna().all(),
      '%d/%d' % (int(d['adj_factor'].notna().sum()), len(d)))
    # 与 batch5 none 交叉核验
    d5 = pd.read_parquet(r'E:\A股量化数据仓库\03_标准化数据\staging\c3_batch5_daily_none\daily_none_2025.parquet')
    m = d5.merge(d, on=['code', 'trade_date'], suffixes=('_5', '_d1'))
    c('与batch5可对比行', len(m) == 4851, '%d' % len(m))
    if len(m):
        rel = (m['close_d1'] / m['close_5'] - 1).abs().max()
        c('与batch5 close一致', float(rel) < 1e-9, '最大相对差 %.2e' % float(rel))
        vd = float((m['volume_d1'] - m['volume_5']).abs().max())
        c('与batch5 volume一致', vd == 0, '最大差 %.6f' % vd)
    c('可追溯source_file', d['source_file'].notna().all(), 'ok')
    nf = sum(1 for x in chk if x['result'] == 'FAIL')
    print('\n  审计: PASS %d / FAIL %d' % (len(chk) - nf, nf))

    man = dict(batch='c3_batch8_daily_bdp1d',
               created_at=datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
               source='BDP_1d_price（1d_price.zip）', source_zip=Z1D,
               stocks=STOCKS, year=YEAR, rows=len(out), n_day=len(days),
               adjustment_type='none',
               adj_factor='separate_column_base_100',
               volume_unit='股', amount_unit='元',
               primary_key=['code', 'trade_date'],
               traceability=['source_id', 'source_file', 'trade_date', 'code'],
               load_stats=dict(total_sec=round(time.time() - t0, 1),
                               concurrency=1, zip_fully_extracted=False),
               audit=chk)
    with open(os.path.join(STAGE, 'manifest.json'), 'w', encoding='utf-8') as f:
        json.dump(man, f, ensure_ascii=False, indent=1)
    pd.DataFrame(chk).to_csv(os.path.join(AUD, 'batch8_audit.csv'),
                             index=False, encoding='utf-8-sig')
    print('  manifest 已写')
    return 0 if nf == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
