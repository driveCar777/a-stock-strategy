# -*- coding: utf-8 -*-
r"""phase2d 任务C 补充：首次触及目标/风险阈值分析

严格规则：
  * 以 B1（前5分钟最高价）为买入基准
  * T+1：D0 不能卖，D0 触碰阈值只作预警
  * 同一根K线同时触及盈利与风险 -> same_bar_order_unknown，不计入确定先序
  * 逐分钟扫描 D0(B1之后) ~ D5
"""
import os
import sys
import csv

WS = r'D:\DeepseekHarness\股票分析投资'
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, '.pylibs'))
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
import pandas as pd

LEDGER = os.path.join(WS, 'research', 'phase2d', 'history_ledger')
sys.path.insert(0, os.path.join(WS, 'research', 'phase2d'))
from phase2d_02_execution_delay import (
    load_year_stock, add_days, hm_to_sec, get_bars)

TARGETS = [0.02, 0.03, 0.05]
RISKS = [-0.02, -0.03, -0.05]


def main():
    print('=' * 84)
    print('任务C 补充：首次触及分析')
    print('=' * 84)

    c = pd.read_csv(os.path.join(LEDGER, 'first_5min_stress_test.csv'),
                    encoding='utf-8-sig', dtype=str)
    cal = pd.read_csv(os.path.join(LEDGER, 'trading_calendar.csv'),
                      encoding='utf-8-sig', dtype=str)['trade_date'].tolist()
    cal_sorted = sorted(cal)
    cal_idx = {d: i for i, d in enumerate(cal_sorted)}

    ok = c[c['stress_state'] == 'ok'].copy()
    print('  B1 样本: %d' % len(ok))

    out = []
    for n, (_, r) in enumerate(ok.iterrows(), 1):
        code = r['stock_code']
        d8 = str(r['target_trade_date']).replace('-', '')
        b1 = float(r['b1_max_high'])
        b1_hm = r['b1_high_hm']
        d1 = add_days(d8, 1, cal_sorted, cal_idx)
        d3 = add_days(d8, 3, cal_sorted, cal_idx)
        d5 = add_days(d8, 5, cal_sorted, cal_idx)
        want = [x for x in [d8, d1, d3, d5] if x]
        bars = get_bars(code, want)
        if d8 not in bars:
            continue

        # 构造时间序列：D0(B1之后) + D1 + D3 + D5
        seq = []   # (d8, hour_min, high, low)
        d0 = bars[d8]
        after = d0[d0['hour_min'] > b1_hm]
        for _, x in after.iterrows():
            seq.append((d8, x['hour_min'], float(x['high']), float(x['low'])))
        for dd in [d1, d3, d5]:
            if dd and dd in bars:
                for _, x in bars[dd].iterrows():
                    seq.append((dd, x['hour_min'], float(x['high']), float(x['low'])))
        if not seq:
            continue

        row = dict(message_id=r['message_id'], target_trade_date=d8,
                   stock_code=code, stock_name=r['stock_name'],
                   pattern=r['pattern'], b1=b1, b1_hm=b1_hm)
        for t in TARGETS:
            tp_px = b1 * (1 + t)
            hit = next(((d, hm) for d, hm, hi, lo in seq if hi >= tp_px), None)
            row['first_+%d%%_date' % (t * 100)] = hit[0] if hit else ''
            row['first_+%d%%_hm' % (t * 100)] = hit[1] if hit else ''
        for t in RISKS:
            sl_px = b1 * (1 + t)
            hit = next(((d, hm) for d, hm, hi, lo in seq if lo <= sl_px), None)
            row['first_%d%%_date' % (t * 100)] = hit[0] if hit else ''
            row['first_%d%%_hm' % (t * 100)] = hit[1] if hit else ''

        # 先到 +3% 还是 -3%（同根未知）
        tp3, sl3 = b1 * 1.03, b1 * 0.97
        order = 'none'
        order_tp_hm = order_sl_hm = ''
        for d, hm, hi, lo in seq:
            ht = hi >= tp3
            hs = lo <= sl3
            if ht and hs:
                order = 'same_bar_order_unknown'
                break
            if ht:
                order = 'tp_first'
                order_tp_hm = '%s %s' % (d, hm)
                break
            if hs:
                order = 'sl_first'
                order_sl_hm = '%s %s' % (d, hm)
                break
        row['order_tp3_vs_sl3'] = order
        row['tp3_time'] = order_tp_hm
        row['sl3_time'] = order_sl_hm
        out.append(row)
        if n % 100 == 0:
            print('  进度 %d/%d' % (n, len(ok)), flush=True)

    odf = pd.DataFrame(out)
    odf.to_csv(os.path.join(LEDGER, 'first_touch_analysis.csv'),
               index=False, encoding='utf-8-sig')
    print('\n  输出: first_touch_analysis.csv (%d 行)' % len(odf))

    print('\n首次触及统计（B1 买入）:')
    for t in TARGETS:
        col = 'first_+%d%%_date' % (t * 100)
        s = odf[col].notna() & (odf[col] != '')
        print('  触及 +%d%%: %d / %d (%.1f%%)' % (t * 100, s.sum(), len(odf), 100 * s.mean()))
    for t in RISKS:
        col = 'first_%d%%_date' % (t * 100)
        s = odf[col].notna() & (odf[col] != '')
        print('  触及 %d%%: %d / %d (%.1f%%)' % (t * 100, s.sum(), len(odf), 100 * s.mean()))

    print('\n先到 +3% 还是 -3%:')
    print('  ' + odf['order_tp3_vs_sl3'].value_counts().to_string().replace('\n', '\n  '))
    print('\n按形态（先到 +3% vs -3%）:')
    ct = pd.crosstab(odf['pattern'], odf['order_tp3_vs_sl3'])
    print(ct.to_string())
    ct.to_csv(os.path.join(LEDGER, 'first_touch_by_pattern.csv'), encoding='utf-8-sig')


if __name__ == '__main__':
    main()
