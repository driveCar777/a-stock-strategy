# -*- coding: utf-8 -*-
r"""P3-4/P3-6：A 组回放（投顾原始价格）+ 数据边界处理

核心约束：
  * 送达时间未知 -> Case C：从下一交易日开始保守验证
  * 数据止于 2026-12-04 -> 只有 3 条推荐有次交易日数据
  * T+1：D0 不可卖
  * 只用已完成K线
"""
import os
import sys
import json

WS = r'D:\DeepseekHarness\股票分析投资'
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, '.pylibs'))
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
sys.path.insert(0, os.path.join(WS, 'research', 'phase2d'))
import pandas as pd
from phase2d_02_execution_delay import load_year_stock

FL = os.path.join(WS, 'research', 'phase2e', 'future_ledger')

RECS = [
    dict(idx=1, code='300353', name='东土科技', sel='2026-12-01',
         lo=15.25, hi=15.87, tp=17.12, sl=14.47),
    dict(idx=2, code='603496', name='恒为科技', sel='2026-12-02',
         lo=20.78, hi=21.62, tp=23.32, sl=19.72),
    dict(idx=3, code='603583', name='捷昌驱动', sel='2026-12-03',
         lo=28.88, hi=30.06, tp=32.42, sl=27.41),
    dict(idx=4, code='002086', name='东方海洋', sel='2026-12-04',
         lo=4.46, hi=4.64, tp=5.01, sl=4.23),
    dict(idx=5, code='002268', name='电科网安', sel='2026-12-07',
         lo=17.66, hi=18.38, tp=19.82, sl=16.76),
    dict(idx=6, code='002272', name='川润股份', sel='2026-12-08',
         lo=12.97, hi=13.49, tp=14.55, sl=12.30),
]

DATA_END = '20261204'


def sec_of(hm):
    h, m = str(hm).split(':')
    return int(h) * 3600 + int(m) * 60


