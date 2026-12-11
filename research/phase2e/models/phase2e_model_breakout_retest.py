# -*- coding: utf-8 -*-
r"""盘中模型 5：突破与回踩

适用：盘中任一时点
数据：只用 predict_time 之前已完成的分钟K线
      突破位 = T-1 的 20 日最高价（来自阶段1盘前特征，属 T-1 及以前）

计算公式（参数为先验默认值，冻结）：
  level       = high20（T-1 及以前的20日最高）
  day_high    = 截至目前日内最高
  broke       = day_high > level  （已突破）
  retest_gap  = last_price / level - 1

  buy_zone_low  = level * (1 - BZ_LOW)
  buy_zone_high = level * (1 + BZ_HIGH)
  preferred     = level
  max_chase     = level * (1 + CHASE_UP)
  risk_invalid  = level * (1 - RISK_TOL)
  target_low    = day_high * (1 - T_TOL)
  target_high   = day_high * (1 + T_UP)

状态：
  buy_zone           已突破 且 回踩至突破位附近
  wait               未突破 / 已远离突破位（无回踩机会）
  abandon            假突破（已跌回突破位下方过多）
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

MODEL_NAME = 'M5_breakout_retest'

# ---- 先验参数（冻结）----
MIN_BARS = 3
BZ_LOW = 0.010          # 区间下沿 = level*0.99
BZ_HIGH = 0.010         # 区间上沿 = level*1.01
CHASE_UP = 0.020        # 最高追价 = level*1.02
RISK_TOL = 0.030        # 失效 = level*0.97（跌回平台内）
FAR_ABOVE = 0.030       # 现价高于 level 3% 以上 -> 无回踩，wait
MAX_ABOVE_PREV = 0.050  # 现价相对昨收涨幅上限（先验风险保护）
T_TOL = 0.005
T_UP = 0.030

PARAMS = dict(level='high20(T-1)', min_bars=MIN_BARS,
              bz_low=BZ_LOW, bz_high=BZ_HIGH, chase_up=CHASE_UP,
              risk_tol=RISK_TOL, far_above=FAR_ABOVE,
              t_tol=T_TOL, t_up=T_UP)


def run():
    print('=' * 78)
    print('盘中模型 5：突破与回踩')
    print('=' * 78)
    it = load_intraday_features()
    pm = load_premarket_features()
    key = ['message_id', 'stock_code', 'target_trade_date']
    df = it.merge(pm[key + ['stock_name', 'high20', 'prev_close']], on=key, how='left')
    print('  输入: %d 行' % len(df))

    for c in ('last_price', 'day_high_so_far', 'day_low_so_far',
              'bars_used', 'high20'):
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
        level = r['high20']
        if pd.isna(px) or pd.isna(hi) or pd.isna(level) or level <= 0:
            push(r, S_NODATA, '缺 price/high20', data_quality='missing_level')
            continue

        # 未突破
        if hi <= level:
            push(r, S_WAIT, '日内最高 %.2f 未突破 %s=%.2f'
                 % (hi, 'high20', level),
                 data_quality='ok', note='level=%.3f hi=%.3f' % (level, hi))
            continue
        # 已跌回突破位下方过多 -> 假突破
        if px < level * (1 - RISK_TOL):
            push(r, S_ABANDON, '已跌回突破位 %.2f 下方 %.2f%%（假突破）'
                 % (level, 100 * (1 - px / level)),
                 data_quality='ok', note='level=%.3f px=%.3f' % (level, px))
            continue
        # 已远离突破位（无回踩机会）
        gap = px / level - 1
        if gap > FAR_ABOVE:
            push(r, S_WAIT, '现价高于突破位 %.2f%%，无回踩机会'
                 % (100 * gap),
                 data_quality='ok', note='gap=%.4f' % gap)
            continue

        bz_low = level * (1 - BZ_LOW)
        bz_high = level * (1 + BZ_HIGH)

        # 严格判断价格是否落在区间内（修正：原版可能 price > bz_high 仍判 buy_zone）
        if px > bz_high:
            push(r, S_WAIT, '现价 %.2f 高于买入区间上沿 %.2f，不追'
                 % (px, bz_high),
                 data_quality='ok',
                 note='level=%.3f px=%.3f gap=%.4f' % (level, px, gap))
            continue
        if px < bz_low:
            push(r, S_WAIT, '现价 %.2f 低于买入区间下沿 %.2f，等回踩确认'
                 % (px, bz_low),
                 data_quality='ok',
                 note='level=%.3f px=%.3f gap=%.4f' % (level, px, gap))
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

        chase = level * (1 + CHASE_UP)
        risk = level * (1 - RISK_TOL)
        t_low = hi * (1 - T_TOL)
        t_high = hi * (1 + T_UP)

        push(r, S_BUY, '已突破 %.2f，回踩至区间 [%.2f, %.2f]'
             % (level, bz_low, bz_high),
             bz_low=bz_low, bz_high=bz_high, pref=level, chase=chase,
             risk=risk, tz_low=t_low, tz_high=t_high,
             data_quality='ok',
             note='level=%.3f px=%.3f hi=%.3f gap=%.4f'
                  % (level, px, hi, gap))

    p, out = save_model_output('M5_breakout', rows)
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
