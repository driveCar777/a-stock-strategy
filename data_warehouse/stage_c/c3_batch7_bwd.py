# -*- coding: utf-8 -*-
r"""C3-4 batch7: BDP_Daily_Bwd 小批量 staging + 独立审计"""
import os
import sys
import io
import json
import time
import zipfile
import datetime

BASE = r'E:\A股量化数据仓库\01_原始数据\百度网盘_2000-26.4'
Z_BWD = os.path.join(BASE, r'股票更新至4.30\每只股票一个文件\后复权.zip')
STAGE = r'E:\A股量化数据仓库\03_标准化数据\staging\c3_batch7_daily_bwd'
AUD = r'E:\A股量化数据仓库\06_备份与校验\stage_c\c3_batch7'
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
YEAR = 2025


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
    print('C3-4 batch7: BDP_Daily_Bwd')
    print('=' * 78)
    with zipfile.ZipFile(Z_BWD) as z:
        idx = {}
        for n in z.namelist():
            if n.endswith('/') or not n.endswith('.csv'):
                continue
            c6 = os.path.basename(n).split('_')[0]
            if c6.isdigit() and len(c6) == 6:
                idx[c6] = n
        print('  ZIP索引: %d 成员' % len(idx))
        rows = []
        stats = []
        for c6 in STOCKS:
            if c6 not in idx:
                print('  ⚠️ %s 源缺失' % c6)
                continue
            ts = time.time()
            df = rd(Z_BWD, idx[c6])
            df['dt'] = pd.to_datetime(df['日期'].astype(str), errors='coerce')
            sub = df[df['dt'].dt.year == YEAR]
            for _, r in sub.iterrows():
                rows.append(dict(
                    trade_date=r['dt'].strftime('%Y-%m-%d'),
                    code=c6 + ('.SH' if c6.startswith('6') else '.SZ'),
                    name=str(r['名称']),
                    open=float(r['开盘价']), high=float(r['最高价']),
                    low=float(r['最低价']), close=float(r['收盘价']),
                    pre_close=float(r['前收盘价'])
                    if pd.notna(r['前收盘价']) else None,
                    volume=float(r['成交量（股）']),
                    amount=float(r['成交额（元）']),
                    adj_factor=None,
                    adjustment_type='backward',
                    source_id='BDP_Daily_Bwd',
                    source_file=idx[c6],
                    data_status='normal',
                    quality_flags='price_backward_adjusted;'
                                  'volume_not_adjusted;amount_not_adjusted'))
            stats.append(dict(code=c6, src_rows=len(df), out_rows=len(sub),
                              sec=round(time.time() - ts, 3)))
    out = pd.DataFrame(rows).sort_values(
        ['trade_date', 'code']).reset_index(drop=True)
    p = os.path.join(STAGE, 'daily_backward_2025.parquet')
    out.to_parquet(p, index=False)
    print('  输出: %d 行 -> %s' % (len(out), p))

    # 独立审计
    print('\n[独立审计]')
    d = pd.read_parquet(p)
    chk = []
    def c(n, ok, det=''):
        chk.append(dict(check=n, result='PASS' if ok else 'FAIL', detail=det))
        print('  [%s] %-42s %s' % ('PASS' if ok else 'FAIL', n, det))
    c('行数=4851', len(d) == 4851, '%d' % len(d))
    c('20股', d['code'].nunique() == 20, '%d' % d['code'].nunique())
    c('243日', d['trade_date'].nunique() == 243, '%d' % d['trade_date'].nunique())
    c('0重复主键', d.duplicated(['code', 'trade_date']).sum() == 0,
      '%d' % int(d.duplicated(['code', 'trade_date']).sum()))
    c('adjustment全backward', set(d['adjustment_type']) == {'backward'},
      str(set(d['adjustment_type'])))
    # 后复权价应 >= 不复权价（基准=最早）
    d5 = pd.read_parquet(r'E:\A股量化数据仓库\03_标准化数据\staging\c3_batch5_daily_none\daily_none_2025.parquet')
    m = d5.merge(d, on=['code', 'trade_date'], suffixes=('_n', '_b'))
    ratio = m['close_b'] / m['close_n']
    c('bwd/none >= 1（后复权放大）', float(ratio.min()) >= 1.0 - 1e-9,
      '最小 %.6f' % float(ratio.min()))
    c('存在显著调整', float(ratio.max()) > 1.5,
      '最大 %.6f' % float(ratio.max()))
    c('成交量未复权(与none相同)',
      float((m['volume_b'] - m['volume_n']).abs().max()) == 0, 'ok')
    c('成交额未复权', float((m['amount_b'] - m['amount_n']).abs().max()) == 0, 'ok')
    c('adj_factor=NULL', d['adj_factor'].isna().all(), 'ok')
    c('可追溯source_file', d['source_file'].notna().all(), 'ok')
    nf = sum(1 for x in chk if x['result'] == 'FAIL')
    print('\n  审计: PASS %d / FAIL %d' % (len(chk) - nf, nf))

    man = dict(batch='c3_batch7_daily_bwd',
               created_at=datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
               source='BDP_Daily_Bwd（后复权.zip）', source_zip=Z_BWD,
               stocks=STOCKS, year=YEAR, rows=len(out),
               n_stock=int(d['code'].nunique()),
               n_day=int(d['trade_date'].nunique()),
               adjustment_type='backward', volume_unit='股', amount_unit='元',
               volume_adjusted=False, amount_adjusted=False,
               primary_key=['code', 'trade_date'],
               traceability=['source_id', 'source_file', 'trade_date', 'code'],
               load_stats=dict(total_sec=round(time.time() - t0, 1),
                               concurrency=1, zip_fully_extracted=False),
               per_file=stats, audit=chk)
    with open(os.path.join(STAGE, 'manifest.json'), 'w', encoding='utf-8') as f:
        json.dump(man, f, ensure_ascii=False, indent=1)
    pd.DataFrame(chk).to_csv(os.path.join(AUD, 'batch7_audit.csv'),
                             index=False, encoding='utf-8-sig')
    print('  manifest 已写')
    return 0 if nf == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
