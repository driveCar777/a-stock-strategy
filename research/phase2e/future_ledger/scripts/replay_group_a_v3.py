# -*- coding: utf-8 -*-
r"""A 组回放 v3：12:00 送达，向后扫描 5 个交易日

核心规则：
  1. 12:00 送达 -> 首次可执行 13:00
  2. 不得使用 12:00 之前的价格作为成交依据
  3. 信号K线收盘价不用于成交 -> 用下一根开盘
  4. T+1
  5. 向后最多扫描 5 个交易日找入场机会
"""
import os
import sys
import json

WS = r'D:\DeepseekHarness\股票分析投资'
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, '.pylibs'))
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
import pandas as pd

FL = os.path.join(WS, 'research', 'phase2e', 'future_ledger')
CACHE = os.path.join(FL, '_data_cache')

RECS = [
    dict(idx=1, code='300353', name='东土科技', date='2026-12-01',
         lo=15.25, hi=15.87, tp=17.12, sl=14.47, pos=None),
    dict(idx=2, code='603496', name='恒为科技', date='2026-12-02',
         lo=20.78, hi=21.62, tp=23.32, sl=19.72, pos=None),
    dict(idx=3, code='603583', name='捷昌驱动', date='2026-12-03',
         lo=28.88, hi=30.06, tp=32.42, sl=27.41, pos=None),
    dict(idx=4, code='002086', name='东方海洋', date='2026-12-04',
         lo=4.46, hi=4.64, tp=5.01, sl=4.23, pos=0.10),
    dict(idx=5, code='002268', name='电科网安', date='2026-12-07',
         lo=17.66, hi=18.38, tp=19.82, sl=16.76, pos=0.10),
    dict(idx=6, code='002272', name='川润股份', date='2026-12-08',
         lo=12.97, hi=13.49, tp=14.55, sl=12.30, pos=0.10),
]


def load_day(code, d8):
    p = os.path.join(CACHE, '%s_%s.parquet'
                     % (code.replace('.', '_'), d8))
    if not os.path.exists(p):
        return None
    d = pd.read_parquet(p)
    d['trade_time'] = pd.to_datetime(d['trade_time'])
    d['hm'] = d['trade_time'].dt.strftime('%H:%M')
    return d.sort_values('hm').reset_index(drop=True)


def all_days(code):
    pre = code.replace('.', '_') + '_2026'
    ds = set()
    for f in os.listdir(CACHE):
        if f.startswith(pre) and f.endswith('.parquet') and '_ALL' not in f:
            ds.add(f.split('_')[-1].replace('.parquet', ''))
    return sorted(ds)


