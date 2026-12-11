# -*- coding: utf-8 -*-
r"""盘中模型 4：开盘回撤与反弹

适用：盘中任一时点
数据：只用 predict_time 之前已完成的分钟K线

计算公式（参数为先验默认值，冻结）：
  open        = 09:30 集合竞价开盘价
  day_high    = 截至目前日内最高
  day_low     = 截至目前日内最低
  pullback    = 1 - last_price / day_high          （自高点回撤）
  recover     = last_price / day_low - 1           （自低点回升）

  buy_zone_low  = last_price * (1 - BZ_LOW)
  buy_zone_high = last_price * (1 + BZ_HIGH)
  preferred     = last_price
  max_chase     = day_high * (1 - CHASE_FROM_HIGH)
  risk_invalid  = day_low * (1 - RISK_TOL)
  target_low    = day_high * (1 - T_TOL)
  target_high   = day_high * (1 + T_UP)

状态：
  buy_zone           回撤达阈值 且 已自低点回升（确认）
  wait               回撤不足 / 贴近日内低点未确认
  abandon            回撤过深
  insufficient_data  数据不足
"""
import os
import sys

WS = r'D:\DeepseekHarness\股票分析投资'
sys.path.insert(0, os.path.join(WS, 'research', 'phase2e', 'models'))
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, '.pylibs'))
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
import pandas as pd

from phase2e_models_common import (
    load_premarket_features, load_intraday_features,
    save_model_output, make_row, S_BUY, S_WAIT, S_ABANDON, S_NODATA)

MODEL_NAME = 'M4_opening_pullback'

# ---- 先验参数（冻结）----
PULLBACK_MIN = 0.020    # 自高点回撤 >= 2% 才考虑
PULLBACK_MAX = 0.060    # 回撤 > 6% 视为走坏
RECOVER_MIN = 0.005     # 自低点回升 >= 0.5% 作为确认
MIN_BARS = 3
MAX_ABOVE_PREV = 0.050  # 现价相对昨收涨幅上限（先验风险保护）
BZ_LOW = 0.005
BZ_HIGH = 0.005
CHASE_FROM_HIGH = 0.010
RISK_TOL = 0.010
T_TOL = 0.005
T_UP = 0.020

PARAMS = dict(pullback_min=PULLBACK_MIN, pullback_max=PULLBACK_MAX,
              recover_min=RECOVER_MIN, min_bars=MIN_BARS,
              bz_low=BZ_LOW, bz_high=BZ_HIGH,
              chase_from_high=CHASE_FROM_HIGH, risk_tol=RISK_TOL,
              t_tol=T_TOL, t_up=T_UP)


def run():
    print('=' * 78)
    print('盘中模型 4：开盘回撤与反弹')
    print('=' * 78)
    it = load_intraday_features()
    pm = load_premarket_features()
    key = ['message_id', 'stock_code', 'target_trade_date']
    df = it.merge(pm[key + ['stock_name', 'prev_close']], on=key, how='left')
    print('  输入: %d 行' % len(df))

    for c in ('last_price', 'day_high_so_far', 'day_low_so_far',
              'bars_used', 'prev_close'):
        df[c] = pd.to_numeric(df[c], errors='coerce')

    rows = []
    stat = {}

    def push(r, state, reason, **kw):
        rows.append(make_row(MODEL_NAME, r, state, reason,
                             predict_time=r['predict_time'],
                             cutoff=r['data_cutoff_time'],
                             cutoff_kind='intraday_bar_close',
                             params=PARAMS, **kw))
        stat[state] = stat.get(state, 0) + 1

    for _, r in df.iterrows():
        if r.get('state') != 'ok' or pd.isna(r['bars_used']) or r['bars_used'] < MIN_BARS:
            push(r, S_NODATA, '已完成K线不足 %d 根' % MIN_BARS,
                 data_quality='insufficient_bars')
            continue
        px = r['last_price']
        hi = r['day_high_so_far']
        lo = r['day_low_so_far']
        if pd.isna(px) or pd.isna(hi) or pd.isna(lo) or hi <= 0 or lo <= 0:
            push(r, S_NODATA, '缺 price/high/low', data_quality='missing_price')
            continue

        pullback = 1 - px / hi
        recover = px / lo - 1

        if pullback < PULLBACK_MIN:
            push(r, S_WAIT, '自高点回撤仅 %.2f%%，未达 %.0f%%'
                 % (100 * pullback, 100 * PULLBACK_MIN),
                 data_quality='ok', note='pb=%.4f' % pullback)
            continue
        if pullback > PULLBACK_MAX:
            push(r, S_ABANDON, '自高点回撤 %.2f%% 超过 %.0f%%（走势走坏）'
                 % (100 * pullback, 100 * PULLBACK_MAX),
                 data_quality='ok', note='pb=%.4f' % pullback)
            continue
        # 相对昨收仍偏高 -> 不追
        pc = r.get('prev_close')
        if pc is not None and not (isinstance(pc, float) and pc != pc) and pc > 0:
            up = px / pc - 1
            if up > MAX_ABOVE_PREV:
                push(r, S_WAIT, '现价相对昨收仍高 %.2f%%（上限 %.0f%%），不追'
                     % (100 * up, 100 * MAX_ABOVE_PREV),
                     data_quality='ok', note='up_vs_prev=%.4f' % up)
                continue

        if recover < RECOVER_MIN:
            push(r, S_WAIT, '已回撤 %.2f%% 但仍贴近日内低点（回升 %.2f%%）'
                 % (100 * pullback, 100 * recover),
                 data_quality='ok', note='pb=%.4f rec=%.4f' % (pullback, recover))
            continue

        bz_low = px * (1 - BZ_LOW)
        bz_high = px * (1 + BZ_HIGH)
        chase = hi * (1 - CHASE_FROM_HIGH)
        risk = lo * (1 - RISK_TOL)
        t_low = hi * (1 - T_TOL)
        t_high = hi * (1 + T_UP)

        push(r, S_BUY, '回撤 %.2f%%，自低点回升 %.2f%%'
             % (100 * pullback, 100 * recover),
             bz_low=bz_low, bz_high=bz_high, pref=px, chase=chase,
             risk=risk, tz_low=t_low, tz_high=t_high,
             data_quality='ok',
             note='pb=%.4f rec=%.4f hi=%.3f lo=%.3f' % (pullback, recover, hi, lo))

    p, out = save_model_output('M4_pullback', rows)
    print('  状态分布: %s' % stat)
    print('  输出: %s (%d 行)' % (p, len(out)))
    print('\n  样例（前 4 条 buy_zone）:')
    for _, x in out[out['model_state'] == S_BUY].head(4).iterrows():
        print('    %s %s@%s 区间[%.2f, %.2f] 追价%.2f 失效%.2f 目标[%.2f, %.2f]  %s'
              % (x['stock_code'], x['target_trade_date'], x['predict_time'],
                 x['buy_zone_low'], x['buy_zone_high'], x['max_chase_price'],
                 x['risk_invalid_price'], x['target_zone_low'],
                 x['target_zone_high'], x['note']))
    return out


if __name__ == '__main__':
    run()
