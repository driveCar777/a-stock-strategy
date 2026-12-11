# -*- coding: utf-8 -*-
r"""C3-3：2026-12 竞价数据 staging（3股，12-01~08）

三源分别存表，不混合：
  auction_detail  覆盖至 12-08
  auction_open    覆盖至 12-04
  auction_oc      覆盖至 12-04
"""
import os
import sys
import json
import datetime

EDATA = r'E:\A股数据'
STAGE = r'E:\A股量化数据仓库\03_标准化数据\staging\c3_batch3_auction'
AUD = r'E:\A股量化数据仓库\06_备份与校验\stage_c\c3_batch3'
os.makedirs(STAGE, exist_ok=True)
os.makedirs(AUD, exist_ok=True)

sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\.pylibs')
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
import pandas as pd

STOCKS = ['000001.SZ', '002111.SZ', '300353.SZ']
DAYS = ['20261201', '20261202', '20261203', '20261204',
        '20261207', '20261208']   # 12-05 为周末非交易日


def norm_date(x):
    s = str(x).replace('-', '')[:8]
    return '%s-%s-%s' % (s[:4], s[4:6], s[6:8])


def main():
    print('=' * 80)
    print('C3-3：2026-12 竞价数据 staging')
    print('=' * 80)

    manifest = dict(
        batch='c3_batch3_auction',
        created_at=datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        stocks=STOCKS, target_days=DAYS,
        sources={}, rules=dict(
            separate_tables=True,
            no_cross_fill=True,
            no_derivation_to_daily_or_minute=True,
            missing_kept_null=True),
    )
    cov_rows = []

    # ---------- 源1: auction_detail ----------
    print('\n[源1] auction_detail')
    p = os.path.join(EDATA, 'auction_detail', '2026.parquet')
    df = pd.read_parquet(p)
    src_cols = list(df.columns)
    df['d8'] = df['trade_date'].astype(str).str[:8]
    sub = df[df['ts_code'].astype(str).isin(STOCKS) & df['d8'].isin(DAYS)]
    rows = []
    for _, r in sub.iterrows():
        rows.append(dict(
            trade_date=norm_date(r['d8']), code=str(r['ts_code']),
            auction_volume=float(r['vol']) if pd.notna(r['vol']) else None,
            auction_price=float(r['price']) if pd.notna(r['price']) else None,
            auction_amount=float(r['amount']) if pd.notna(r['amount']) else None,
            pre_close=float(r['pre_close']) if pd.notna(r['pre_close']) else None,
            turnover_rate=float(r['turnover_rate'])
            if pd.notna(r['turnover_rate']) else None,
            volume_ratio=float(r['volume_ratio'])
            if pd.notna(r['volume_ratio']) else None,
            float_share=float(r['float_share'])
            if pd.notna(r['float_share']) else None,
            volume_unit='股',
            source_id='auction_detail',
            source_file='auction_detail/2026.parquet',
            data_status='normal', quality_flags=''))
    d1 = pd.DataFrame(rows)
    p1 = os.path.join(STAGE, 'auction_detail.parquet')
    if len(d1):
        d1 = d1.sort_values(['trade_date', 'code']).reset_index(drop=True)
        d1.to_parquet(p1, index=False)
    print('  %d 行, 覆盖: %s' % (len(d1),
                                 sorted(d1['trade_date'].unique()) if len(d1) else []))
    manifest['sources']['auction_detail'] = dict(
        rows=len(d1), path=p1, source_columns=src_cols,
        covered_days=sorted(d1['trade_date'].unique().tolist()) if len(d1) else [],
        missing_days=[norm_date(d) for d in DAYS
                      if len(d1) and norm_date(d) not in set(d1['trade_date'])])

    # ---------- 源2: auction_open ----------
    print('\n[源2] auction_open')
    p = os.path.join(EDATA, 'auction_open', '2026.parquet')
    df = pd.read_parquet(p)
    src2 = list(df.columns)
    df['d8'] = df['trade_date'].astype(str).str[:8]
    sub = df[df['ts_code'].astype(str).isin(STOCKS) & df['d8'].isin(DAYS)]
    rows = []
    for _, r in sub.iterrows():
        rows.append(dict(
            trade_date=norm_date(r['d8']), code=str(r['ts_code']),
            auction_open=float(r['open']) if pd.notna(r['open']) else None,
            auction_high=float(r['high']) if pd.notna(r['high']) else None,
            auction_low=float(r['low']) if pd.notna(r['low']) else None,
            auction_close=float(r['close']) if pd.notna(r['close']) else None,
            auction_volume=float(r['vol']) if pd.notna(r['vol']) else None,
            auction_amount=float(r['amount']) if pd.notna(r['amount']) else None,
            auction_vwap=float(r['vwap']) if pd.notna(r['vwap']) else None,
            volume_unit='股',
            source_id='auction_open',
            source_file='auction_open/2026.parquet',
            data_status='normal', quality_flags=''))
    d2 = pd.DataFrame(rows)
    p2 = os.path.join(STAGE, 'auction_open.parquet')
    if len(d2):
        d2 = d2.sort_values(['trade_date', 'code']).reset_index(drop=True)
        d2.to_parquet(p2, index=False)
    print('  %d 行, 覆盖: %s' % (len(d2),
                                 sorted(d2['trade_date'].unique()) if len(d2) else []))
    manifest['sources']['auction_open'] = dict(
        rows=len(d2), path=p2, source_columns=src2,
        covered_days=sorted(d2['trade_date'].unique().tolist()) if len(d2) else [],
        missing_days=[norm_date(d) for d in DAYS
                      if len(d2) and norm_date(d) not in set(d2['trade_date'])])

    # ---------- 源3: auction_oc ----------
    print('\n[源3] auction_oc')
    p = os.path.join(EDATA, 'auction_oc', '2026.parquet')
    df = pd.read_parquet(p)
    src3 = list(df.columns)
    df['d8'] = df['trade_date'].astype(str).str[:8]
    sub = df[df['ts_code'].astype(str).isin(STOCKS) & df['d8'].isin(DAYS)]
    rows = []
    for _, r in sub.iterrows():
        rows.append(dict(
            trade_date=norm_date(r['d8']), code=str(r['ts_code']),
            auction_open=float(r['open']) if pd.notna(r['open']) else None,
            auction_high=float(r['high']) if pd.notna(r['high']) else None,
            auction_low=float(r['low']) if pd.notna(r['low']) else None,
            auction_close=float(r['close']) if pd.notna(r['close']) else None,
            auction_volume=float(r['vol']) if pd.notna(r['vol']) else None,
            auction_amount=float(r['amount']) if pd.notna(r['amount']) else None,
            auction_vwap=float(r['vwap']) if pd.notna(r['vwap']) else None,
            src_tag=str(r['src']) if 'src' in df.columns and pd.notna(r['src']) else None,
            volume_unit='股',
            source_id='auction_oc',
            source_file='auction_oc/2026.parquet',
            data_status='normal', quality_flags=''))
    d3 = pd.DataFrame(rows)
    p3 = os.path.join(STAGE, 'auction_oc.parquet')
    if len(d3):
        d3 = d3.sort_values(['trade_date', 'code']).reset_index(drop=True)
        d3.to_parquet(p3, index=False)
    print('  %d 行, 覆盖: %s' % (len(d3),
                                 sorted(d3['trade_date'].unique()) if len(d3) else []))
    manifest['sources']['auction_oc'] = dict(
        rows=len(d3), path=p3, source_columns=src3,
        covered_days=sorted(d3['trade_date'].unique().tolist()) if len(d3) else [],
        missing_days=[norm_date(d) for d in DAYS
                      if len(d3) and norm_date(d) not in set(d3['trade_date'])])

    # ---------- 覆盖矩阵 ----------
    print('\n' + '=' * 80)
    print('覆盖矩阵（3股 × 6目标日 × 3源）')
    print('=' * 80)
    print('  %-14s %-12s %s' % ('source', 'code', 'covered_days'))
    for sid, d in [('auction_detail', d1), ('auction_open', d2),
                   ('auction_oc', d3)]:
        for s in STOCKS:
            g = d[d['code'] == s] if len(d) else pd.DataFrame()
            days = sorted(g['trade_date'].unique()) if len(g) else []
            cov_rows.append(dict(source=sid, code=s, rows=len(g),
                                 covered=','.join(days),
                                 n_days=len(days)))
            print('  %-14s %-12s %s' % (sid, s, ','.join(days) if days else '无'))
    pd.DataFrame(cov_rows).to_csv(
        os.path.join(AUD, 'c3_batch3_auction_coverage.csv'),
        index=False, encoding='utf-8-sig')

    # ---------- manifest ----------
    manifest['total_rows'] = len(d1) + len(d2) + len(d3)
    manifest['expected_rows'] = 3 * 6 * 3  # 54 上限
    mp = os.path.join(STAGE, 'manifest.json')
    with open(mp, 'w', encoding='utf-8') as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1)
    print('\n  总行数: %d (理论上限 3源×3股×6日=54)'
          % manifest['total_rows'])
    print('  manifest: %s' % mp)


if __name__ == '__main__':
    main()
