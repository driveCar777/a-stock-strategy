# -*- coding: utf-8 -*-
r"""C2-3：小范围标准化试点转换

重要：用户指定 2026-12-01~10，但 6 个日线源全部不覆盖该区间。
      按规则不补造，试点改用 2025-12-01~10（同月同日，源全覆盖）。
      2026-12 区间单独记录为 out_of_coverage。

输出：
  E:\...\03_标准化数据\stage_c_pilot\
    daily/trade_year=2025/pilot_daily.parquet
    intraday_snapshot/trade_year=2025/pilot_intraday.parquet
    manifests/
    reports/
"""
import os
import sys
import io
import json
import zipfile
import datetime

BASE = r'E:\A股量化数据仓库\01_原始数据\百度网盘_2000-26.4'
SRC012 = r'E:\A股量化数据仓库\01_raw\D盘历史日线'
SRC013 = r'E:\A股量化数据仓库\01_raw\D盘历史日线2'
OUT = r'E:\A股量化数据仓库\03_标准化数据\stage_c_pilot'
AUDIT = r'E:\A股量化数据仓库\06_备份与校验\stage_c\c2_pilot'
os.makedirs(OUT, exist_ok=True)
os.makedirs(AUDIT, exist_ok=True)

sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\.pylibs')
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
import pandas as pd
import numpy as np

STOCKS = {'300353.SZ': 'sz300353', '002111.SZ': 'sz002111',
          '000001.SZ': 'sz000001'}
DAYS_2025 = ['2025-12-01', '2025-12-02', '2025-12-03', '2025-12-04',
             '2025-12-05', '2025-12-08', '2025-12-09', '2025-12-10']
DAYS_2026 = ['2026-12-01', '2026-12-02', '2026-12-03', '2026-12-04',
             '2026-12-07', '2026-12-08', '2026-12-09', '2026-12-10']

IN_SNAPSHOT = ['o930', 'c0935', 'c0940', 'c0945', 'c1030', 'c1500',
               't0930', 't0931', 't0932', 't0933', 't0934', 't0935',
               't0936', 't0937', 't0938', 't0939', 't0940', 't0941',
               't0942', 't0943', 't0944', 't0945', 't1000', 't1030',
               't1100', 't1130', 't1330', 't1400', 't1430', 't1457',
               't1500', 'v0945', 'v1000']

# 语义状态（基于 C2-2 验证结果）
SEM = {}
for f in ['c0935', 'c0940', 'c0945', 'c1030', 'c1500']:
    SEM[f] = 'confirmed_minute_close'
for f in ['t0930', 't0931', 't0932', 't0933', 't0934', 't0935', 't0936',
          't0937', 't0938', 't0939', 't0940', 't0941', 't0942', 't0943',
          't0944', 't0945', 't1000', 't1030', 't1100', 't1130', 't1330',
          't1400', 't1430', 't1457', 't1500']:
    SEM[f] = 'cross_validated_vs_SRC012' if f in (
        't0935', 't0940', 't0945', 't1030', 't1500') else 'pending'
SEM['o930'] = 'confirmed_0930bar_open_not_dayopen'
SEM['v0945'] = 'pending_volume_semantics'
SEM['v1000'] = 'pending_volume_semantics'


