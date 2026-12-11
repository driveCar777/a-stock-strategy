# -*- coding: utf-8 -*-
r"""phase2e 阶段4 前置：VWAP 集合竞价专项审计

核心问题：M3 在 09:35 时点使用 5 根K线，其中 09:30 是集合竞价记录。
         该记录能否代表完整集合竞价？包含它是否会扭曲 VWAP？

核查：
  V1 09:30 分钟K线 与 auction_open 的成交量/成交额对应关系
  V2 两种 VWAP 口径（含/不含 09:30）的差异
  V3 对 dev_from_vwap、模型状态、买入区间的影响

重要：本审计只诊断，不修改阶段2模型代码。
"""
import os
import sys

WS = r'D:\DeepseekHarness\股票分析投资'
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, '.pylibs'))
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
sys.path.insert(0, os.path.join(WS, 'research', 'phase2d'))
import pandas as pd
import numpy as np

from phase2d_02_execution_delay import load_year_stock

OUT = os.path.join(WS, 'research', 'phase2e', 'outputs')
REPORTS = os.path.join(WS, 'research', 'phase2e', 'reports')
AUC_DIR = r'E:\A股数据\auction_open'


def main():
    print('=' * 84)
    print('VWAP 集合竞价专项审计')
    print('=' * 84)

    it = pd.read_csv(os.path.join(OUT, 'phase2e_intraday_features.csv'),
                     encoding='utf-8-sig', dtype={
                         'message_id': str, 'stock_code': str,
                         'target_trade_date': str, 'predict_time': str})
    print('  盘中特征: %d 行' % len(it))

    # 只审计 09:35 时点（5根K线，含09:30）
    t35 = it[it['predict_time'] == '09:35'].copy()
    print('  09:35 时点: %d 行' % len(t35))

    # ---------- V1: 09:30 与 auction_open 对应关系 ----------
    print('\n[V1] 09:30 分钟K线 vs auction_open')
    auc_cache = {}
    for y in (2025, 2026):
        p = os.path.join(AUC_DIR, '%d.parquet' % y)
        if os.path.exists(p):
            d = pd.read_table(p) if p.endswith('.txt') else pd.read_parquet(p)
            d['trade_date'] = d['trade_date'].astype(str)
            d['code6'] = d['ts_code'].astype(str).str[:6]
            auc_cache[y] = d
            print('  auction_open %d: %d 行' % (y, len(d)))

    recs = []
    miss = 0
    for _, r in t35.sample(min(60, len(t35)), random_state=7).iterrows():
        code = str(r['stock_code']).zfill(6)
        d8 = str(r['target_trade_date']).replace('-', '')
        year = int(d8[:4])
        yr = load_year_stock(code, year)
        bars = yr.get(d8)
        if bars is None:
            continue
        bars = bars.copy()
        bars['hm'] = bars['hour_min'].astype(str)
        a930 = bars[bars['hm'] == '09:30']
        if not len(a930):
            continue
        a930 = a930.iloc[0]
        # 分钟单位：2025=手, 2026=股
        m_vol = float(a930['vol']) * (100 if year <= 2025 else 1)
        m_amt = float(a930['amount'])
        m_px = float(a930['open'])

        ad = auc_cache.get(year)
        row = None
        if ad is not None:
            sub = ad[(ad['code6'] == code) & (ad['trade_date'] == d8)]
            if len(sub):
                row = sub.iloc[0]
        if row is None:
            miss += 1
            continue
        recs.append(dict(
            code=code, d8=d8, year=year,
            m_vol=m_vol, m_amt=m_amt, m_px=m_px,
            a_open=float(row['open']), a_high=float(row['high']),
            a_low=float(row['low']), a_close=float(row['close']),
            a_vol=float(row['vol']), a_amt=float(row['amount']),
        ))

    print('  可对比样本: %d（auction 缺失 %d）' % (len(recs), miss))
    if not recs:
        print('  ❌ 无对比样本')
        return

    vr = pd.DataFrame(recs)
    vr['vol_ratio'] = vr['m_vol'] / vr['a_vol'].replace(0, np.nan)
    vr['amt_ratio'] = vr['m_amt'] / vr['a_amt'].replace(0, np.nan)
    vr['price_diff'] = vr['m_px'] / vr['a_open'] - 1

    print('\n  价格一致性:')
    print('    minute 09:30 open == auction_open.open 的比例: %.1f%%'
          % (100 * (vr['price_diff'].abs() < 1e-6).mean()))
    print('    价格差绝对值最大: %.4f%%' % (100 * vr['price_diff'].abs().max()))

    print('\n  成交量对应:')
    print('    m_vol/a_vol  均值 %.3f  中位 %.3f  最小 %.3f  最大 %.3f'
          % (vr['vol_ratio'].mean(), vr['vol_ratio'].median(),
             vr['vol_ratio'].min(), vr['vol_ratio'].max()))
    print('    比例 ==1 的占比: %.1f%%' % (100 * (vr['vol_ratio'].sub(1).abs() < 0.01).mean()))
    print('\n  成交额对应:')
    print('    m_amt/a_amt  均值 %.3f  中位 %.3f  最小 %.3f  最大 %.3f'
          % (vr['amt_ratio'].mean(), vr['amt_ratio'].median(),
             vr['amt_ratio'].min(), vr['amt_ratio'].max()))
    print('    比例 ==1 的占比: %.1f%%' % (100 * (vr['amt_ratio'].sub(1).abs() < 0.01).mean()))

    # ---------- V2: 两种 VWAP 口径 ----------
    print('\n[V2] 两种 VWAP 口径对比（09:35 时点）')
    vwapA, vwapB = [], []
    for _, r in t35.iterrows():
        code = str(r['stock_code']).zfill(6)
        d8 = str(r['target_trade_date']).replace('-', '')
        year = int(d8[:4])
        yr = load_year_stock(code, year)
        bars = yr.get(d8)
        if bars is None:
            vwapA.append(None)
            vwapB.append(None)
            continue
        bars = bars.copy()
        bars['hm'] = bars['hour_min'].astype(str)
        # 09:35 可用: 09:30..09:34
        av = bars[bars['hm'] < '09:35']
        if not len(av):
            vwapA.append(None)
            vwapB.append(None)
            continue
        mult = 100 if year <= 2025 else 1
        # A: 含 09:30（当前冻结口径）
        volA = float(av['vol'].astype(float).sum()) * mult
        amtA = float(av['amount'].astype(float).sum())
        vwapA.append(amtA / volA if volA > 0 else None)
        # B: 排除 09:30
        av2 = av[av['hm'] != '09:30']
        if len(av2):
            volB = float(av2['vol'].astype(float).sum()) * mult
            amtB = float(av2['amount'].astype(float).sum())
            vwapB.append(amtB / volB if volB > 0 else None)
        else:
            vwapB.append(None)

    t35 = t35.reset_index(drop=True)
    t35['vwap_A'] = vwapA
    t35['vwap_B'] = vwapB
    t35['last_price'] = pd.to_numeric(t35['last_price'], errors='coerce')
    t35['vwap_orig'] = pd.to_numeric(t35['vwap'], errors='coerce')

    # 校验 A 与冻结口径一致
    same = (t35['vwap_A'] - t35['vwap_orig']).abs() < 1e-6
    print('  A口径 与 冻结基准一致: %.1f%%' % (100 * same.mean()))

    for c in ('vwap_A', 'vwap_B'):
        t35[c] = pd.to_numeric(t35[c], errors='coerce')

    t35['dev_A'] = t35['last_price'] / t35['vwap_A'] - 1
    t35['dev_B'] = t35['last_price'] / t35['vwap_B'] - 1
    t35['vwap_shift_pct'] = t35['vwap_A'] / t35['vwap_B'] - 1
    t35['dev_shift'] = t35['dev_A'] - t35['dev_B']

    v = t35.dropna(subset=['vwap_A', 'vwap_B', 'dev_A', 'dev_B'])
    print('\n  VWAP 差异（A含竞价 vs B排除竞价）:')
    print('    A/B-1  均值 %+.4f%%  中位 %+.4f%%  p5 %+.4f%%  p95 %+.4f%%'
          % (100 * v['vwap_shift_pct'].mean(), 100 * v['vwap_shift_pct'].median(),
             100 * v['vwap_shift_pct'].quantile(.05),
             100 * v['vwap_shift_pct'].quantile(.95)))
    print('    dev 变化(A-B) 均值 %+.4f%%  中位 %+.4f%%  绝对值最大 %.4f%%'
          % (100 * v['dev_shift'].mean(), 100 * v['dev_shift'].median(),
             100 * v['dev_shift'].abs().max()))

    # ---------- V2b: VWAP_C（用 auction_open 完整竞价量）----------
    print('\n[V2b] 第三种口径 C：09:30 用 auction_open 完整量 + 09:31+ 用分钟')
    vwapC = []
    for _, r in t35.iterrows():
        code = str(r['stock_code']).zfill(6)
        d8 = str(r['target_trade_date']).replace('-', '')
        year = int(d8[:4])
        yr = load_year_stock(code, year)
        bars = yr.get(d8)
        if bars is None:
            vwapC.append(None)
            continue
        bars = bars.copy()
        bars['hm'] = bars['hour_min'].astype(str)
        cont = bars[(bars['hm'] > '09:30') & (bars['hm'] < '09:35')]
        ad = auc_cache.get(year)
        row = None
        if ad is not None:
            sub = ad[(ad['code6'] == code) & (ad['trade_date'] == d8)]
            if len(sub):
                row = sub.iloc[0]
        if row is None or not len(cont):
            vwapC.append(None)
            continue
        mult = 100 if year <= 2025 else 1
        vol = float(row['vol']) + float(cont['vol'].astype(float).sum()) * mult
        amt = float(row['amount']) + float(cont['amount'].astype(float).sum())
        vwapC.append(amt / vol if vol > 0 else None)
    t35['vwap_C'] = pd.to_numeric(pd.Series(vwapC), errors='coerce')
    t35['dev_C'] = t35['last_price'] / t35['vwap_C'] - 1
    t35['C_vs_A_pct'] = t35['vwap_C'] / t35['vwap_A'] - 1

    vc = t35.dropna(subset=['vwap_A', 'vwap_C', 'dev_A', 'dev_C'])
    print('  C(正确量) vs A(冻结): VWAP差异 均值%+.4f%% 中位%+.4f%% p5%+.4f%% p95%+.4f%%'
          % (100 * vc['C_vs_A_pct'].mean(), 100 * vc['C_vs_A_pct'].median(),
             100 * vc['C_vs_A_pct'].quantile(.05),
             100 * vc['C_vs_A_pct'].quantile(.95)))
    dshift = (vc['dev_C'] - vc['dev_A']).abs()
    print('  |dev_C - dev_A| 均值 %.4f%% 中位 %.4f%% 最大 %.4f%%'
          % (100 * dshift.mean(), 100 * dshift.median(), 100 * dshift.max()))

    # ---------- V3: 对模型状态的影响 ----------
    print('\n[V3] 对 M3 模型状态的影响')
    DEV_TRIGGER = 0.015

    def state_of(dev):
        if dev is None or pd.isna(dev):
            return 'insufficient'
        if dev > 0:
            return 'wait_above_vwap'
        if dev <= -0.03:
            return 'abandon'
        if dev > -DEV_TRIGGER:
            return 'wait_shallow'
        return 'trigger_zone'

    v['state_A'] = v['dev_A'].apply(state_of)
    v['state_B'] = v['dev_B'].apply(state_of)
    t35['state_C'] = t35['dev_C'].apply(state_of)
    vc2 = t35.dropna(subset=['dev_A', 'dev_C'])
    chg_c = (vc2['dev_A'].apply(state_of) != vc2['dev_C'].apply(state_of)).sum()
    print('  C口径状态改变: %d / %d (%.1f%%)'
          % (chg_c, len(vc2), 100 * chg_c / len(vc2)))
    ct = pd.crosstab(v['state_A'], v['state_B'])
    print('  状态迁移表（行=A含竞价, 列=B排除竞价）:')
    print(ct.to_string())
    changed = (v['state_A'] != v['state_B']).sum()
    print('\n  状态改变: %d / %d (%.1f%%)' % (changed, len(v), 100 * changed / len(v)))

    # ---------- 保存 ----------
    vr.to_csv(os.path.join(OUT, 'phase2e_vwap_auction_check.csv'),
              index=False, encoding='utf-8-sig')
    v[['message_id', 'stock_code', 'target_trade_date', 'predict_time',
       'last_price', 'vwap_A', 'vwap_B', 'dev_A', 'dev_B',
       'vwap_shift_pct', 'dev_shift', 'state_A', 'state_B']].to_csv(
        os.path.join(OUT, 'phase2e_vwap_sensitivity_0935.csv'),
        index=False, encoding='utf-8-sig')
    print('\n  已保存: phase2e_vwap_auction_check.csv')
    print('  已保存: phase2e_vwap_sensitivity_0935.csv')

    # ---------- 结论摘要 ----------
    print('\n' + '=' * 84)
    print('审计结论摘要')
    print('=' * 84)
    print('  V1 价格一致: %.1f%%' % (100 * (vr['price_diff'].abs() < 1e-6).mean()))
    print('  V1 成交量对应: 中位比例 %.3f（1.0 表示完全一致）'
          % vr['vol_ratio'].median())
    print('  V2 VWAP 偏移: 中位 %+.4f%%' % (100 * v['vwap_shift_pct'].median()))
    print('  V3 状态改变: %.1f%%' % (100 * changed / len(v)))


if __name__ == '__main__':
    main()

