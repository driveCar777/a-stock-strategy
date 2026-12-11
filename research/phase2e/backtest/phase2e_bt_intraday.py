# -*- coding: utf-8 -*-
r"""phase2e 阶段4：盘中模型 M3/M4/M5 回测

三个聚合层级（用户要求）：
  A. 预测快照级：09:35/09:40/09:45/10:00 分别统计
  B. 股票+交易日级：同一股票同日多信号去重，取首次有效信号
  C. 交易日级：按日聚合，报告有效交易日/日均/中位/日胜率

成交口径：
  * 预测时点之后才能考虑成交
  * 只扫描 hm > predict_time 的连续竞价K线（严格晚于预测时点）
  * 首次进入区间 -> 记录 signal_time
  * 模拟成交价 = 区间触及后下一根K线开盘价
  * 成交价必须 <= max_chase
  * 09:30 竞价不作为连续竞价成交

T+1：
  * D0 触及止盈/止损只记录，不视为卖出
  * 退出从 D1 开始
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
BT = os.path.join(WS, 'research', 'phase2e', 'backtest')
os.makedirs(BT, exist_ok=True)

MODELS = {
    'M3_vwap': 'phase2e_zone_M3_vwap.csv',
    'M4_pullback': 'phase2e_zone_M4_pullback.csv',
    'M5_breakout': 'phase2e_zone_M5_breakout.csv',
}
TIMES = ['09:35', '09:40', '09:45', '10:00']

FEES = dict(commission_rate=0.0001, commission_min=5.0,
            stamp_sell=0.001, transfer_rate=0.00001)
FEE_NOTE = '假设费率，非真实账户费率'


def sec_of(hm):
    h, m = hm.split(':')
    return int(h) * 3600 + int(m) * 60


def fee_buy(a):
    return max(a * FEES['commission_rate'], FEES['commission_min']) + a * FEES['transfer_rate']


def fee_sell(a):
    return max(a * FEES['commission_rate'], FEES['commission_min']) + \
        a * FEES['transfer_rate'] + a * FEES['stamp_sell']


def pct(a, b):
    if a is None or b is None or b == 0:
        return None
    try:
        return a / b - 1
    except ZeroDivisionError:
        return None


def main():
    print('=' * 84)
    print('阶段4：盘中模型 M3/M4/M5 回测')
    print('=' * 84)

    d = pd.read_parquet(os.path.join(OUT, 'daily_cache.parquet'))
    d['date'] = d['date'].astype(str)
    by_code = {c: g.sort_values('date').reset_index(drop=True)
               for c, g in d.groupby('code')}
    cal = sorted(d['date'].unique())
    cal_idx = {x: i for i, x in enumerate(cal)}

    pf = pd.read_csv(os.path.join(OUT, 'phase2e_model_features.csv'),
                     encoding='utf-8-sig', dtype={
                         'message_id': str, 'stock_code': str,
                         'target_trade_date': str})
    pat_map = {(r['message_id'], r['stock_code'], r['target_trade_date']): r['pattern']
               for _, r in pf.iterrows()}

    for model, fn in MODELS.items():
        print('\n' + '=' * 84)
        print('模型: %s' % model)
        print('=' * 84)
        z = pd.read_csv(os.path.join(OUT, fn), encoding='utf-8-sig', dtype={
            'message_id': str, 'stock_code': str,
            'target_trade_date': str, 'predict_time': str})
        print('  预测快照: %d 行' % len(z))
        rows = []
        n = 0
        for _, r in z.iterrows():
            n += 1
            if n % 400 == 0:
                print('    进度 %d/%d' % (n, len(z)), flush=True)
            rows.append(bt_snapshot(r, model, by_code, cal, cal_idx, pat_map))
        snap = pd.DataFrame(rows)

        # 保存快照级
        p = os.path.join(BT, 'phase2e_bt4_snapshots_%s.csv' % model)
        snap.to_csv(p, index=False, encoding='utf-8-sig')
        print('  快照级: %s (%d 行 × %d 列)' % (p, len(snap), len(snap.columns)))

        # A. 按预测时点汇总
        a = agg_by_time(snap, model)
        a.to_csv(os.path.join(BT, 'phase2e_bt4_by_time_%s.csv' % model),
                 index=False, encoding='utf-8-sig')
        print('\n  A. 按预测时点:')
        for _, x in a.iterrows():
            print('    %s 快照%4d 信号%3d(%s) 成交%3d  D1均值%s D1中位%s 胜率%s'
                  % (x['predict_time'], x['n_snap'], x['n_signal'],
                     x['signal_rate'], x['n_fill'], x['d1_mean'], x['d1_median'],
                     x['d1_win']))

        # B. 股票+交易日级（去重，取首次信号）
        t = agg_stock_day(snap, model)
        t.to_csv(os.path.join(BT, 'phase2e_bt4_stockday_%s.csv' % model),
                 index=False, encoding='utf-8-sig')
        print('\n  B. 股票+交易日级（去重）:')
        print('    唯一交易=%d 股票=%d 交易日=%d'
              % (len(t), t['stock_code'].nunique(), t['target_trade_date'].nunique()))
        sig = t[t['signal_generated'] == True]
        print('    有信号=%d  成交候选=%d'
              % (len(sig), int((t['fill_state'] == 'simulated_fill_candidate').sum()))
              if 'fill_state' in t.columns else '    有信号=%d' % len(sig))

        # C. 按交易日
        bd = agg_by_day(t, model)
        bd.to_csv(os.path.join(BT, 'phase2e_bt4_by_day_%s.csv' % model),
                  index=False, encoding='utf-8-sig')
        print('\n  C. 按交易日:')
        print('    有效交易日=%d' % len(bd))
        if len(bd):
            print('    日均收益=%.2f%%  日中位=%.2f%%  日胜率=%.1f%%'
                  % (100 * bd['day_mean'].mean(), 100 * bd['day_mean'].median(),
                     100 * (bd['day_mean'] > 0).mean()))

        # 按形态
        bp = agg_by_pattern(t, model)
        bp.to_csv(os.path.join(BT, 'phase2e_bt4_by_pattern_%s.csv' % model),
                  index=False, encoding='utf-8-sig')
        print('  按形态: %d 组' % len(bp))


def bt_snapshot(r, model, by_code, cal, cal_idx, pat_map):
    code = str(r['stock_code']).zfill(6)
    d8 = str(r['target_trade_date']).replace('-', '')
    T = str(r['predict_time'])
    key = (r['message_id'], r['stock_code'], str(r['target_trade_date']))
    out = dict(
        model_name=model, message_id=r['message_id'],
        stock_code=code, stock_name=r['stock_name'],
        target_trade_date=d8, predict_time=T,
        data_cutoff_time=str(r['data_cutoff_time']),
        model_state=r['model_state'], state_reason=r['state_reason'],
        pattern=pat_map.get(key, ''),
        data_quality_2026h2=('minute_agg' if d8 > '20260424' else 'warehouse'),
        bz_low=r['buy_zone_low'], bz_high=r['buy_zone_high'],
        preferred=r['preferred_entry'], max_chase=r['max_chase_price'],
        risk_invalid=r['risk_invalid_price'],
        tz_low=r['target_zone_low'], tz_high=r['target_zone_high'],
        zone_generated=(r['model_state'] == 'buy_zone'),
        signal_generated=False, fill_state='no_signal',
    )
    if not out['zone_generated']:
        return out
    for c in ('bz_low', 'bz_high', 'preferred', 'max_chase', 'risk_invalid'):
        out[c] = float(out[c]) if pd.notna(out[c]) else None
    if any(out[c] is None for c in ('bz_low', 'bz_high', 'max_chase')):
        out['fill_state'] = 'zone_field_missing'
        return out
    out['zone_width'] = out['bz_high'] - out['bz_low']
    out['zone_width_pct'] = out['zone_width'] / out['bz_high'] if out['bz_high'] else None

    yr = load_year_stock(code, int(d8[:4]))
    bars = yr.get(d8)
    if bars is None or len(bars) == 0:
        out['fill_state'] = 'no_minute'
        return out
    bars = bars.copy()
    bars['hm'] = bars['hour_min'].astype(str)
    bars['sec'] = bars['hm'].apply(sec_of)

    # 只扫描 严格晚于 predict_time 的连续竞价K线
    scan = bars[(bars['hm'] > T) & (bars['hm'] > '09:30')].reset_index(drop=True)
    if len(scan) == 0:
        out['fill_state'] = 'no_bars_after'
        return out

    bz_lo, bz_hi, mc = out['bz_low'], out['bz_high'], out['max_chase']
    entry_i = None
    for i in range(len(scan)):
        lo = float(scan.iloc[i]['low'])
        hi = float(scan.iloc[i]['high'])
        if lo <= bz_hi and hi >= bz_lo:
            entry_i = i
            break
    if entry_i is None:
        out['fill_state'] = 'zone_not_touched'
        out['scan_min_low'] = float(scan['low'].astype(float).min())
        out['scan_min_vs_hi'] = pct(out['scan_min_low'], bz_hi)
        return out

    out['signal_generated'] = True
    out['signal_time'] = scan.iloc[entry_i]['hm']
    out['signal_bar'] = scan.iloc[entry_i]['hm']
    out['bars_after_predict_to_signal'] = entry_i + 1
    out['signal_bar_low'] = float(scan.iloc[entry_i]['low'])
    out['signal_bar_high'] = float(scan.iloc[entry_i]['high'])

    # 模拟成交：信号K线之后下一根开盘
    if entry_i + 1 >= len(scan):
        out['fill_state'] = 'no_next_bar'
        return out
    fb = scan.iloc[entry_i + 1]
    fill_hm = fb['hm']
    fill_px = float(fb['open'])
    out['fill_time'] = fill_hm
    out['fill_px'] = fill_px
    out['limit_px'] = fill_px

    # 成交价约束
    if fill_px > mc:
        out['fill_state'] = 'exceeded_max_chase'
        out['fill_vs_max_chase'] = pct(fill_px, mc)
        return out
    # 涨停无法验证
    if abs(fill_px - float(fb['high'])) < 1e-9 and abs(fill_px - float(fb['low'])) < 1e-9:
        # 一字板特征
        out['fill_state'] = 'limit_move_unverifiable'
        return out
    out['fill_state'] = 'simulated_fill_candidate'
    out['unverified'] = True
    out['fill_vs_zone_low'] = pct(fill_px, bz_lo)
    out['fill_vs_preferred'] = pct(fill_px, out['preferred']) if out['preferred'] else None

    # 收益
    fi = entry_i + 1
    base_sec = sec_of(fill_hm)
    for mins in (30, 60):
        target = base_sec + mins * 60
        cand = bars[bars['sec'] <= target]
        if len(cand):
            out['ret_%dm' % mins] = pct(float(cand.iloc[-1]['close']), fill_px)
    if 0 in out.get('_d', {}):
        pass
    # 日线
    g = by_code.get(code)
    ti = cal_idx.get(d8)
    d_bars = {}
    if g is not None and ti is not None:
        idx = {x: i for i, x in enumerate(g['date'])}
        for k in (0, 1, 3, 5):
            j = ti + k
            if j < len(cal):
                dd = cal[j]
                ii = idx.get(dd)
                if ii is not None:
                    d_bars[k] = g.iloc[ii]
    if 0 in d_bars:
        out['ret_d0'] = pct(float(d_bars[0]['close']), fill_px)
    if 1 in d_bars:
        out['ret_d1_open'] = pct(float(d_bars[1]['open']), fill_px)
        out['ret_d1_close'] = pct(float(d_bars[1]['close']), fill_px)
    if 3 in d_bars:
        out['ret_d3'] = pct(float(d_bars[3]['close']), fill_px)
    if 5 in d_bars:
        out['ret_d5'] = pct(float(d_bars[5]['close']), fill_px)
    if 1 in d_bars:
        c1 = out.get('ret_d1_close')
        if c1 is not None:
            out['net_d1_close'] = (1 + c1) * (1 - fee_buy(1.0)) * (1 - fee_sell(1.0)) - 1

    highs, lows = [], []
    rest = bars[bars['sec'] >= base_sec]
    if len(rest):
        highs.append(float(rest['high'].astype(float).max()))
        lows.append(float(rest['low'].astype(float).min()))
    for k in (1, 3, 5):
        if k in d_bars:
            highs.append(float(d_bars[k]['high']))
            lows.append(float(d_bars[k]['low']))
    if highs:
        out['mfe'] = pct(max(highs), fill_px)
        out['mae'] = pct(min(lows), fill_px)

    # 首次触及 ±2/3/5%（从成交后开始，逐分钟 + 日线）
    seq = []
    if len(rest):
        for _, x in rest.iterrows():
            seq.append((x['hm'], float(x['high']), float(x['low'])))
    for k in (1, 3, 5):
        if k in d_bars:
            seq.append(('D%d' % k, float(d_bars[k]['high']), float(d_bars[k]['low'])))
    for t in (0.02, 0.03, 0.05):
        hit = next(((hm, ) for hm, hi, lo in seq if hi >= fill_px * (1 + t)), None)
        out['first_+%d%%' % int(t * 100)] = hit[0] if hit else ''
    for t in (-0.02, -0.03, -0.05):
        hit = next(((hm, ) for hm, hi, lo in seq if lo <= fill_px * (1 + t)), None)
        out['first_%d%%' % int(t * 100)] = hit[0] if hit else ''

    # 先到 +3% 还是 -3%（同根未知）
    order = 'none'
    for hm, hi, lo in seq:
        ht = hi >= fill_px * 1.03
        hs = lo <= fill_px * 0.97
        if ht and hs:
            order = 'same_bar_order_unknown'
            break
        if ht:
            order = 'tp_first'
            break
        if hs:
            order = 'sl_first'
            break
    out['order_3pct'] = order
    return out


def agg_by_time(snap, model):
    rows = []
    for T in TIMES:
        g = snap[snap['predict_time'] == T]
        if not len(g):
            continue
        z = g[g['zone_generated'] == True]
        sig = z[z['signal_generated'] == True]
        fill = z[z['fill_state'] == 'simulated_fill_candidate']
        d1 = pd.to_numeric(fill['ret_d1_close'], errors='coerce').dropna() \
            if 'ret_d1_close' in fill.columns else pd.Series(dtype=float)
        rows.append(dict(
            model=model, predict_time=T, n_snap=len(g),
            n_zone=len(z), n_signal=len(sig), n_fill=len(fill),
            signal_rate='%.1f%%' % (100 * len(sig) / len(z)) if len(z) else '0%',
            prec_touch=int(pd.to_numeric(z['preferred'], errors='coerce')
                           .notna().sum()) if 'preferred' in z.columns else 0,
            d1_mean='%.2f%%' % (100 * d1.mean()) if len(d1) else 'n/a',
            d1_median='%.2f%%' % (100 * d1.median()) if len(d1) else 'n/a',
            d1_win='%.1f%%' % (100 * (d1 > 0).mean()) if len(d1) else 'n/a',
        ))
    return pd.DataFrame(rows)


def agg_stock_day(snap, model):
    """同一股票+交易日：取首次有效信号"""
    rows = []
    for (code, d8), g in snap.groupby(['stock_code', 'target_trade_date']):
        g = g.sort_values('predict_time')
        sigs = g[g['signal_generated'] == True]
        r = dict(model=model, stock_code=code, target_trade_date=d8,
                 pattern=g['pattern'].iloc[0] if 'pattern' in g.columns else '',
                 n_snapshots=len(g),
                 n_signal_snapshots=len(sigs))
        if not len(sigs):
            r['signal_generated'] = False
            r['fill_state'] = g['fill_state'].iloc[0]
            r['first_signal_time'] = ''
            rows.append(r)
            continue
        f = sigs.iloc[0]
        r['signal_generated'] = True
        r['first_signal_time'] = f['predict_time']
        r['first_signal_bar'] = f['signal_time']
        r['fill_state'] = f['fill_state']
        for c in ('fill_time', 'fill_px', 'ret_30m', 'ret_60m', 'ret_d0',
                  'ret_d1_open', 'ret_d1_close', 'ret_d3', 'ret_d5',
                  'mfe', 'mae', 'net_d1_close', 'order_3pct',
                  'fill_vs_zone_low', 'fill_vs_preferred',
                  'zone_width_pct', 'bz_low', 'bz_high', 'max_chase',
                  'data_quality_2026h2'):
            r[c] = f.get(c)
        for c in [x for x in f.index if x.startswith('first_')]:
            r[c] = f.get(c)
        rows.append(r)
    return pd.DataFrame(rows)


def agg_by_day(t, model):
    rows = []
    for d8, g in t.groupby('target_trade_date'):
        rows.append(dict(
            model=model, target_trade_date=d8, n=len(g),
            n_stock=g['stock_code'].nunique(),
            n_signal=int(g['signal_generated'].sum()) if 'signal_generated' in g.columns else 0,
            day_mean=pd.to_numeric(g['ret_d1_close'], errors='coerce').mean()
            if 'ret_d1_close' in g.columns else None,
        ))
    d = pd.DataFrame(rows)
    d = d.dropna(subset=['day_mean'])
    return d


def agg_by_pattern(t, model):
    rows = []
    for p, g in t.groupby(t['pattern'].fillna('')):
        s = pd.to_numeric(g['ret_d1_close'], errors='coerce').dropna() \
            if 'ret_d1_close' in g.columns else pd.Series(dtype=float)
        rows.append(dict(
            model=model, pattern=p, n=len(g),
            n_stock=g['stock_code'].nunique(),
            n_day=g['target_trade_date'].nunique(),
            n_signal=int(g['signal_generated'].sum()) if 'signal_generated' in g.columns else 0,
            n_fill=int((g['fill_state'] == 'simulated_fill_candidate').sum())
            if 'fill_state' in g.columns else 0,
            d1_mean=float(s.mean()) if len(s) else None,
            d1_median=float(s.median()) if len(s) else None,
            d1_win=float((s > 0).mean()) if len(s) else None,
        ))
    return pd.DataFrame(rows)


if __name__ == '__main__':
    main()