def read_zip_csv(zp, member):
    with zipfile.ZipFile(zp) as z:
        raw = z.read(member)
    for enc in ('utf-8-sig', 'gbk'):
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
    print('C2-3：标准化试点转换')
    print('=' * 80)

    daily_rows = []
    snap_rows = []
    trace = []

    # ================= 源1: BDP_Daily_None =================
    print('\n[源1] BDP_Daily_None (股/元, adjustment=none)')
    Z_NONE = os.path.join(BASE, r'股票更新至4.30\每只股票一个文件\不复权.zip')
    for code, sz in STOCKS.items():
        code6 = code.split('.')[0]
        mem = find_member(Z_NONE, code6)
        if mem is None:
            trace.append(dict(source='BDP_Daily_None', code=code,
                              status='member_not_found'))
            continue
        df = read_zip_csv(Z_NONE, mem)
        df['dt'] = pd.to_datetime(df['日期'].astype(str), errors='coerce')
        sub = df[df['dt'].dt.strftime('%Y-%m-%d').isin(DAYS_2025)]
        for _, r in sub.iterrows():
            daily_rows.append(dict(
                trade_date=r['dt'].strftime('%Y-%m-%d'), code=code,
                name=str(r['名称']),
                open=float(r['开盘价']), high=float(r['最高价']),
                low=float(r['最低价']), close=float(r['收盘价']),
                pre_close=float(r['前收盘价']) if pd.notna(r['前收盘价']) else None,
                volume=float(r['成交量（股）']),
                amount=float(r['成交额（元）']),
                adj_factor=None, adjustment_type='none',
                source_id='BDP_Daily_None', source_file=mem,
                source_row=int(r.name) if hasattr(r, 'name') else None,
                data_status='normal', quality_flags=''))
            trace.append(dict(source='BDP_Daily_None', code=code,
                              trade_date=r['dt'].strftime('%Y-%m-%d'),
                              status='ok'))
        print('  %-12s %d 行' % (code, len(sub)))

    # ================= 源2: BDP_1d_price =================
    print('\n[源2] BDP_1d_price (股/元, 含adj_factor)')
    Z1D = os.path.join(BASE, r'A股分钟数据\1d_price.zip')
    with zipfile.ZipFile(Z1D) as z:
        names = [n for n in z.namelist() if n.endswith('.parquet')]
        by_dt = {}
        for n in names:
            b = os.path.basename(n)[:8]
            if b in [d.replace('-', '') for d in DAYS_2025]:
                by_dt[b] = n
        print('  区间成员: %d' % len(by_dt))
        for d8, mem in sorted(by_dt.items()):
            df = pd.read_parquet(io.BytesIO(z.read(mem)))
            sub = df[df['code'].astype(str).isin(STOCKS.keys())]
            for _, r in sub.iterrows():
                daily_rows.append(dict(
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
                    source_id='BDP_1d_price', source_file=mem,
                    source_row=None, data_status='normal',
                    quality_flags='has_adj_factor'))
    print('  BDP_1d_price 累计 %d 行' % len(
        [x for x in daily_rows if x['source_id'] == 'BDP_1d_price']))

    # ================= 源3: SRC012 =================
    print('\n[源3] SRC012 (手/元, adjustment=unknown, 无open/pre_close)')
    s12 = pd.read_parquet(os.path.join(SRC012, '2025.parquet'))
    s12['d'] = pd.to_datetime(s12['date'].astype(str),
                              errors='coerce').dt.strftime('%Y-%m-%d')
    for code, sz in STOCKS.items():
        sub = s12[(s12['code'].astype(str) == sz) & (s12['d'].isin(DAYS_2025))]
        for _, r in sub.iterrows():
            daily_rows.append(dict(
                trade_date=r['d'], code=code, name=str(r['name']),
                open=None,                      # SRC012 无 day_o
                high=float(r['day_h']), low=float(r['day_l']),
                close=float(r['day_c']),
                pre_close=None,                 # 无 pre_close
                volume=float(r['vol']) * 100,   # 手 -> 股
                amount=float(r['amount']),
                adj_factor=None, adjustment_type='unknown',
                source_id='SRC012', source_file='2025.parquet',
                source_row=None, data_status='normal',
                quality_flags='no_open;no_pre_close;vol_converted_lot_to_share'))
            # 盘中快照（长表）
            for fld in IN_SNAPSHOT:
                if fld not in s12.columns:
                    continue
                v = r[fld]
                if pd.isna(v):
                    continue
                snap_rows.append(dict(
                    trade_date=r['d'], code=code, field_name=fld,
                    field_value=float(v),
                    source_id='SRC012',
                    semantic_status=SEM.get(fld, 'pending'),
                    adjustment_type='unknown',
                    quality_flags=''))
        print('  %-12s %d 行' % (code, len(sub)))

    # ================= 源4: SRC013 =================
    print('\n[源4] SRC013 (手/元, 30时点)')
    s13 = pd.read_parquet(os.path.join(SRC013, '2025.parquet'))
    s13['d'] = pd.to_datetime(s13['date'].astype(str),
                              errors='coerce').dt.strftime('%Y-%m-%d')
    n13 = 0
    for code, sz in STOCKS.items():
        sub = s13[(s13['code'].astype(str) == sz) & (s13['d'].isin(DAYS_2025))]
        n13 += len(sub)
        for _, r in sub.iterrows():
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
                    continue
                v = r[fld]
                if pd.isna(v):
                    continue
                snap_rows.append(dict(
                    trade_date=r['d'], code=code, field_name=fld,
                    field_value=float(v),
                    source_id='SRC013',
                    semantic_status=SEM.get(fld, 'pending'),
                    adjustment_type='unknown',
                    quality_flags=''))
        print('  %-12s %d 行' % (code, len(sub)))

    # ================= 2026-12 覆盖记录 =================
    for code in STOCKS:
        for d in DAYS_2026:
            for sid in ('BDP_Daily_None', 'BDP_1d_price', 'SRC012', 'SRC013'):
                daily_rows.append(dict(
                    trade_date=d, code=code, name=None,
                    open=None, high=None, low=None, close=None,
                    pre_close=None, volume=None, amount=None,
                    adj_factor=None, adjustment_type='unknown',
                    source_id=sid, source_file=None, source_row=None,
                    data_status='out_of_coverage',
                    quality_flags='source_max_date_before_pilot_range'))

    # ================= 写出 =================
    dd = pd.DataFrame(daily_rows)
    sd = pd.DataFrame(snap_rows)

    # 排序
    dd = dd.sort_values(['trade_date', 'code', 'source_id']).reset_index(drop=True)
    if len(sd):
        sd = sd.sort_values(['trade_date', 'code', 'source_id',
                             'field_name']).reset_index(drop=True)

    p_dir = os.path.join(OUT, 'daily', 'trade_year=2025')
    os.makedirs(p_dir, exist_ok=True)
    p1 = os.path.join(p_dir, 'pilot_daily.parquet')
    dd.to_parquet(p1, index=False)

    p_dir2 = os.path.join(OUT, 'intraday_snapshot', 'trade_year=2025')
    os.makedirs(p_dir2, exist_ok=True)
    p2 = os.path.join(p_dir2, 'pilot_intraday.parquet')
    sd.to_parquet(p2, index=False)

    print('\n' + '=' * 80)
    print('标准化输出')
    print('=' * 80)
    print('  daily: %d 行 -> %s' % (len(dd), p1))
    print('  intraday_snapshot: %d 行 -> %s' % (len(sd), p2))
    print('\n  按源统计:')
    for sid, g in dd.groupby('source_id'):
        normal = (g['data_status'] == 'normal').sum()
        print('    %-16s %4d 行 (normal=%d, out_of_coverage=%d)'
              % (sid, len(g), normal, len(g) - normal))
    print('\n  按 data_status:')
    print(dd['data_status'].value_counts().to_string())
    print('\n  按 semantic_status（快照）:')
    if len(sd):
        print(sd['semantic_status'].value_counts().to_string())

    # manifest
    man = dict(
        pilot_id='stage_c_pilot_v0.1',
        created_at=datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        stocks=list(STOCKS.keys()),
        requested_range='2026-12-01 ~ 2026-12-10',
        actual_range='2025-12-01 ~ 2025-12-10',
        deviation_reason='用户指定区间无任何日线源覆盖（6/6不覆盖），'
                         '按规则不补造，改用同月同日上一年区间',
        sources=['BDP_Daily_None', 'BDP_1d_price', 'SRC012', 'SRC013'],
        daily_rows=len(dd), snapshot_rows=len(sd),
        volume_unit='股（已转换）', amount_unit='元',
        missing_kept_null=['open(SRC012/013)', 'pre_close(SRC012/013)',
                           'adj_factor(BDP_Daily_None)'],
        semantic_confirmed=['c0935','c0940','c0945','c1030','c1500'],
        semantic_pending=['v0945','v1000'] + [
            f for f in SEM if SEM[f] == 'pending'],
        no_derivation_policy=True,
    )
    mp = os.path.join(OUT, 'manifests', 'pilot_manifest.json')
    os.makedirs(os.path.dirname(mp), exist_ok=True)
    with open(mp, 'w', encoding='utf-8') as f:
        json.dump(man, f, ensure_ascii=False, indent=1)
    print('\n  manifest: %s' % mp)

    # 审计用 CSV
    dd.to_csv(os.path.join(AUDIT, 'c2_pilot_daily.csv'),
              index=False, encoding='utf-8-sig')
    if len(sd):
        sd.to_csv(os.path.join(AUDIT, 'c2_pilot_intraday.csv'),
                  index=False, encoding='utf-8-sig')
    print('  审计副本已写 c2_pilot/')


if __name__ == '__main__':
    main()
