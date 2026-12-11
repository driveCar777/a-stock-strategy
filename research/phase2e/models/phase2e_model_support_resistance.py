# -*- coding: utf-8 -*-
r"""盘前模型 2：支撑阻力区间

适用：09:28 收到推荐，尚未开盘
数据：仅 T-1 及以前（data_cutoff = T-1 收盘）

计算公式（参数为先验默认值，锁定不做历史优化）：
  support    = max( {low5, low10, low20} 中 < prev_close 的最大者 )
               若无则取 low20
  resistance = min( {high5, high10, high20} 中 > prev_close 的最小者 )
               若无则取 high20

  buy_zone_low   = support * (1 - BZ_TOL_LOW)
  buy_zone_high  = support * (1 + BZ_TOL_HIGH)
  preferred      = support * (1 + BZ_PREF)
  max_chase      = min(prev_close, support * (1 + CHASE_TOL))
  risk_invalid   = support * (1 - RISK_TOL)
  target_low     = resistance * (1 - T_TOL)
  target_high    = resistance

状态：
  buy_zone           找到支撑且价格位置合理
  wait               已突破20日高点（无近端支撑，等回踩）
  abandon            跌破20日低点（支撑失效）
  insufficient_data  字段缺失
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
    load_premarket_features, save_model_output, make_row,
    S_BUY, S_WAIT, S_ABANDON, S_NODATA)

MODEL_NAME = 'M2_support_resistance'

# ---- 先验参数（冻结）----
BZ_TOL_LOW = 0.005     # 买入区间下沿 = support*0.995
BZ_TOL_HIGH = 0.020    # 买入区间上沿 = support*1.020
BZ_PREF = 0.005        # 优先买价     = support*1.005
CHASE_OVER = 0.010     # 最高追价     = 区间上沿 * (1 + CHASE_OVER)
RISK_TOL = 0.030       # 风险失效     = support*0.970
T_TOL = 0.030          # 止盈下沿     = resistance*0.970
FAR_SUPPORT = 0.100    # 支撑距 prev_close 超过 10% -> 区间不可达，给 wait
MIN_TARGET_ROOM = 0.020  # 上方阻力距现价 < 2% -> 无交易价值，给 wait

PARAMS = dict(BZ_TOL_LOW=BZ_TOL_LOW, BZ_TOL_HIGH=BZ_TOL_HIGH,
              BZ_PREF=BZ_PREF, CHASE_OVER=CHASE_OVER, RISK_TOL=RISK_TOL,
              T_TOL=T_TOL, support_windows=[5, 10, 20],
              far_support=FAR_SUPPORT, min_target_room=MIN_TARGET_ROOM)


def run():
    print('=' * 78)
    print('盘前模型 2：支撑阻力区间')
    print('=' * 78)
    f = load_premarket_features()
    print('  输入样本: %d' % len(f))

    num = ['prev_close', 'low5', 'low10', 'low20', 'high5', 'high10', 'high20']
    for c in num:
        f[c] = pd.to_numeric(f[c], errors='coerce')

    rows = []
    stat = {}

    def push(d, state, reason, **kw):
        rows.append(make_row(MODEL_NAME, d, state, reason,
                             predict_time=d['prediction_time'],
                             cutoff=d['data_cutoff_date'],
                             cutoff_kind='T-1_close', params=PARAMS, **kw))
        stat[state] = stat.get(state, 0) + 1

    for _, r in f.iterrows():
        d = r.to_dict()
        vals = {c: r[c] for c in num}
        if any(pd.isna(v) for v in vals.values()):
            push(d, S_NODATA, '缺支撑阻力字段', data_quality='missing_sr')
            continue

        pc = vals['prev_close']
        lows = {5: vals['low5'], 10: vals['low10'], 20: vals['low20']}
        highs = {5: vals['high5'], 10: vals['high10'], 20: vals['high20']}

        # 支撑：低于 prev_close 的最近一个
        below = [v for v in lows.values() if v < pc]
        support = max(below) if below else vals['low20']
        # 阻力：高于 prev_close 的最近一个
        above = [v for v in highs.values() if v > pc]
        resistance = min(above) if above else vals['high20']

        # 破位
        if pc < vals['low20']:
            push(d, S_ABANDON, 'prev_close 已跌破20日低点（支撑失效）')
            continue
        # 突破20日高点
        if pc > vals['high20']:
            push(d, S_WAIT, 'prev_close 已突破20日高点，无近端支撑，等回踩')
            continue

        # 支撑过远 -> 区间不可达，不给区间
        dist = pc / support - 1
        if dist > FAR_SUPPORT:
            push(d, S_WAIT, '支撑距现价 %.1f%% 超过 %.0f%%，区间不可达'
                 % (100 * dist, 100 * FAR_SUPPORT),
                 data_quality='ok', note='support=%.2f' % support)
            continue

        # 上方阻力空间不足 -> 无交易价值
        up = resistance / pc - 1
        if up < MIN_TARGET_ROOM:
            push(d, S_WAIT, '上方阻力空间仅 %.1f%% 不足 %.0f%%，无交易价值'
                 % (100 * up, 100 * MIN_TARGET_ROOM),
                 data_quality='ok', note='resistance=%.2f' % resistance)
            continue

        # 区间定义（不高于昨收，保证内部一致性）
        bz_low = support * (1 - BZ_TOL_LOW)                    # support*0.995
        bz_high = min(support * (1 + BZ_TOL_HIGH), pc)         # min(support*1.02, prev_close)
        pref = min(max(support * (1 + BZ_PREF), bz_low), bz_high)   # 夹在区间内
        chase = bz_high * (1 + CHASE_OVER)                     # 区间上沿再放宽 CHASE_OVER
        risk = support * (1 - RISK_TOL)
        t_low = resistance * (1 - T_TOL)
        t_high = resistance

        note = 'support=%.2f resistance=%.2f dist=%.1f%% up=%.1f%%' % (
            support, resistance, 100 * dist, 100 * up)

        push(d, S_BUY, '支撑附近，区间已生成',
             bz_low=bz_low, bz_high=bz_high, pref=pref, chase=chase,
             risk=risk, tz_low=t_low, tz_high=t_high,
             data_quality='ok', note=note)

    p, df = save_model_output('M2_sr', rows)
    print('  状态分布: %s' % stat)
    print('  输出: %s (%d 行)' % (p, len(df)))
    print('\n  样例（前 3 条 buy_zone）:')
    for _, x in df[df['model_state'] == S_BUY].head(3).iterrows():
        print('    %s 区间[%.2f, %.2f] 优先%.2f 追价%.2f 失效%.2f 目标[%.2f, %.2f]  %s'
              % (x['stock_code'], x['buy_zone_low'], x['buy_zone_high'],
                 x['preferred_entry'], x['max_chase_price'],
                 x['risk_invalid_price'], x['target_zone_low'],
                 x['target_zone_high'], x['note']))
    return df


if __name__ == '__main__':
    run()


