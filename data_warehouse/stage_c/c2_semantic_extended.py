# -*- coding: utf-8 -*-
r"""C2-2：扩展语义验证 + v0945/v1000 累计量验证

样本扩展：3只股票 × 2025全年所有交易日
"""
import os
import sys

SRC012 = r'E:\A股量化数据仓库\01_raw\D盘历史日线'
SRC013 = r'E:\A股量化数据仓库\01_raw\D盘历史日线2'
OUT = r'E:\A股量化数据仓库\06_备份与校验\stage_c\c2_pilot'
os.makedirs(OUT, exist_ok=True)
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\.pylibs')
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\research\phase2d')
import pandas as pd
import numpy as np
from phase2d_02_execution_delay import load_year_stock

STOCKS = [('300353', 'sz300353'), ('002111', 'sz002111'), ('000001', 'sz000001')]


def main():
    print('=' * 80)
    print('C2-2：扩展语义验证（2025 全年 3 股）')
    print('=' * 80)

    s12 = pd.read_parquet(os.path.join(SRC012, '2025.parquet'))
    s13 = pd.read_parquet(os.path.join(SRC013, '2025.parquet'))

    # ---- A. c* 字段 = 分钟收盘价？全量验证 ----
    print('\n[A] c* 字段 vs 分钟收盘价（全量）')
    recs = []
    for code, sz in STOCKS:
        yr = load_year_stock(code, 2025)
        if not yr:
            continue
        sub = s12[s12['code'].astype(str) == sz]
        for _, r in sub.iterrows():
            d8 = pd.to_datetime(str(r['date']), errors='coerce')
            if pd.isna(d8):
                continue
            d8s = d8.strftime('%Y%m%d')
            b = yr.get(d8s)
            if b is None or not len(b):
                continue
            b = b.copy()
            b['hm'] = b['hour_min'].astype(str)
            rec = dict(code=code, d8=d8s)
            for fld, hm in [('c0935', '09:35'), ('c0940', '09:40'),
                            ('c0945', '09:45'), ('c1030', '10:30'),
                            ('c1500', '15:00')]:
                m = b[b['hm'] == hm]
                if len(m):
                    rec[fld] = float(r[fld]) - float(m.iloc[0]['close'])
            recs.append(rec)
    df = pd.DataFrame(recs)
    print('  可用样本: %d 日' % len(df))
    S = []
    for fld in ['c0935', 'c0940', 'c0945', 'c1030', 'c1500']:
        if fld not in df.columns:
            continue
        v = df[fld].dropna()
        rate = float((v.abs() < 1e-6).mean())
        mx = float(v.abs().max())
        S.append(dict(field=fld, samples=len(v), match_rate=round(rate, 5),
                      max_abs_diff=round(mx, 6),
                      conclusion=('confirmed=分钟收盘价' if rate > 0.999
                                  else 'pending')))
        print('  %-6s 样本%-5d 一致率%.2f%% 最大误差%.6f -> %s'
              % (fld, len(v), 100 * rate, mx,
                 '确认' if rate > 0.999 else '待定'))

    # ---- B. o930 ----
    print('\n[B] o930 vs 09:30 bar open / 09:31 open')
    dif_o, dif_31 = [], []
    for code, sz in STOCKS:
        yr = load_year_stock(code, 2025)
        sub = s12[s12['code'].astype(str) == sz]
        for _, r in sub.iterrows():
            d8 = pd.to_datetime(str(r['date']), errors='coerce')
            if pd.isna(d8):
                continue
            b = yr.get(d8.strftime('%Y%m%d')) if yr else None
            if b is None or not len(b):
                continue
            b = b.copy()
            b['hm'] = b['hour_min'].astype(str)
            m30 = b[b['hm'] == '09:30']
            m31 = b[b['hm'] == '09:31']
            if len(m30):
                dif_o.append(float(r['o930']) - float(m30.iloc[0]['open']))
            if len(m31):
                dif_31.append(float(r['o930']) - float(m31.iloc[0]['open']))
    for lbl, arr in [('09:30 bar open', dif_o), ('09:31 bar open', dif_31)]:
        v = pd.Series(arr).abs()
        if len(v):
            print('  o930 vs %-14s 样本%-5d 一致率%.2f%% 最大误差%.6f'
                  % (lbl, len(v), 100 * float((v < 1e-6).mean()),
                     float(v.max())))
            S.append(dict(field='o930', samples=len(v),
                          match_rate=round(float((v < 1e-6).mean()), 5),
                          max_abs_diff=round(float(v.max()), 6),
                          conclusion='o930≈%s，保持price_0930不映射day_open'
                          % lbl))

    # ---- C. v0945 / v1000 累计量验证 ----
    print('\n[C] v0945 / v1000 语义验证（累计 vs 区间）')
    vr = []
    for code, sz in STOCKS:
        yr = load_year_stock(code, 2025)
        if not yr:
            continue
        sub = s13[s13['code'].astype(str) == sz]
        for _, r in sub.iterrows():
            d8 = pd.to_datetime(str(r['date']), errors='coerce')
            if pd.isna(d8):
                continue
            b = yr.get(d8.strftime('%Y%m%d'))
            if b is None or not len(b):
                continue
            b = b.copy()
            b['hm'] = b['hour_min'].astype(str)
            b['v'] = pd.to_numeric(b['vol'], errors='coerce').astype(float)
            # 累计到 09:45（含）与累计到 10:00
            c945 = float(b[b['hm'] <= '09:45']['v'].sum())
            c1000 = float(b[b['hm'] <= '10:00']['v'].sum())
            # 区间量 09:31..09:45 / 10:01..10:00? 用 09:46-10:00
            i945 = float(b[(b['hm'] >= '09:31') & (b['hm'] <= '09:45')]['v'].sum())
            i1000 = float(b[(b['hm'] >= '09:46') & (b['hm'] <= '10:00')]['v'].sum())
            vr.append(dict(code=code, d8=d8.strftime('%Y%m%d'),
                           v0945=float(r['v0945']), v1000=float(r['v1000']),
                           cum_945=c945, cum_1000=c1000,
                           int_945=i945, int_1000=i1000))
    vd = pd.DataFrame(vr)
    if len(vd):
        # 分钟量 2025 = 手，SRC 的 v 单位？对比比值
        for fld, cum, intv in [('v0945', 'cum_945', 'int_945'),
                               ('v1000', 'cum_1000', 'int_1000')]:
            a = vd[fld].astype(float)
            c = vd[cum].astype(float) * 100      # 手->股
            i = vd[intv].astype(float) * 100
            rc = (a / c.replace(0, np.nan)).dropna()
            ri = (a / i.replace(0, np.nan)).dropna()
            print('  %-6s vs 累计量: 中位比值 %.4f (n=%d)'
                  % (fld, rc.median(), len(rc)))
            print('  %-6s vs 区间量: 中位比值 %.4f (n=%d)'
                  % (fld, ri.median(), len(ri)))
            if abs(rc.median() - 1) < 0.02:
                concl = 'confirmed=累计成交量'
            elif abs(ri.median() - 1) < 0.02:
                concl = 'confirmed=区间成交量'
            else:
                concl = 'pending-无法判定'
            print('    -> %s' % concl)
            S.append(dict(field=fld, samples=len(rc),
                          match_rate=round(float(rc.median()), 4),
                          max_abs_diff=None, conclusion=concl))
    pd.DataFrame(S).to_csv(
        os.path.join(OUT, 'c2_semantic_verify_extended.csv'),
        index=False, encoding='utf-8-sig')
    print('\n已写 c2_semantic_verify_extended.csv')


if __name__ == '__main__':
    main()
