# -*- coding: utf-8 -*-
r"""C3-2：2026-12 分钟数据 staging（3股，12-01~04）

严格：只读指定股票文件，不全量扫描，不解压ZIP
"""
import os
import sys
import json
import datetime

EDATA = r'E:\A股数据'
STAGE = r'E:\A股量化数据仓库\03_标准化数据\staging\c3_batch2_minute'
AUD = r'E:\A股量化数据仓库\06_备份与校验\stage_c\c3_batch2'
os.makedirs(STAGE, exist_ok=True)
os.makedirs(AUD, exist_ok=True)

sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\.pylibs')
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
import pandas as pd

STOCKS = ['000001.SZ', '002111.SZ', '300353.SZ']
DAYS = ['20261201', '20261202', '20261203', '20261204']
SRC_DIR = os.path.join(EDATA, '1min_全市场')


def main():
    print('=' * 80)
    print('C3-2：2026-12 分钟数据 staging')
    print('=' * 80)

    # ---------- 1. 覆盖检查 ----------
    print('\n[1] 源覆盖检查（只查 3 个文件）')
    files = {f.replace('.parquet', ''): f for f in os.listdir(SRC_DIR)
             if f.endswith('.parquet')}
    exists = {}
    for s in STOCKS:
        exists[s] = s in files
        print('  %-12s %s' % (s, '✅' if exists[s] else '❌ 文件不存在'))
    if not all(exists.values()):
        print('  ⚠️ 有股票缺文件，将记录缺失')

    # ---------- 2. 转换 ----------
    print('\n[2] 转换（3股 × 4日）')
    rows = []
    src_info = {}
    for s in STOCKS:
        if not exists[s]:
            continue
        p = os.path.join(SRC_DIR, files[s])
        df = pd.read_parquet(p)
        src_info[s] = dict(file=files[s], src_rows=len(df),
                           src_columns=list(df.columns))
        df['trade_time'] = pd.to_datetime(df['trade_time'])
        df['d8'] = df['trade_time'].dt.strftime('%Y%m%d')
        sub = df[df['d8'].isin(DAYS)]
        print('  %-12s 源%d行, 命中%d行' % (s, len(df), len(sub)))
        for _, r in sub.iterrows():
            tt = r['trade_time']
            rows.append(dict(
                trade_date=tt.strftime('%Y-%m-%d'),
                bar_time=tt.strftime('%H:%M'),
                code=s,
                open=float(r['open']), high=float(r['high']),
                low=float(r['low']), close=float(r['close']),
                volume=float(r['vol']),        # 2026 生产源=股
                amount=float(r['amount']),
                volume_unit='股',
                volume_conversion='none',
                adjustment_type='none',         # 生产分钟为不复权
                source_id='SRC002_1min_全市场',
                source_file=files[s],
                data_status='normal',
                quality_flags=''))

    out = pd.DataFrame(rows)
    if len(out):
        out = out.sort_values(['trade_date', 'code', 'bar_time']).reset_index(drop=True)
    p = os.path.join(STAGE, 'minute_202612.parquet')
    if len(out):
        out.to_parquet(p, index=False)

    # ---------- 3. 统计 ----------
    print('\n[3] 输出统计')
    print('  总行数: %d' % len(out))
    print('  理论值: 3股 × 4日 × 241根 = 2,892')
    if len(out):
        print('  唯一 trade_date: %d' % out['trade_date'].nunique())
        print('  唯一 code: %d' % out['code'].nunique())
        print('  唯一 (date, code): %d' % out[['trade_date', 'code']]
              .drop_duplicates().shape[0])
        print('  唯一 (date, code, bar_time): %d'
              % out[['trade_date', 'code', 'bar_time']]
              .drop_duplicates().shape[0])
        print('  重复主键: %d'
              % int(out.duplicated(['code', 'trade_date', 'bar_time']).sum()))
        print('  每 (date,code) 的根数:')
        for (d, c), g in out.groupby(['trade_date', 'code']):
            print('    %s %-12s %3d 根  %s~%s'
                  % (d, c, len(g), g['bar_time'].min(), g['bar_time'].max()))

    # ---------- 4. manifest ----------
    man = dict(
        batch='c3_batch2_minute',
        created_at=datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        stocks=STOCKS, days=DAYS,
        source='E:/A股数据/1min_全市场',
        source_files=src_info,
        rows=len(out),
        expected_rows=2892,
        partition='single_file_202612',
        volume_unit='股（源即股，未转换）',
        amount_unit='元',
        adjustment_type='none',
        timestamp_semantics='trade_time 为分钟K线结束时刻（HH:MM）',
        missing_policy='缺失保持NULL，不补造',
        coverage_note='1min_全市场 覆盖至 2026-12-04，12-07 之后无数据',
    )
    mp = os.path.join(STAGE, 'manifest.json')
    with open(mp, 'w', encoding='utf-8') as f:
        json.dump(man, f, ensure_ascii=False, indent=1)
    print('\n  manifest: %s' % mp)

    if len(out):
        out.to_csv(os.path.join(AUD, 'c3_batch2_minute_check.csv'),
                   index=False, encoding='utf-8-sig')
    print('  审计副本: c3_batch2/c3_batch2_minute_check.csv')


if __name__ == '__main__':
    main()