def main():
    print('=' * 84)
    print('A 组回放 v3：12:00 送达，向后扫 5 日')
    print('=' * 84)

    results = []
    for r in RECS:
        code = r['code'] + ('.SH' if r['code'].startswith('6') else '.SZ')
        d0 = r['date'].replace('-', '')
        days = all_days(code)
        idx0 = days.index(d0) if d0 in days else -1
        out = dict(
            recommendation_instance_id='RI_2026_%02d' % r['idx'],
            stock_code=code, stock_name=r['name'],
            selection_date=r['date'],
            buy_zone=[r['lo'], r['hi']],
            take_profit=r['tp'], stop_loss=r['sl'],
            position_pct=r['pos'],
            delivery_time='12:00', first_executable_time='13:00',
        )
        # 选股日概况
        b0 = load_day(code, d0)
        if b0 is not None:
            out['selection_day'] = dict(
                open=float(b0.iloc[0]['open']),
                high=float(b0['high'].max()),
                low=float(b0['low'].min()),
                close=float(b0.iloc[-1]['close']),
                pre1200_low=float(b0[b0['hm'] <= '11:30']['low'].min()),
                pre1200_high=float(b0[b0['hm'] <= '11:30']['high'].max()),
                post1300_low=float(b0[b0['hm'] >= '13:01']['low'].min())
                if len(b0[b0['hm'] >= '13:01']) else None,
            )

        lo, hi = r['lo'], r['hi']
        entry = None
        scan = []
        for k in range(0, 6):
            if idx0 < 0 or idx0 + k >= len(days):
                break
            d8 = days[idx0 + k]
            bars = load_day(code, d8)
            if bars is None:
                continue
            # 第0天只用 13:00 后；后续天全天可用
            cand = bars[bars['hm'] >= '13:01'] if k == 0 else bars
            if not len(cand):
                continue
            cand = cand.reset_index(drop=True)
            hit = None
            for i in range(len(cand)):
                if float(cand.iloc[i]['low']) <= hi and \
                   float(cand.iloc[i]['high']) >= lo:
                    hit = (i, d8, cand)
                    break
            scan.append(dict(day=d8, days_after=k,
                             low=float(cand['low'].min()),
                             high=float(cand['high'].max()),
                             touched=hit is not None))
            if hit and entry is None:
                entry = hit
        out['scan'] = scan
        out['entry_found'] = entry is not None

        if entry is None:
            out['status'] = 'zone_not_touched_within_5days'
            results.append(out)
            continue

        i, d8, cand = entry
        out['entry_day'] = d8
        out['entry_days_after'] = scan[[x['day'] for x in scan].index(d8)]['days_after']
        out['first_entry_time'] = cand.iloc[i]['hm']
        out['status'] = 'zone_touched'

        # 三情景
        scen = {}
        for tag, px in (('low', lo), ('mid', (lo + hi) / 2), ('high', hi)):
            ti = None
            for j in range(i, len(cand)):
                if float(cand.iloc[j]['low']) <= px:
                    ti = j
                    break
            if ti is None or ti + 1 >= len(cand):
                scen[tag] = dict(fill_status='not_touched' if ti is None
                                 else 'no_next_bar')
                continue
            fill_px = float(cand.iloc[ti + 1]['open'])
            # 后续表现：当日剩余 + 之后交易日
            seq = []
            for j in range(ti + 1, len(cand)):
                seq.append((cand.iloc[j]['hm'],
                            float(cand.iloc[j]['high']),
                            float(cand.iloc[j]['low']),
                            float(cand.iloc[j]['close'])))
            ei = days.index(d8)
            for k2 in range(ei + 1, min(ei + 6, len(days))):
                db = load_day(code, days[k2])
                if db is None:
                    continue
                seq.append((days[k2], float(db['high'].max()),
                            float(db['low'].min()),
                            float(db.iloc[-1]['close'])))
            tp_t = next((x[0] for x in seq if x[1] >= r['tp']), None)
            sl_t = next((x[0] for x in seq if x[2] <= r['sl']), None)
            scen[tag] = dict(
                fill_status='simulated_fill_candidate',
                fill_verified='unverified',
                touch_time=cand.iloc[ti]['hm'],
                fill_time=cand.iloc[ti + 1]['hm'],
                fill_px=fill_px,
                tp_touched_at=tp_t, sl_touched_at=sl_t,
                mfe=round(max(x[1] / fill_px - 1 for x in seq), 4) if seq else None,
                mae=round(min(x[2] / fill_px - 1 for x in seq), 4) if seq else None,
                last_close=seq[-1][3] if seq else None,
                ret_to_last=(round(seq[-1][3] / fill_px - 1, 4)
                             if seq else None),
                days_observed=len(seq),
            )
        out['scenarios'] = scen
        results.append(out)

    p = os.path.join(FL, 'analysis_records', 'A_advisor_raw',
                     'batch1_replay_v3.json')
    with open(p, 'w', encoding='utf-8') as f:
        json.dump(dict(
            group='A', group_label='投顾原始价格执行',
            policy='delivery_1200 -> first_executable_1300, scan_5days',
            generated_at='2026-12-11T13:40:00+08:00',
            data_source='API补全缓存 _data_cache (12-01~12-10)',
            results=results), f, ensure_ascii=False, indent=1)
    print('  已写: %s\n' % p)

    print('  %-4s %-9s %-12s %-8s %-14s %s' %
          ('#', '名称', '入选日', '入场日', '入场时间', '状态'))
    for x in results:
        print('  %-4s %-9s %-12s %-8s %-14s %s' % (
            x['recommendation_instance_id'][-2:], x['stock_name'],
            x['selection_date'],
            x.get('entry_day', '-'),
            x.get('first_entry_time', '-'),
            x['status'] + (' (T+%d)' % x['entry_days_after']
                           if x.get('entry_days_after') is not None else '')))

    print('\n  扫描明细（选股日起 5 日内）:')
    for x in results:
        print('    %s %s:' % (x['stock_code'], x['stock_name']))
        for s in x.get('scan', []):
            print('      %s (T+%d) 低%.2f 高%.2f %s'
                  % (s['day'], s['days_after'], s['low'], s['high'],
                     '✅进入区间' if s['touched'] else ''))

    print('\n  ⚠️ 所有成交 simulated_fill_candidate + unverified')

    # 汇总
    n_touch = sum(1 for x in results if x['entry_found'])
    print('\n  进入区间: %d / %d' % (n_touch, len(results)))
    for x in results:
        if x['entry_found']:
            sc = x['scenarios']
            for tag in ('low', 'mid', 'high'):
                s = sc.get(tag, {})
                if s.get('fill_status') == 'simulated_fill_candidate':
                    print('    %s %s: 成交%.2f MFE%+.2f%% MAE%+.2f%% 期末%+.2f%%'
                          % (x['stock_name'], tag, s['fill_px'],
                             100 * (s['mfe'] or 0), 100 * (s['mae'] or 0),
                             100 * (s['ret_to_last'] or 0)))


if __name__ == '__main__':
    main()
