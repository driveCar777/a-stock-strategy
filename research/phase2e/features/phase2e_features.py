# -*- coding: utf-8 -*-
r"""phase2e 阶段1：特征构建

严格时间边界：
  盘前特征  data_cutoff = 目标交易日的前一交易日收盘（T-1）
            只用 date <= T-1 的日线，绝不使用 T 日任何数据
  盘中特征  data_cutoff = 预测时点 T
            只用 hour_min < T 的已完成分钟K线
            （按示例：09:35 只用 09:30..09:34）

输出：
  outputs/phase2e_model_features.csv    盘前特征（每交易一行）
  outputs/phase2e_intraday_features.csv 盘中特征（每交易×每时点一行）
"""
import os
import sys
import datetime

WS = r'D:\DeepseekHarness\股票分析投资'
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, '.pylibs'))
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
sys.path.insert(0, os.path.join(WS, 'research', 'phase2d'))
import pandas as pd
import numpy as np

from phase2d_02_execution_delay import load_year_stock  # 复用已审计的分钟读取

LEDGER = os.path.join(WS, 'research', 'phase2d', 'history_ledger')
OUT = os.path.join(WS, 'research', 'phase2e', 'outputs')
os.makedirs(OUT, exist_ok=True)
DAILY = os.path.join(OUT, 'daily_cache.parquet')

INTRADAY_TIMES = ['09:35', '09:40', '09:45', '10:00']

FEATURE_VERSION = 'phase2e-v1'
BUILD_TIME = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')


# ============ 工具 ============
def sec_of(hm):
    h, m = hm.split(':')
    return int(h) * 3600 + int(m) * 60


def calc_atr(g, n):
    """真实波幅均值（基于 T-1 及以前）

    TR = max(high-low, |high-prev_close|, |low-prev_close|)
    ATR = mean(TR)，使用前 n 天
    """
    if len(g) < n + 1:
        return None
    seg = g.iloc[-(n + 1):]
    trs = []
    for i in range(1, len(seg)):
        h = seg.iloc[i]['high']
        l = seg.iloc[i]['low']
        pc = seg.iloc[i - 1]['close']
        if None in (h, l, pc):
            continue
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
    if not trs:
        return None
    return float(np.mean(trs))


def calc_hv(g, n):
    """历史波动率：最近 n 日收益标准差（基于收盘价）"""
    if len(g) < n + 1:
        return None
    seg = g.iloc[-(n + 1):]['close'].astype(float)
    rets = seg.pct_change().dropna()
    if len(rets) < 2:
        return None
    return float(rets.std())


def is_true(v):
    s = str(v).strip()
    return s in ('是', '1', 'True', 'true', 'TRUE')


