# -*- coding: utf-8 -*-
r"""P1 专项复核：386 次涨停买入拒单 + 67 次跌停卖出阻塞

核心问题：
  v2 用「当日收盘价是否在涨停价」判断订单能否成交
  -> 这是未来函数：当天后来涨停 != 早些时候买不到

正确做法：
  1. 按订单实际时间（分钟K线）判断当时是否封在涨停/跌停
  2. 一字涨停/跌停（开=高=低=收=限价）才可确认无法成交
  3. 收盘涨停但盘中曾低于涨停 -> 可能可以买
  4. 缺盘口/逐笔 -> 标记「无法验证成交」，不直接判定必然失败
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
BT5 = os.path.join(WS, 'research', 'phase2e', 'backtest', 'phase5')
ACC = os.path.join(WS, 'research', 'account_sim')


def limit_ratio(code, is_st):
    c = str(code).zfill(6)
    if is_st:
        return 0.05
    if c.startswith(('300', '301', '688')):
        return 0.20
    if c.startswith(('8', '4')):
        return 0.30
    return 0.10


def sec_of(hm):
    h, m = str(hm).split(':')
    return int(h) * 3600 + int(m) * 60


def main():
    print('=' * 84)
    print('P1 专项复核：涨停买入拒单 / 跌停卖出阻塞')
    print('=' * 84)

    # 日线
    d = pd.read_parquet(os.path.join(OUT, 'daily_cache.parquet'))
    d['date'] = d['date'].astype(str)
    bar = {(r['code'], r['date']): r for _, r in d.iterrows()}
    code_range = {}
    for c, g in d.groupby('code'):
        ds = g['date'].astype(str)
        code_range[c] = (ds.min(), ds.max())
    cal = sorted(d['date'].unique())
    cal_idx = {x: i for i, x in enumerate(cal)}

    # 信号（含订单时间）
    sig = pd.read_csv(os.path.join(BT5, 'phase2e_bt5_trades.csv'),
                      encoding='utf-8-sig', dtype={
                          'stock_code': str, 'target_trade_date': str,
                          'signal_time': str})
    sig = sig[sig['exit_state'] == 'ok'].copy()
    for c in ('fill_px', 'exit_px', 'exit_day'):
        sig[c] = pd.to_numeric(sig[c], errors='coerce')
    sig = sig.dropna(subset=['fill_px', 'exit_px', 'exit_day'])

    # ---------- 买入侧：找出 v2 会拒的涨停单 ----------
    print('\n[1] 买入侧：v2 判定「收盘涨停」而被拒的订单')
    cache = {}
    buy_orders = []
    seen = set()
    for _, r in sig.iterrows():
        code = str(r['stock_code']).zfill(6)
        d8 = str(r['target_trade_date'])
        price = float(r['fill_px'])
        key = (code, d8, round(price, 3))
        if key in seen:
            continue
        seen.add(key)
        b = bar.get((code, d8))
        if b is None:
            continue
        pc = b['prev_close']
        if pc is None or pd.isna(pc) or pc <= 0:
            continue
        is_st = str(b.get('is_st', '')).strip() == '是'
        lr = limit_ratio(code, is_st)
        up = round(float(pc) * (1 + lr) + 1e-9, 2)
        if float(b['close']) < up - 0.01:
            continue   # 收盘不在涨停
        # 记录该订单的分类
        o = dict(code=code, date=d8, model=r['model'],
                 exit_strategy=r['exit_strategy'],
                 order_price=price, limit_up=up,
                 prev_close=float(pc),
                 d_open=float(b['open']), d_high=float(b['high']),
                 d_low=float(b['low']), d_close=float(b['close']),
                 order_time=str(r.get('signal_time', '')))
        # 一字涨停？
        o['sealed_all_day'] = bool(
            abs(o['d_open'] - up) < 0.011 and abs(o['d_high'] - up) < 0.011
            and abs(o['d_low'] - up) < 0.011 and abs(o['d_close'] - up) < 0.011)
        # 当日最低是否低于涨停价（说明盘中曾可买）
        o['traded_below_limit'] = bool(o['d_low'] < up - 0.01)
        o['gap_from_limit'] = o['d_low'] / up - 1
        # 订单时刻分钟K线
        try:
            yr = load_year_stock(code, int(d8[:4]))
            bars = yr.get(d8)
        except Exception:
            bars = None
        ot = o['order_time']
        if bars is not None and len(bars) and ot and ot != 'nan':
            bars = bars.copy()
            bars['hm'] = bars['hour_min'].astype(str)
            mb = bars[bars['hm'] == ot]
            if len(mb):
                m = mb.iloc[0]
                o['min_bar'] = ot
                o['min_open'] = float(m['open'])
                o['min_high'] = float(m['high'])
                o['min_low'] = float(m['low'])
                o['min_close'] = float(m['close'])
                o['at_limit_at_order'] = bool(
                    abs(o['min_open'] - up) < 0.011
                    and abs(o['min_low'] - up) < 0.011)
            else:
                o['at_limit_at_order'] = None
        else:
            o['at_limit_at_order'] = None
        buy_orders.append(o)

    bo = pd.DataFrame(buy_orders)
    print('  收盘涨停的买入订单: %d 笔（v2 全部拒单）' % len(bo))
    if len(bo):
        n_sealed = int(bo['sealed_all_day'].sum())
        n_below = int(bo['traded_below_limit'].sum())
        n_atlim = int(bo['at_limit_at_order'].fillna(False).sum())
        n_unknown = int(bo['at_limit_at_order'].isna().sum())
        print('\n  分类：')
        print('    ① 一字涨停（全天封死，确认无法买入）      %3d 笔 (%.1f%%)'
              % (n_sealed, 100 * n_sealed / len(bo)))
        print('    ② 收盘涨停但盘中最低低于涨停价            %3d 笔 (%.1f%%)'
              % (n_below, 100 * n_below / len(bo)))
        print('       -> 说明盘中有可成交时段，v2 拒单过严')
        print('    ③ 订单时刻分钟K线确认封在涨停             %3d 笔'
              % n_atlim)
        print('    ④ 订单时刻无分钟K线（无法验证）            %3d 笔'
              % n_unknown)
        print('\n  盘中最低相对涨停价的平均距离: %.2f%%'
              % (100 * bo['gap_from_limit'].mean()))
        print('  盘中最低低于涨停价 >1%% 的订单: %d 笔'
              % int((bo['gap_from_limit'] < -0.01).sum()))
        print('\n  受影响最严重的模型:')
        for m, g in bo.groupby('model'):
            print('    %-12s %3d 笔，其中一字涨停 %2d'
                  % (m, len(g), int(g['sealed_all_day'].sum())))

    # ---------- 卖出侧：跌停阻塞 ----------
    print('\n[2] 卖出侧：v2 判定「收盘跌停」而阻塞的订单')
    sell_orders = []
    seen2 = set()
    for _, r in sig.iterrows():
        code = str(r['stock_code']).zfill(6)
        d8 = str(r['target_trade_date'])
        ed = int(r['exit_day'])
        ti = cal_idx.get(d8)
        if ti is None or ti + ed >= len(cal):
            continue
        exit_date = cal[ti + ed]
        b = bar.get((code, exit_date))
        if b is None:
            continue
        pc = b['prev_close']
        if pc is None or pd.isna(pc) or pc <= 0:
            continue
        is_st = str(b.get('is_st', '')).strip() == '是'
        lr = limit_ratio(code, is_st)
        dn = round(float(pc) * (1 - lr) + 1e-9, 2)
        if float(b['close']) > dn + 0.01:
            continue
        key = (code, exit_date, r['model'], r['exit_strategy'])
        if key in seen2:
            continue
        seen2.add(key)
        sealed = bool(abs(float(b['open']) - dn) < 0.011 and
                      abs(float(b['high']) - dn) < 0.011 and
                      abs(float(b['low']) - dn) < 0.011 and
                      abs(float(b['close']) - dn) < 0.011)
        sell_orders.append(dict(
            code=code, exit_date=exit_date, model=r['model'],
            exit_strategy=r['exit_strategy'], limit_down=dn,
            d_open=float(b['open']), d_high=float(b['high']),
            d_low=float(b['low']), d_close=float(b['close']),
            sealed_all_day=sealed,
            traded_above_limit=bool(float(b['high']) > dn + 0.01)))

    so = pd.DataFrame(sell_orders)
    print('  收盘跌停的卖出订单: %d 笔（v2 全部阻塞）' % len(so))
    if len(so):
        n_sealed = int(so['sealed_all_day'].sum())
        n_above = int(so['traded_above_limit'].sum())
        print('\n  分类：')
        print('    ① 一字跌停（全天封死，确认无法卖出）      %3d 笔' % n_sealed)
        print('    ② 收盘跌停但盘中最高高于跌停价            %3d 笔' % n_above)
        print('       -> 盘中有可卖出时段，v2 阻塞过严')

    # ---------- 结论 ----------
    print('\n' + '=' * 84)
    print('专项复核结论')
    print('=' * 84)
    if len(bo):
        n_over = int((~bo['sealed_all_day']).sum())
        print('  🔴 v2 的 %d 次涨停拒单中：' % len(bo))
        print('     - %d 笔为一字涨停（拒单正确）' % int(bo['sealed_all_day'].sum()))
        print('     - **%d 笔为非一字涨停，理应改为「无法验证」或「可能存在成交机会」**'
              % n_over)
    if len(so):
        print('  🔴 v2 的 %d 次跌停阻塞中：' % len(so))
        print('     - %d 笔为一字跌停（阻塞正确）' % int(so['sealed_all_day'].sum()))
        print('     - **%d 笔为非一字跌停，应改为「无法验证」**'
              % int((~so['sealed_all_day']).sum()))

    if len(bo):
        bo.to_csv(os.path.join(ACC, 'p1_limit_up_review.csv'),
                  index=False, encoding='utf-8-sig')
    if len(so):
        so.to_csv(os.path.join(ACC, 'p1_limit_down_review.csv'),
                  index=False, encoding='utf-8-sig')
    print('\n  已输出: p1_limit_up_review.csv / p1_limit_down_review.csv')


if __name__ == '__main__':
    main()