def main():
    print('=' * 80)
    print('P3-6：A 组历史回放（保守口径）')
    print('=' * 80)
    print('  送达时间未知 -> Case C：从下一交易日开始验证')
    print('  数据止于 %s' % DATA_END)
    print()

    # 交易日历（用 300353 的 2026 分钟数据）
    yr = load_year_stock('300353', 2026)
    cal = sorted(yr.keys())
    ci = {d: i for i, d in enumerate(cal)}

    results = []
    for r in RECS:
        d8 = r['sel'].replace('-', '')
        out = dict(
            recommendation_instance_id='RI_BATCH1_%02d' % r['idx'],
            stock_code=r['code'], stock_name=r['name'],
            selection_date=r['sel'],
            buy_zone_low=r['lo'], buy_zone_high=r['hi'],
            take_profit=r['tp'], stop_loss=r['sl'],
            delivery_time_class='late_session',
            send_time_precision='late_session_only',
            execution_time_status='unverified',
            replay_start_policy='next_trading_day_case_C',
        )
        # 确定下一交易日
        if d8 not in ci:
            out.update(
                status='selection_date_not_in_data',
                detail='入选日 %s 无行情数据' % r['sel'],
                zone_touched=None, simulated_fill=None)
            results.append(out)
            continue
        nxt = cal[ci[d8] + 1] if ci[d8] + 1 < len(cal) else None
        out['next_trading_day'] = ('%s-%s-%s' % (nxt[:4], nxt[4:6], nxt[6:])
                                   if nxt else None)
        if nxt is None:
            out.update(status='no_next_trading_day',
                       detail='入选日后无交易日数据',
                       zone_touched=None, simulated_fill=None)
            results.append(out)
            continue

        bars = load_year_stock(r['code'], 2026).get(nxt)
        if bars is None:
            out.update(status='no_data_on_next_day',
                       detail='次交易日 %s 无该股数据' % nxt,
                       zone_touched=None, simulated_fill=None)
            results.append(out)
            continue

        bars = bars.sort_values('hour_min').reset_index(drop=True)
        bars['hm'] = bars['hour_min'].astype(str)
        bars['sec'] = bars['hm'].apply(sec_of)
        cont = bars[bars['hm'] > '09:30'].reset_index(drop=True)

        lo, hi = r['lo'], r['hi']
        # 首次进入区间（连续竞价）
        ent = None
        for i in range(len(cont)):
            if float(cont.iloc[i]['low']) <= hi and float(cont.iloc[i]['high']) >= lo:
                ent = i
                break
        out['zone_touched'] = ent is not None
        out['open_930'] = float(bars[bars['hm'] == '09:30'].iloc[0]['open']) \
            if len(bars[bars['hm'] == '09:30']) else None
        out['day_low'] = float(bars['low'].astype(float).min())
        out['day_high'] = float(bars['high'].astype(float).max())
        out['day_close'] = float(bars.iloc[-1]['close'])
        out['gap_from_prior_close'] = None

        if ent is None:
            out.update(status='zone_not_touched',
                       detail='次交易日未进入推荐区间',
                       simulated_fill=None)
            results.append(out)
            continue

        # 三情景：区间下沿/中点/上沿
        scen = {}
        for tag, px in (('low', lo), ('mid', (lo + hi) / 2), ('high', hi)):
            ti = None
            for j in range(ent, len(cont)):
                if float(cont.iloc[j]['low']) <= px:
                    ti = j
                    break
            if ti is None or ti + 1 >= len(cont):
                scen[tag] = dict(touched=(ti is not None),
                                 fill_status='no_next_bar' if ti is not None
                                 else 'not_touched')
                continue
            fill_px = float(cont.iloc[ti + 1]['open'])
            scen[tag] = dict(
                touched=True,
                touch_time=cont.iloc[ti]['hm'],
                fill_time=cont.iloc[ti + 1]['hm'],
                fill_px=fill_px,
                fill_status='simulated_fill_candidate',
                fill_verified='unverified',
                note='无盘口逐笔，非真实成交')
        out['scenarios'] = scen
        out['first_entry_time'] = cont.iloc[ent]['hm']
        out['zone_width'] = hi - lo
        out['zone_width_pct'] = (hi - lo) / hi
        out.update(status='zone_touched',
                   detail='次交易日 %s 首次进入区间 %s'
                          % (nxt, out['first_entry_time']),
                   simulated_fill=any(
                       s.get('fill_status') == 'simulated_fill_candidate'
                       for s in scen.values()))
        # 后续可评估天数（数据边界）
        out['days_after_entry_available'] = len(cal) - (ci[nxt] + 1)
        results.append(out)

    # 输出
    p = os.path.join(FL, 'analysis_records', 'A_advisor_raw',
                     'batch1_replay.json')
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w', encoding='utf-8') as f:
        json.dump(dict(
            group='A', group_label='投顾原始价格执行',
            generated_at='2026-12-11T13:08:11+08:00',
            policy='send_time_unknown -> next_trading_day_case_C',
            data_end=DATA_END,
            results=results,
        ), f, ensure_ascii=False, indent=1)
    print('  已写: %s' % p)

    # 汇总
    print('\n  %-4s %-8s %-9s %-12s %-14s %-16s' % (
        '#', '代码', '名称', '入选日', '次交易日', '状态'))
    for x in results:
        print('  %-4s %-8s %-9s %-12s %-14s %-16s' % (
            x['recommendation_instance_id'][-2:],
            x['stock_code'], x['stock_name'], x['selection_date'],
            x.get('next_trading_day') or 'N/A', x['status']))

    n_ok = sum(1 for x in results if x['status'] == 'zone_touched')
    n_nod = sum(1 for x in results
                if x['status'] in ('selection_date_not_in_data',
                                   'no_data_on_next_day'))
    print('\n  进入区间: %d / 6' % n_ok)
    print('  数据缺失无法回放: %d / 6' % n_nod)
    print('\n  ⚠️ 所有成交均为 simulated_fill_candidate + unverified')
    print('  ⚠️ 数据止于 %s，无法评估 D1/D3/D5' % DATA_END)


if __name__ == '__main__':
    main()