def main():
    print('=' * 80)
    print('阶段1：特征构建')
    print('=' * 80)

    m = pd.read_csv(os.path.join(LEDGER, 'recommendation_market_mapping.csv'),
                    encoding='utf-8-sig', dtype=str)
    prim = m[(m['is_primary_trade'] == 'True') &
             (m['mapping_status'] == 'ok')].copy()
    prim['target_trade_date'] = prim['target_trade_date'].str.replace('-', '')
    print('  交易样本: %d' % len(prim))

    d = pd.read_parquet(DAILY)
    d['date'] = d['date'].astype(str)
    print('  日线缓存: %d 行 / %d 只 / %s~%s'
          % (len(d), d['code'].nunique(), d['date'].min(), d['date'].max()))

    # 交易日历（日线实际日期）
    cal = sorted(d['date'].unique())
    cal_idx = {x: i for i, x in enumerate(cal)}

    by_code = {c: g.sort_values('date').reset_index(drop=True)
               for c, g in d.groupby('code')}

    rows = []
    intra_rows = []
    skip = []

    for n, (_, r) in enumerate(prim.iterrows(), 1):
        code = r['stock_code']
        d8 = r['target_trade_date']
        if d8 not in cal_idx:
            skip.append((code, d8, 'target_not_in_daily'))
            continue
        ti = cal_idx[d8]
        if ti < 21:
            skip.append((code, d8, 'insufficient_history'))
            continue
        prev_date = cal[ti - 1]

        g = by_code.get(code)
        if g is None:
            skip.append((code, d8, 'no_daily'))
            continue
        # 严格：只用 <= prev_date
        g_hist = g[g['date'] <= prev_date]
        if len(g_hist) < 21:
            skip.append((code, d8, 'hist_too_short'))
            continue

        last = g_hist.iloc[-1]
        prev_close = last['close']
        if prev_close is None or prev_close <= 0:
            skip.append((code, d8, 'bad_prev_close'))
            continue

        rr = dict(
            message_id=r['message_id'],
            stock_code=code,
            stock_name=r['stock_name'],
            target_trade_date=d8,
            pattern=r['pattern'] if r['pattern'] != 'nan' else '',
            message_type=r['message_type'],
            message_hms=r['message_hms'],
            prediction_time='%s 09:28:00' % d8.replace(d8[:4], d8[:4] + '-').replace(
                d8[4:6] + '-' + d8[6:], d8[4:6] + '-' + d8[6:]) if False else '%s 09:28:00' % (
                '%s-%s-%s' % (d8[:4], d8[4:6], d8[6:])),
            data_cutoff_date='%s-%s-%s' % (prev_date[:4], prev_date[4:6], prev_date[6:]),
            data_cutoff_kind='T-1_close',
            feature_version=FEATURE_VERSION,
            build_time=BUILD_TIME,
        )

        # ---------- 基础 ----------
        rr['prev_close'] = prev_close
        rr['prev_pct'] = last['pct']
        rr['prev_amp'] = last['amp']
        rr['prev_turnover'] = last['turnover']
        rr['prev_vol_ratio'] = last['vol_ratio']
        rr['is_st'] = is_true(last['is_st'])
        rr['industry'] = last['industry']
        rr['float_mv_yi'] = (last['float_mv'] / 1e8) if last['float_mv'] else None

        # ---------- ATR ----------
        for win in (5, 10, 14, 20):
            a = calc_atr(g_hist, win)
            rr['atr%d' % win] = a
            rr['atr%d_pct' % win] = (a / prev_close) if a else None

        # ---------- 历史波动率 ----------
        for win in (5, 10, 20):
            rr['hv%d' % win] = calc_hv(g_hist, win)

        # ---------- 支撑阻力（T-1 及以前）----------
        for win in (5, 10, 20):
            seg = g_hist.iloc[-win:]
            rr['high%d' % win] = float(seg['high'].max())
            rr['low%d' % win] = float(seg['low'].min())
        rr['dist_to_high20'] = prev_close / rr['high20'] - 1 if rr['high20'] else None
        rr['dist_to_low20'] = prev_close / rr['low20'] - 1 if rr['low20'] else None
        rr['dist_to_high10'] = prev_close / rr['high10'] - 1 if rr['high10'] else None
        rr['dist_to_high5'] = prev_close / rr['high5'] - 1 if rr['high5'] else None

        # 平台区间（前 20 日高低点构成的区间宽度）
        if rr['high20'] and rr['low20']:
            rr['range20_pct'] = rr['high20'] / rr['low20'] - 1 if rr['low20'] else None
        else:
            rr['range20_pct'] = None

        # ---------- 均线 ----------
        cl = g_hist['close'].astype(float)
        rr['ma5'] = float(cl.iloc[-5:].mean())
        rr['ma10'] = float(cl.iloc[-10:].mean())
        rr['ma20'] = float(cl.iloc[-20:].mean())
        rr['ma5_ma20'] = rr['ma5'] / rr['ma20'] - 1 if rr['ma20'] else None
        rr['close_ma20'] = prev_close / rr['ma20'] - 1 if rr['ma20'] else None

        # ---------- 涨停统计 ----------
        for win in (5, 10, 20):
            seg = g_hist.iloc[-win:]
            rr['limit_up_cnt%d' % win] = int(sum(is_true(x) for x in seg['is_limit_up']))

        # ---------- 近 N 日涨幅 ----------
        rr['pct3'] = last['pct3']
        rr['pct6'] = last['pct6']
        rr['pct10'] = last['pct10']
        rr['pct25'] = last['pct25']

        # ---------- 流动性 ----------
        rr['amount_avg5'] = float(g_hist.iloc[-5:]['amount'].astype(float).mean())
        rr['amount_avg20'] = float(g_hist.iloc[-20:]['amount'].astype(float).mean())
        rr['turnover_avg5'] = float(g_hist.iloc[-5:]['turnover'].astype(float).mean())

        # ---------- 日内特征 ----------
        year = int(d8[:4])
        yr = load_year_stock(code, year)
        bars_day = yr.get(d8)
        if bars_day is None or len(bars_day) == 0:
            rr['has_minute'] = False
            rows.append(rr)
            continue
        rr['has_minute'] = True
        bars_day = bars_day.copy()
        bars_day['hm'] = bars_day['hour_min'].astype(str)
        bars_day['sec'] = bars_day['hm'].apply(sec_of)
        first = bars_day.iloc[0]
        rr['open_930'] = float(first['open'])
        rr['open_gap'] = rr['open_930'] / prev_close - 1

        for T in INTRADAY_TIMES:
            Tsec = sec_of(T)
            av = bars_day[bars_day['sec'] < Tsec]
            if len(av) == 0:
                intra_rows.append(dict(
                    message_id=r['message_id'], stock_code=code,
                    target_trade_date=d8, predict_time=T,
                    data_cutoff_time=T, bars_used=0, state='no_bars'))
                continue
            cum_vol_raw = float(av['vol'].astype(float).sum())
            cum_amt = float(av['amount'].astype(float).sum())   # 元
            # 成交量单位不一致（已审计确认）：
            #   2025 及以前（仓库年度包 CSV）= 手（1手=100股）
            #   2026（生产 parquet）        = 股
            cum_vol = cum_vol_raw * 100 if year <= 2025 else cum_vol_raw
            vwap = (cum_amt / cum_vol) if cum_vol > 0 else None
            last_px = float(av.iloc[-1]['close'])
            hi = float(av['high'].astype(float).max())
            lo = float(av['low'].astype(float).min())
            intra_rows.append(dict(
                message_id=r['message_id'], stock_code=code,
                target_trade_date=d8, predict_time=T,
                data_cutoff_time=T,
                bars_used=len(av),
                last_bar=av.iloc[-1]['hm'],
                state='ok',
                last_price=last_px,
                day_high_so_far=hi,
                day_low_so_far=lo,
                cum_vol=cum_vol,
                vol_unit=('手' if year <= 2025 else '股'),
                cum_amount=cum_amt,
                vwap=vwap,
                dev_from_vwap=(last_px / vwap - 1) if vwap else None,
                ret_from_open=(last_px / rr['open_930'] - 1) if rr['open_930'] else None,
                pos_in_range=((last_px - lo) / (hi - lo)) if hi > lo else None,
                gap_from_prev=(rr['open_930'] / prev_close - 1),
            ))
        rows.append(rr)
        if n % 100 == 0:
            print('  进度 %d/%d' % (n, len(prim)), flush=True)

    fdf = pd.DataFrame(rows)
    idf = pd.DataFrame(intra_rows)

    p1 = os.path.join(OUT, 'phase2e_model_features.csv')
    p2 = os.path.join(OUT, 'phase2e_intraday_features.csv')
    fdf.to_csv(p1, index=False, encoding='utf-8-sig')
    idf.to_csv(p2, index=False, encoding='utf-8-sig')

    print('\n  盘前特征: %d 行 × %d 列 -> %s' % (len(fdf), len(fdf.columns), p1))
    print('  盘中特征: %d 行 × %d 列 -> %s' % (len(idf), len(idf.columns), p2))
    if skip:
        print('\n  跳过 %d 条:' % len(skip))
        from collections import Counter
        for k, v in Counter(x[2] for x in skip).items():
            print('    %-24s %d' % (k, v))


if __name__ == '__main__':
    main()
