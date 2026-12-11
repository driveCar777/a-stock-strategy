# -*- coding: utf-8 -*-
r"""盘前模型 1：ATR 波动区间

适用：09:28 收到推荐，尚未开盘
数据：仅 T-1 及以前（data_cutoff = T-1 收盘）

计算公式（参数为先验默认值，锁定不做历史优化）：
  atr      = ATR(14)，基于 T-1 及以前
  anchor   = prev_close
  buy_zone_low   = anchor - K_LOW  * atr
  buy_zone_high  = anchor - K_HIGH * atr
  preferred      = anchor - K_PREF * atr
  max_chase      = anchor + K_CHASE * atr
  risk_invalid   = anchor - K_RISK * atr
  target_low     = anchor + K_T1 * atr
  target_high    = anchor + K_T2 * atr

状态：
  buy_zone           区间已生成（等待盘中价格进入验证）
  abandon            ATR 过大（波动超出可交易范围）或数据不足
  insufficient_data  缺 ATR / prev_close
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
    S_BUY, S_ABANDON, S_NODATA)

MODEL_NAME = 'M1_ATR_volatility'

# ---- 先验参数（冻结，不随历史收益调整）----
K_LOW = 0.75      # 买入区间下沿 = anchor - 0.75*ATR
K_HIGH = 0.25     # 买入区间上沿 = anchor - 0.25*ATR
K_PREF = 0.50     # 优先买价     = anchor - 0.50*ATR
K_CHASE = 0.30    # 最高追价     = anchor + 0.30*ATR
K_RISK = 1.50     # 风险失效     = anchor - 1.50*ATR
K_T1 = 0.50       # 止盈下沿     = anchor + 0.50*ATR
K_T2 = 1.00       # 止盈上沿     = anchor + 1.00*ATR
ATR_PCT_ABANDON = 0.15   # ATR% > 15% 视为波动过大，放弃

PARAMS = dict(atr_window=14, K_LOW=K_LOW, K_HIGH=K_HIGH, K_PREF=K_PREF,
              K_CHASE=K_CHASE, K_RISK=K_RISK, K_T1=K_T1, K_T2=K_T2,
              atr_pct_abandon=ATR_PCT_ABANDON)


def run():
    print('=' * 78)
    print('盘前模型 1：ATR 波动区间')
    print('=' * 78)
    f = load_premarket_features()
    print('  输入样本: %d' % len(f))

    for c in ('prev_close', 'atr14', 'atr14_pct'):
        f[c] = pd.to_numeric(f[c], errors='coerce')

    rows = []
    stat = {}
    for _, r in f.iterrows():
        d = r.to_dict()
        pc = r['prev_close']
        atr = r['atr14']
        atr_pct = r['atr14_pct']

        # 数据不足
        if pd.isna(pc) or pd.isna(atr) or pd.isna(atr_pct) or atr <= 0:
            rows.append(make_row(MODEL_NAME, d, S_NODATA,
                                 '缺 prev_close/atr14',
                                 data_quality='missing_atr',
                                 predict_time=r['prediction_time'],
                                 cutoff=r['data_cutoff_date'],
                                 cutoff_kind='T-1_close',
                                 params=PARAMS))
            stat[S_NODATA] = stat.get(S_NODATA, 0) + 1
            continue

        # 波动过大 -> 放弃
        if atr_pct > ATR_PCT_ABANDON:
            rows.append(make_row(MODEL_NAME, d, S_ABANDON,
                                 'ATR%%=%.1f%% 超过上限 %.0f%%'
                                 % (100 * atr_pct, 100 * ATR_PCT_ABANDON),
                                 data_quality='ok',
                                 predict_time=r['prediction_time'],
                                 cutoff=r['data_cutoff_date'],
                                 cutoff_kind='T-1_close',
                                 params=PARAMS))
            stat[S_ABANDON] = stat.get(S_ABANDON, 0) + 1
            continue

        bz_low = pc - K_LOW * atr
        bz_high = pc - K_HIGH * atr
        pref = pc - K_PREF * atr
        chase = pc + K_CHASE * atr
        risk = pc - K_RISK * atr
        t1 = pc + K_T1 * atr
        t2 = pc + K_T2 * atr

        note = 'anchored on prev_close, ATR%.1f%%' % (100 * atr_pct)
        rows.append(make_row(MODEL_NAME, d, S_BUY, '区间已生成，等待盘中验证',
                             bz_low=bz_low, bz_high=bz_high, pref=pref,
                             chase=chase, risk=risk, tz_low=t1, tz_high=t2,
                             params=PARAMS, data_quality='ok', note=note,
                             predict_time=r['prediction_time'],
                             cutoff=r['data_cutoff_date'],
                             cutoff_kind='T-1_close'))
        stat[S_BUY] = stat.get(S_BUY, 0) + 1

    p, df = save_model_output('M1_atr', rows)
    print('  状态分布: %s' % stat)
    print('  输出: %s (%d 行)' % (p, len(df)))
    # 样例
    print('\n  样例（前 3 条 buy_zone）:')
    s = df[df['model_state'] == S_BUY].head(3)
    for _, x in s.iterrows():
        print('    %s %s 区间[%.2f, %.2f] 优先%.2f 追价%.2f 失效%.2f 目标[%.2f, %.2f]'
              % (x['stock_code'], x['target_trade_date'],
                 x['buy_zone_low'], x['buy_zone_high'], x['preferred_entry'],
                 x['max_chase_price'], x['risk_invalid_price'],
                 x['target_zone_low'], x['target_zone_high']))
    return df


if __name__ == '__main__':
    run()
