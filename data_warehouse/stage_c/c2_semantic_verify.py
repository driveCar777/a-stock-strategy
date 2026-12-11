# -*- coding: utf-8 -*-
r"""C2-1：盘中时点语义验证（C2 重点）

用分钟数据核对 SRC012/SRC013 的盘中时点字段语义。
数据仅用 2025-12-01~10（日线源实际覆盖区间）。

严禁：为让Schema完整而强行确认语义
"""
import os
import sys

BASE = r'E:\A股量化数据仓库\01_原始数据\百度网盘_2000-26.4'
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
DAYS = ['20251201', '20251202', '20251203', '20251204',
        '20251205', '20251208', '20251209', '20251210']

FIELDS_012 = ['o930', 'c0935', 'c0940', 'c0945', 'c1030', 'c1500']
FIELDS_013 = ['t0930', 't0931', 't0932', 't0933', 't0934', 't0935',
              't0936', 't0937', 't0938', 't0939', 't0940', 't0941',
              't0942', 't0943', 't0944', 't0945', 't1000', 't1030',
              't1100', 't1130', 't1330', 't1400', 't1430', 't1457',
              't1500']


def main():
    print('=' * 80)
    print('C2-1：盘中时点语义验证')
    print('=' * 80)
    print('  验证区间: 2025-12-01 ~ 2025-12-10 (日线源覆盖区)')
    print('  股票: 300353 / 002111 / 000001')

    # 加载 SRC012 / SRC013
    s12 = pd.read_parquet(os.path.join(SRC012, '2025.parquet'))
    s13 = pd.read_parquet(os.path.join(SRC013, '2025.parquet'))
    s12['d8'] = pd.to_datetime(s12['date'].astype(str),
                               errors='coerce').dt.strftime('%Y%m%d')
    s13['d8'] = pd.to_datetime(s13['date'].astype(str),
                               errors='coerce').dt.strftime('%Y%m%d')

    # 加载分钟数据（2025 仓库分钟）
    minute = {}
    for code, sz in STOCKS:
        try:
            yr = load_year_stock(code, 2025)
            if yr:
                minute[code] = yr
                ds = sorted(yr.keys())
                print('  分钟 %s: %d 天, %s ~ %s'
                      % (code, len(ds), ds[0], ds[-1]))
            else:
                print('  分钟 %s: 无数据' % code)
        except Exception as e:
            print('  分钟 %s: 失败 %s' % (code, str(e)[:60]))

    def mbars(code, d8):
        yr = minute.get(code)
        if not yr:
            return None
        b = yr.get(d8)
        if b is None or not len(b):
            return None
        b = b.copy()
        b['hm'] = b['hour_min'].astype(str)
        return b.sort_values('hm').reset_index(drop=True)

    def px_at(b, hm):
        r = b[b['hm'] == hm]
        return float(r.iloc[0]['close']) if len(r) else None

    rows = []
    for code, szcode in STOCKS:
        for d8 in DAYS:
            b = mbars(code, d8)
            r12 = s12[(s12['code'].astype(str) == szcode) & (s12['d8'] == d8)]
            r13 = s13[(s13['code'].astype(str) == szcode) & (s13['d8'] == d8)]
            if not len(r12) or b is None:
                continue
            row12 = r12.iloc[0]
            row13 = r13.iloc[0] if len(r13) else None

            # 09:30 相关
            v_o930 = float(row12['o930'])
            # 分钟数据的 09:30 bar（竞价/首根）
            mb930 = b[b['hm'] == '09:30']
            p_0930bar = float(mb930.iloc[0]['open']) if len(mb930) else None
            p_0931close = px_at(b, '09:31')
            p_0931open = float(b[b['hm'] == '09:31'].iloc[0]['open']) \
                if len(b[b['hm'] == '09:31']) else None
            rows.append(dict(
                code=code, d8=d8,
                field='o930', src_value=v_o930,
                m_0930bar_open=p_0930bar,
                m_0931_open=p_0931open,
                m_0931_close=p_0931close,
                eq_0930bar=(abs(v_o930 - p_0930bar) < 1e-6
                            if p_0930bar else None),
                eq_0931open=(abs(v_o930 - p_0931open) < 1e-6
                             if p_0931open else None),
                eq_0931close=(abs(v_o930 - p_0931close) < 1e-6
                              if p_0931close else None),
            ))
            # 其他时点
            for fld, hm in [('c0935', '09:35'), ('c0940', '09:40'),
                            ('c0945', '09:45'), ('c1030', '10:30'),
                            ('c1500', '15:00')]:
                v = float(row12[fld])
                m_close = px_at(b, hm)
                m_open = float(b[b['hm'] == hm].iloc[0]['open']) \
                    if len(b[b['hm'] == hm]) else None
                rows.append(dict(
                    code=code, d8=d8, field=fld, src_value=v,
                    m_close=m_close, m_open=m_open,
                    eq_close=(abs(v - m_close) < 1e-6 if m_close else None),
                    eq_open=(abs(v - m_open) < 1e-6 if m_open else None),
                ))

    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(OUT, 'c2_semantic_verify_raw.csv'),
              index=False, encoding='utf-8-sig')

    # ---- 汇总 ----
    print('\n' + '=' * 80)
    print('语义验证汇总')
    print('=' * 80)

    summary = []
    # o930
    d9 = df[df['field'] == 'o930']
    for cand in ('eq_0930bar', 'eq_0931open', 'eq_0931close'):
        v = d9[cand].dropna()
        rate = float(v.mean()) if len(v) else 0
        summary.append(dict(field='o930', candidate=cand,
                            samples=len(v), match_rate=round(rate, 4)))
        print('  o930  == %-14s 样本%-3d 一致率 %.1f%%'
              % (cand, len(v), 100 * rate))
    # 其他字段
    for fld in ['c0935', 'c0940', 'c0945', 'c1030', 'c1500']:
        d = df[df['field'] == fld]
        vc = d['eq_close'].dropna()
        vo = d['eq_open'].dropna()
        rc = float(vc.mean()) if len(vc) else 0
        ro = float(vo.mean()) if len(vo) else 0
        summary.append(dict(field=fld, candidate='eq_close',
                            samples=len(vc), match_rate=round(rc, 4)))
        summary.append(dict(field=fld, candidate='eq_open',
                            samples=len(vo), match_rate=round(ro, 4)))
        print('  %-6s == 分钟收盘价 一致率 %.1f%%  == 分钟开盘价 一致率 %.1f%%'
              % (fld, 100 * rc, 100 * ro))

    # SRC012 vs SRC013 重叠字段一致性
    print('\n  SRC012 vs SRC013 重叠时点一致性:')
    for f012, f013 in [('c0935', 't0935'), ('c0940', 't0940'),
                       ('c0945', 't0945'), ('c1030', 't1030'),
                       ('c1500', 't1500')]:
        if f013 not in s13.columns:
            continue
        m12 = s12.set_index(['code', 'd8'])[f012]
        m13 = s13.set_index(['code', 'd8'])[f013]
        common = m12.index.intersection(m13.index)
        if not len(common):
            continue
        a = m12.loc[common]
        b_ = m13.loc[common]
        rate = float((np.abs(a.values - b_.values) < 1e-6).mean())
        summary.append(dict(field='%s_vs_%s' % (f012, f013),
                            candidate='cross_source',
                            samples=len(common),
                            match_rate=round(rate, 4)))
        print('    %s vs %s: %d 样本 一致率 %.1f%%'
              % (f012, f013, len(common), 100 * rate))

    pd.DataFrame(summary).to_csv(
        os.path.join(OUT, 'c2_semantic_verify_summary.csv'),
        index=False, encoding='utf-8-sig')

    # ---- 结论 ----
    print('\n' + '=' * 80)
    print('语义结论（仅在有充分证据时确认）')
    print('=' * 80)
    d9 = df[df['field'] == 'o930']
    r_930bar = float(d9['eq_0930bar'].dropna().mean()) if len(d9) else 0
    r_931open = float(d9['eq_0931open'].dropna().mean()) if len(d9) else 0
    print('  o930:')
    print('    与09:30分钟bar.open 一致率 %.1f%%' % (100 * r_930bar))
    print('    与09:31分钟bar.open 一致率 %.1f%%' % (100 * r_931open))
    if r_930bar > 0.95:
        print('    -> 结论: o930 ≈ 09:30分钟K线open（可能含竞价）')
        print('    -> 但仍不得等同于官方day_open，保持 price_0930')
    elif r_931open > 0.95:
        print('    -> 结论: o930 ≈ 09:31分钟bar.open（首笔连续竞价）')
        print('    -> 保持 price_0930，不映射为 day_open')
    else:
        print('    -> 结论: 无法确定，保持 pending')

    for fld in ['c0935', 'c0940', 'c0945', 'c1030', 'c1500']:
        d = df[df['field'] == fld]
        rc = float(d['eq_close'].dropna().mean()) if len(d) else 0
        print('  %-6s 与分钟收盘价一致率 %.1f%% -> %s'
              % (fld, 100 * rc,
                 '可确认=分钟收盘价' if rc > 0.95 else '保持 pending'))

    print('\n  ⚠️ v0945/v1000 需单独验证（累计 vs 区间），本次未确认')


if __name__ == '__main__':
    main()
