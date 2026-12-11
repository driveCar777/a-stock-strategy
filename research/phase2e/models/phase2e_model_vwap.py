# -*- coding: utf-8 -*-
r"""盘中模型 3：VWAP 均值回归

适用：盘中任一时点（09:35/09:40/09:45/10:00）
数据：只用 predict_time 之前已完成的分钟K线（last_bar < predict_time）

计算公式（参数为先验默认值，冻结）：
  vwap    = cum_amount / cum_vol   （cum_vol 已统一为「股」，见阶段1审计）
  dev     = last_price / vwap - 1
  recover = last_price / day_low_so_far - 1   （从日内低点回升幅度）

  buy_zone_low  = last_price * (1 - BZ_LOW)
  buy_zone_high = min(last_price * (1 + BZ_HIGH), vwap)   # 不高于VWAP
  preferred     = last_price
  max_chase     = vwap                                     # 不追到VWAP之上
  risk_invalid  = day_low_so_far * (1 - RISK_TOL)
  target_low    = vwap * (1 - T_TOL)
  target_high   = vwap * (1 + T_UP)

状态：
  buy_zone           偏离VWAP达阈值 且 已从日内低点回升（确认）
  wait               偏离不足 / 仍在下跌未确认
  abandon            偏离过深（弱势）
  insufficient_data  字段缺失或 bars_used 不足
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

MODEL_NAME = 'M3_vwap_reversion'

# ---- 先验参数（冻结）----
DEV_TRIGGER = 0.015     # 价格低于VWAP 1.5% 触发关注
DEV_ABANDON = 0.030     # 低于VWAP 3% 视为过弱，放弃
RECOVER_MIN = 0.005     # 从日内低点回升 >= 0.5% 作为确认
MIN_BARS = 3            # 至少 3 根已完成K线才有意义
MAX_ABOVE_PREV = 0.050  # 现价相对昨收涨幅上限（先验风险保护）
BZ_LOW = 0.005
BZ_HIGH = 0.005
RISK_TOL = 0.020
T_TOL = 0.005
T_UP = 0.020

PARAMS = dict(dev_trigger=DEV_TRIGGER, dev_abandon=DEV_ABANDON,
              recover_min=RECOVER_MIN, min_bars=MIN_BARS,
              bz_low=BZ_LOW, bz_high=BZ_HIGH, risk_tol=RISK_TOL,
              t_tol=T_TOL, t_up=T_UP, vwap='cum_amount/cum_vol(股)')


def run():
    print('=' * 78)
    print('盘中模型 3：VWAP 均值回归')
    print('=' * 78)
    it = load_intraday_features()
    pm = load_premarket_features()
    key = ['message_id', 'stock_code', 'target_trade_date']
    df = it.merge(pm[key + ['stock_name', 'prev_close']],
                  on=key, how='left', suffixes=('', '_pm'))
    print('  输入: %d 行（%d 交易 × %d 时点）'
          % (len(df), df[key].drop_duplicates().shape[0],
             df['predict_time'].nunique()))

    for c in ('vwap', 'last_price', 'day_low_so_far', 'day_high_so_far',
              'dev_from_vwap', 'bars_used', 'prev_close'):
        if c in df.columns:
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
        d = r.to_dict()
        if r.get('state') != 'ok' or pd.isna(r['bars_used']) or r['bars_used'] < MIN_BARS:
            push(r, S_NODATA, '已完成K线不足 %d 根' % MIN_BARS,
                 data_quality='insufficient_bars')
            continue
        if pd.isna(r['vwap']) or pd.isna(r['last_price']) or r['vwap'] <= 0:
            push(r, S_NODATA, '缺 vwap/last_price', data_quality='missing_vwap')
            continue
        if pd.isna(r['day_low_so_far']) or r['day_low_so_far'] <= 0:
            push(r, S_NODATA, '缺 day_low_so_far', data_quality='missing_low')
            continue

        vwap = r['vwap']
        px = r['last_price']
        low = r['day_low_so_far']
        dev = px / vwap - 1
        recover = px / low - 1

        # 价格在 VWAP 之上 -> 不是均值回归场景
        if dev > 0:
            push(r, S_WAIT, '价格高于VWAP（%.2f%%），非回归场景' % (100 * dev),
                 data_quality='ok', note='dev=%.3f' % dev)
            continue
        # 过弱
        if dev <= -DEV_ABANDON:
            push(r, S_ABANDON, '低于VWAP %.2f%% 超过 %.1f%%（弱势）'
                 % (-100 * dev, 100 * DEV_ABANDON),
                 data_quality='ok', note='dev=%.3f' % dev)
            continue
        # 未达触发阈值
        if dev > -DEV_TRIGGER:
            push(r, S_WAIT, '偏离仅 %.2f%%，未达触发 %.1f%%'
                 % (-100 * dev, 100 * DEV_TRIGGER),
                 data_quality='ok', note='dev=%.3f' % dev)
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

        # 已触发，但未见回升确认
        if recover < RECOVER_MIN:
            push(r, S_WAIT, '已偏离 %.2f%% 但仍贴近日内低点（回升仅 %.2f%%）'
                 % (-100 * dev, 100 * recover),
                 data_quality='ok', note='dev=%.3f recover=%.4f' % (dev, recover))
            continue

        bz_low = px * (1 - BZ_LOW)
        bz_high = min(px * (1 + BZ_HIGH), vwap)
        risk = low * (1 - RISK_TOL)
        t_low = vwap * (1 - T_TOL)
        t_high = vwap * (1 + T_UP)

        push(r, S_BUY, '偏离VWAP %.2f%%，自低点回升 %.2f%%'
             % (-100 * dev, 100 * recover),
             bz_low=bz_low, bz_high=bz_high, pref=px, chase=vwap,
             risk=risk, tz_low=t_low, tz_high=t_high,
             data_quality='ok',
             note='dev=%.3f recover=%.4f vwap=%.3f' % (dev, recover, vwap))

    p, out = save_model_output('M3_vwap', rows)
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
