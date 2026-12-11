# -*- coding: utf-8 -*-
r"""phase2e 阶段5：买入区间 × 退出策略研究

步骤：
  1. 固定各模型在阶段3/4 已产生的入场信号与模拟成交价（不改买入条件）
  2. 对每个入场应用 9 类退出策略
  3. 两层比较：
     A. 各模型自身方式（M1/M2 盘前, M3/M4/M5 盘中）
     B. 共同样本（同股票同日多模型都有信号）

T+1：
  * D0 买入后不能 D0 卖出
  * 所有退出从 D1 开始
  * D0 触及止盈/止损只记录观察，不视为成交

同一根日K内 high/low 先后未知 -> same_bar_order_unknown，按保守（先止损）处理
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
BT5 = os.path.join(BT, 'phase5')
os.makedirs(BT5, exist_ok=True)

FEES = dict(commission_rate=0.0001, commission_min=5.0,
            stamp_sell=0.001, transfer_rate=0.00001)


def fee_buy(a):
    return max(a * FEES['commission_rate'], FEES['commission_min']) + a * FEES['transfer_rate']


def fee_sell(a):
    return max(a * FEES['commission_rate'], FEES['commission_min']) + \
        a * FEES['transfer_rate'] + a * FEES['stamp_sell']


def net_ret(gross):
    if gross is None:
        return None
    return (1 + gross) * (1 - fee_buy(1.0)) * (1 - fee_sell(1.0)) - 1


def limit_ratio_of(code, is_st=False):
    c = str(code).zfill(6)
    if is_st:
        return 0.05
    if c.startswith(('300', '301', '688')):
        return 0.20
    if c.startswith(('8', '4')):
        return 0.30
    return 0.10


# ============ 退出策略定义（先验参数，冻结） ============
EXIT_PARAMS = dict(
    tp3_sl2=dict(tp=0.03, sl=0.02),
    atr_tp_sl=dict(k_tp=1.0, k_sl=0.7),
    trailing=dict(trail=0.03),
    resistance=dict(),
    vwap_revert=dict(),
    trend_fail=dict(ma=5),
    time_d1=dict(),
    time_d3=dict(),
    time_d5=dict(),
)
EXIT_NAMES = list(EXIT_PARAMS.keys())


def load_entries():
    """固定各模型入场（阶段3/4 成果）"""
    rows = []
    # M1 / M2：阶段3 用 pref 情景作为规范入场
    for model, fn in (('M1_atr', 'phase2e_bt_trades_M1_atr.csv'),
                      ('M2_sr', 'phase2e_bt_trades_M2_sr.csv')):
        p = os.path.join(BT, fn)
        if not os.path.exists(p):
            continue
        df = pd.read_csv(p, encoding='utf-8-sig', dtype={
            'message_id': str, 'stock_code': str, 'target_trade_date': str})
        df = df[df.get('zone_generated') == True] if 'zone_generated' in df.columns else df
        for _, r in df.iterrows():
            if r.get('fill_state_pref') != 'simulated_fill_candidate':
                continue
            fp = r.get('fill_px_pref')
            if pd.isna(fp):
                continue
            rows.append(dict(
                model=model, message_id=r['message_id'],
                stock_code=str(r['stock_code']).zfill(6),
                stock_name=r.get('stock_name'),
                target_trade_date=str(r['target_trade_date']).replace('-', ''),
                signal_time=str(r.get('fill_time_pref')),
                entry_time=str(r.get('touch_time_pref')),
                fill_px=float(fp),
                entry_stage='stage3_pref',
                pattern=r.get('pattern', ''),
                data_quality_2026h2=r.get('data_quality_2026h2', ''),
            ))
    # M3 / M4 / M5：阶段4 股票+日级
    for model, fn in (('M3_vwap', 'phase2e_bt4_stockday_M3_vwap.csv'),
                      ('M4_pullback', 'phase2e_bt4_stockday_M4_pullback.csv'),
                      ('M5_breakout', 'phase2e_bt4_stockday_M5_breakout.csv')):
        p = os.path.join(BT, fn)
        if not os.path.exists(p):
            continue
        df = pd.read_csv(p, encoding='utf-8-sig', dtype={
            'message_id': str, 'stock_code': str, 'target_trade_date': str})
        df = df[df['fill_state'] == 'simulated_fill_candidate']
        for _, r in df.iterrows():
            fp = r.get('fill_px')
            if pd.isna(fp):
                continue
            rows.append(dict(
                model=model, message_id=r.get('message_id', ''),
                stock_code=str(r['stock_code']).zfill(6),
                stock_name=r.get('stock_name'),
                target_trade_date=str(r['target_trade_date']).replace('-', ''),
                signal_time=str(r.get('fill_time')),
                entry_time=str(r.get('first_signal_time')),
                fill_px=float(fp),
                entry_stage='stage4_signal',
                pattern=r.get('pattern', ''),
                data_quality_2026h2=r.get('data_quality_2026h2', ''),
            ))
    return pd.DataFrame(rows)


def main():
    print('=' * 84)
    print('阶段5：买入区间 × 退出策略研究')
    print('=' * 84)

    d = pd.read_parquet(os.path.join(OUT, 'daily_cache.parquet'))
    d['date'] = d['date'].astype(str)
    by_code = {c: g.sort_values('date').reset_index(drop=True)
               for c, g in d.groupby('code')}
    cal = sorted(d['date'].unique())
    cal_idx = {x: i for i, x in enumerate(cal)}

    # 特征（ATR / high20）
    pf = pd.read_csv(os.path.join(OUT, 'phase2e_model_features.csv'),
                     encoding='utf-8-sig', dtype={
                         'message_id': str, 'stock_code': str,
                         'target_trade_date': str})
    pf['target_trade_date'] = pf['target_trade_date'].str.replace('-', '')
    feat = {}
    for _, r in pf.iterrows():
        feat[(r['message_id'], str(r['stock_code']).zfill(6),
              r['target_trade_date'])] = r

    ent = load_entries()
    print('  入场样本: %d' % len(ent))
    for m, g in ent.groupby('model'):
        print('    %-12s %d' % (m, len(g)))

    # 为每个入场补 ATR / high20 / prev_close（从特征表匹配）
    atr_vals, hi20_vals = [], []
    for _, r in ent.iterrows():
        f = feat.get((r['message_id'], r['stock_code'], r['target_trade_date']))
        if f is None:
            # 用 (code, date) 回退
            cand = pf[(pf['stock_code'].astype(str).str.zfill(6) == r['stock_code']) &
                      (pf['target_trade_date'] == r['target_trade_date'])]
            f = cand.iloc[0] if len(cand) else None
        if f is not None:
            atr_vals.append(pd.to_numeric(f['atr14'], errors='coerce'))
            hi20_vals.append(pd.to_numeric(f['high20'], errors='coerce'))
        else:
            atr_vals.append(np.nan)
            hi20_vals.append(np.nan)
    ent['atr14'] = atr_vals
    ent['high20'] = hi20_vals
    print('  ATR 匹配: %d / %d' % (ent['atr14'].notna().sum(), len(ent)))

    # ---------- 逐入场 × 逐退出策略 ----------
    print('\n  模拟退出…')
    recs = []
    n = 0
    for _, r in ent.iterrows():
        n += 1
        if n % 100 == 0:
            print('    进度 %d/%d' % (n, len(ent)), flush=True)
        code = r['stock_code']
        d8 = r['target_trade_date']
        g = by_code.get(code)
        ti = cal_idx.get(d8)
        if g is None or ti is None:
            continue
        idx = {x: i for i, x in enumerate(g['date'])}
        # 收集 D0..D5
        days = {}
        for k in range(0, 6):
            j = ti + k
            if j >= len(cal):
                break
            dd = cal[j]
            ii = idx.get(dd)
            if ii is not None:
                days[k] = g.iloc[ii]
        if 1 not in days:
            continue

        fpx = r['fill_px']
        atr = r['atr14'] if pd.notna(r['atr14']) else None
        hi20 = r['high20'] if pd.notna(r['high20']) else None
        lr = limit_ratio_of(code)

        for ex in EXIT_NAMES:
            o = simulate_exit(days, fpx, atr, hi20, lr, ex, code, d8)
            if o is None:
                continue
            o.update(dict(
                model=r['model'], message_id=r['message_id'],
                stock_code=code, stock_name=r['stock_name'],
                target_trade_date=d8,
                signal_time=r['signal_time'], entry_time=r['entry_time'],
                fill_px=fpx, entry_stage=r['entry_stage'],
                pattern=r['pattern'],
                data_quality_2026h2=r['data_quality_2026h2'],
                atr14=atr, high20=hi20, exit_strategy=ex,
                params_json=str(EXIT_PARAMS[ex]),
            ))
            recs.append(o)

    ex_df = pd.DataFrame(recs)
    ex_df['year'] = ex_df['target_trade_date'].astype(str).str[:4]
    ex_df['month'] = ex_df['target_trade_date'].astype(str).str[:6]
    p = os.path.join(BT5, 'phase2e_bt5_trades.csv')
    ex_df.to_csv(p, index=False, encoding='utf-8-sig')
    print('\n  逐笔结果: %s (%d 行 × %d 列)' % (p, len(ex_df), len(ex_df.columns)))

    # ---------- A. 各模型自身方式 ----------
    print('\n' + '=' * 84)
    print('A. 各模型自身方式 × 退出策略')
    print('=' * 84)
    sa = summarize(ex_df)
    sa.to_csv(os.path.join(BT5, 'phase2e_bt5_summary_by_model_exit.csv'),
              index=False, encoding='utf-8-sig')
    for m, gm in sa.groupby('model'):
        print('\n【%s】' % m)
        print('  %-12s %5s %9s %9s %7s %9s %9s %8s' %
              ('退出', 'n', '均值', '中位', '胜率', '平均盈利', '平均亏损', '盈亏比'))
        for _, x in gm.iterrows():
            print('  %-12s %5d %+8.2f%% %+8.2f%% %6.1f%% %+8.2f%% %+8.2f%% %8s'
                  % (x['exit_strategy'], x['n'], 100 * x['mean'], 100 * x['median'],
                     100 * x['win'], 100 * x['avg_win'], 100 * x['avg_loss'],
                     ('%.2f' % x['pl_ratio']) if x['pl_ratio'] == x['pl_ratio'] else 'n/a'))

    # ---------- B. 共同样本 ----------
    print('\n' + '=' * 84)
    print('B. 共同样本（同股票+同日，多模型都有信号）')
    print('=' * 84)
    multi = ex_df.groupby(['stock_code', 'target_trade_date'])['model'].nunique()
    common = multi[multi >= 2].index
    print('  多模型共同样本: %d 个（股票×日）' % len(common))
    if len(common):
        cdf = pd.DataFrame(list(common), columns=['stock_code', 'target_trade_date'])
        sub = ex_df.merge(cdf, on=['stock_code', 'target_trade_date'])
        print('  覆盖记录: %d' % len(sub))
        sb = summarize(sub)
        sb.to_csv(os.path.join(BT5, 'phase2e_bt5_summary_common_sample.csv'),
                  index=False, encoding='utf-8-sig')
        print('\n  %-12s %5s %9s %9s %7s' %
              ('退出', 'n', '均值', '中位', '胜率'))
        for _, x in sb.groupby('exit_strategy').agg(
                n=('n', 'sum'), mean=('mean', 'mean'),
                median=('median', 'median'), win=('win', 'mean')).reset_index().iterrows():
            print('  %-12s %5d %+8.2f%% %+8.2f%% %6.1f%%'
                  % (x['exit_strategy'], x['n'], 100 * x['mean'],
                     100 * x['median'], 100 * x['win']))

    # ---------- 按形态 & 年份 ----------
    bp = summarize_by(ex_df, ['model', 'pattern'])
    bp.to_csv(os.path.join(BT5, 'phase2e_bt5_by_pattern.csv'),
              index=False, encoding='utf-8-sig')
    by = summarize_by(ex_df, ['model', 'year'])
    by.to_csv(os.path.join(BT5, 'phase2e_bt5_by_year.csv'),
              index=False, encoding='utf-8-sig')
    bd = by_day(ex_df)
    bd.to_csv(os.path.join(BT5, 'phase2e_bt5_by_day.csv'),
              index=False, encoding='utf-8-sig')
    print('\n  已输出: by_pattern / by_year / by_day')


def simulate_exit(days, fpx, atr, hi20, lr, strategy, code, d8):
    """从 D1 开始模拟退出（T+1）。返回 dict 或 None"""
    out = dict(exit_state='ok', exit_reason='', exit_day=None,
               exit_px=None, gross=None, hold_days=None,
               same_bar_order_unknown=False,
               limit_down_unverifiable=False, no_data=False)

    # 时间退出
    if strategy in ('time_d1', 'time_d3', 'time_d5'):
        k = int(strategy[-1])
        if k not in days:
            out['exit_state'] = 'no_data'
            out['no_data'] = True
            return out
        px = float(days[k]['close']) if k > 1 else float(days[1]['open'])
        reason = ('D%d收盘' % k) if k > 1 else 'D1开盘'
        out.update(exit_reason=reason, exit_day=k, exit_px=px,
                   gross=px / fpx - 1, hold_days=k)
        return out

    tp = sl = None
    if strategy == 'tp3_sl2':
        tp, sl = fpx * 1.03, fpx * 0.98
    elif strategy == 'atr_tp_sl':
        if atr is None or atr <= 0:
            out['exit_state'] = 'no_atr'
            return out
        tp, sl = fpx + 1.0 * atr, fpx - 0.7 * atr
    elif strategy == 'resistance':
        if hi20 is None or hi20 <= fpx:
            # 无有效阻力 -> 退化为 D5
            if 5 in days:
                out.update(exit_reason='无阻力位->D5', exit_day=5,
                           exit_px=float(days[5]['close']),
                           gross=float(days[5]['close']) / fpx - 1, hold_days=5)
                return out
            out['exit_state'] = 'no_data'
            return out
        tp = hi20
    elif strategy == 'trailing':
        peak = fpx
        for k in range(1, 6):
            if k not in days:
                break
            bar = days[k]
            hi, lo = float(bar['high']), float(bar['low'])
            # 同根内高峰与回撤先后未知：保守假设先回撤
            if lo <= peak * (1 - 0.03):
                px = peak * (1 - 0.03)
                out.update(exit_reason='移动止盈', exit_day=k, exit_px=px,
                           gross=px / fpx - 1, hold_days=k,
                           same_bar_order_unknown=True)
                return out
            peak = max(peak, hi)
        if 5 in days:
            out.update(exit_reason='移动止盈未触发->D5', exit_day=5,
                       exit_px=float(days[5]['close']),
                       gross=float(days[5]['close']) / fpx - 1, hold_days=5)
            return out
        out['exit_state'] = 'no_data'
        return out
    elif strategy == 'trend_fail':
        # 收盘跌破 MA5（用当日之前5日收盘均值）
        g = days
        closes = []
        base = None
        for k in range(1, 6):
            if k not in days:
                break
            if k == 1:
                # 需要 D0 及以前 4 日 + D1
                closes = []
            bar = days[k]
            closes.append(float(bar['close']))
            if len(closes) >= 2:
                ma = np.mean(closes)
                if float(bar['close']) < ma:
                    out.update(exit_reason='跌破短期均线', exit_day=k,
                               exit_px=float(bar['close']),
                               gross=float(bar['close']) / fpx - 1, hold_days=k)
                    return out
        if 5 in days:
            out.update(exit_reason='趋势未破->D5', exit_day=5,
                       exit_px=float(days[5]['close']),
                       gross=float(days[5]['close']) / fpx - 1, hold_days=5)
            return out
        out['exit_state'] = 'no_data'
        return out
    elif strategy == 'vwap_revert':
        # D1 起：日内价格回到 VWAP 之上（用 D1 分钟数据）
        for k in (1, 2, 3):
            if k not in days:
                break
            dd = days[k]['date']
            yr = load_year_stock(code, int(str(dd)[:4]))
            bars = yr.get(str(dd))
            if bars is None or not len(bars):
                continue
            bars = bars.sort_values('hour_min')
            vol = pd.to_numeric(bars['vol'], errors='coerce').astype(float) * \
                (100 if int(str(dd)[:4]) <= 2025 else 1)
            amt = pd.to_numeric(bars['amount'], errors='coerce').astype(float)
            cvol = vol.cumsum()
            camt = amt.cumsum()
            vwap = camt / cvol.replace(0, np.nan)
            px = pd.to_numeric(bars['close'], errors='coerce').astype(float)
            above = px >= vwap
            if above.any():
                i = int(np.argmax(above.values))
                sell_px = float(px.iloc[i])
                out.update(exit_reason='回到VWAP', exit_day=k, exit_px=sell_px,
                           gross=sell_px / fpx - 1, hold_days=k)
                return out
        if 3 in days:
            out.update(exit_reason='VWAP未回归->D3', exit_day=3,
                       exit_px=float(days[3]['close']),
                       gross=float(days[3]['close']) / fpx - 1, hold_days=3)
            return out
        out['exit_state'] = 'no_data'
        return out

    # ---- TP/SL 类（逐日判定，D1 起）----
    for k in range(1, 6):
        if k not in days:
            break
        bar = days[k]
        hi, lo, cl = float(bar['high']), float(bar['low']), float(bar['close'])
        hit_tp = tp is not None and hi >= tp
        hit_sl = sl is not None and lo <= sl
        if hit_tp and hit_sl:
            # 同根顺序未知 -> 保守按止损
            out.update(exit_reason='同根TP+SL(按SL)', exit_day=k,
                       exit_px=sl, gross=sl / fpx - 1, hold_days=k,
                       same_bar_order_unknown=True)
            return out
        if hit_tp:
            out.update(exit_reason='止盈', exit_day=k, exit_px=tp,
                       gross=tp / fpx - 1, hold_days=k)
            return out
        if hit_sl:
            out.update(exit_reason='止损', exit_day=k, exit_px=sl,
                       gross=sl / fpx - 1, hold_days=k)
            return out
    if 5 in days:
        out.update(exit_reason='到期D5', exit_day=5,
                   exit_px=float(days[5]['close']),
                   gross=float(days[5]['close']) / fpx - 1, hold_days=5)
        return out
    if 1 in days:
        out.update(exit_reason='仅D1可用', exit_day=1,
                   exit_px=float(days[1]['close']),
                   gross=float(days[1]['close']) / fpx - 1, hold_days=1)
        return out
    out['exit_state'] = 'no_data'
    return out


def summarize(df):
    rows = []
    if df is None or not len(df):
        return pd.DataFrame()
    for (m, ex), g in df.groupby(['model', 'exit_strategy']):
        r = g['gross'].astype(float).dropna()
        if not len(r):
            continue
        wins = r[r > 0]
        losses = r[r <= 0]
        rows.append(dict(
            model=m, exit_strategy=ex, n=len(r),
            n_stock=g['stock_code'].nunique(),
            n_day=g['target_trade_date'].nunique(),
            mean=float(r.mean()), median=float(r.median()),
            win=float((r > 0).mean()),
            p25=float(r.quantile(.25)), p75=float(r.quantile(.75)),
            avg_win=float(wins.mean()) if len(wins) else np.nan,
            avg_loss=float(losses.mean()) if len(losses) else np.nan,
            pl_ratio=float(wins.mean() / abs(losses.mean()))
            if (len(wins) and len(losses)) else np.nan,
            hold=float(g['hold_days'].astype(float).mean()),
            same_bar=int(g['same_bar_order_unknown'].fillna(False).sum()),
            net_mean=float(net_ret(r).mean()) if len(r) else np.nan,
        ))
    return pd.DataFrame(rows)


def summarize_by(df, keys):
    rows = []
    for k, g in df.groupby(keys):
        r = g['gross'].astype(float).dropna()
        if not len(r):
            continue
        d = dict(zip(keys, k if isinstance(k, tuple) else (k,)))
        d.update(dict(n=len(r), mean=float(r.mean()), median=float(r.median()),
                      win=float((r > 0).mean())))
        rows.append(d)
    return pd.DataFrame(rows)


def by_day(df):
    rows = []
    for (m, d8), g in df.groupby(['model', 'target_trade_date']):
        r = g['gross'].astype(float).dropna()
        if not len(r):
            continue
        rows.append(dict(model=m, target_trade_date=d8, n=len(r),
                         day_mean=float(r.mean())))
    return pd.DataFrame(rows)


if __name__ == '__main__':
    main()


