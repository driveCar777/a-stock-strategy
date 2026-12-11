# -*- coding: utf-8 -*-
r"""P1：账户引擎 v4 —— 纯价格判定涨跌停（消除未完成K线风险）

v2 错误：用当日收盘价是否在涨停价来判断订单能否成交
        -> 当天后来涨停 != 早些时候买不到

v3 正确：
  买入：用订单时刻的分钟K线判断是否封在涨停
        - 该分钟 open==low==涨停价 -> at_limit_up_at_order（确认无法买）
        - 无分钟数据 -> limit_up_unverified（无法验证，不判定必然失败）
        - 否则 -> 可成交
  卖出：无盘中卖出时刻（阶段5用日线判定）
        - 一字跌停（开=高=低=收=跌停）-> confirmed_limit_down_sealed
        - 否则 -> sell_unverified（不直接判定卖不出）
  数据末端：open_position_at_data_end，不判停牌、不强行卖出

输出：逐笔订单账本 + 45 账户逐日账本
"""
import os
import sys
import math

WS = r'D:\DeepseekHarness\股票分析投资'
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, '.pylibs'))
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
sys.path.insert(0, os.path.join(WS, 'research', 'phase2d'))
import pandas as pd
import numpy as np

from phase2d_02_execution_delay import load_year_stock

BT5 = os.path.join(WS, 'research', 'phase2e', 'backtest', 'phase5')
OUT = os.path.join(WS, 'research', 'phase2e', 'outputs')
ACC = os.path.join(WS, 'research', 'account_sim')
os.makedirs(ACC, exist_ok=True)

CFG = dict(initial_cash=5000.0, max_buys_per_day=2, max_positions=2,
           max_hold_days=5, lot=100)
FEE = dict(commission_rate=0.0001, commission_min=5.0,
           stamp_sell=0.001, transfer_rate=0.00001)


def bfee(a):
    return max(a * FEE['commission_rate'], FEE['commission_min']) + a * FEE['transfer_rate']


def sfee(a):
    return max(a * FEE['commission_rate'], FEE['commission_min']) + \
        a * FEE['transfer_rate'] + a * FEE['stamp_sell']


def limit_ratio(code, is_st):
    c = str(code).zfill(6)
    if is_st:
        return 0.05
    if c.startswith(('300', '301', '688')):
        return 0.20
    if c.startswith(('8', '4')):
        return 0.30
    return 0.10


class Account:
    def __init__(self, name):
        self.name = name
        self.cash = CFG['initial_cash']
        self.initial = CFG['initial_cash']
        self.pos = {}
        self.realized = 0.0
        self.fees = 0.0
        self.buys_today = 0
        self.daily = []
        self.ledger = []
        self.peak = CFG['initial_cash']
        self.rej = {}
        self.blk = {}

    def start_day(self):
        self.buys_today = 0

    def log_buy(self, d, ot, code, model, ex, px, shares, state, reason,
                cash_before, cash_after, fee, unverified):
        self.ledger.append(dict(
            account=self.name, side='BUY', date=d, order_time=ot,
            code=code, model=model, exit_strategy=ex,
            ref_price=px, order_shares=shares,
            cash_before=round(cash_before, 4), cash_after=round(cash_after, 4),
            status=state, reason=reason, fee=round(fee, 4),
            fill_verified=('unverified' if unverified else 'simulated_fill_candidate'),
        ))

    def log_sell(self, d, code, model, ex, px, shares, state, reason,
                 cash_before, cash_after, fee, pnl, unverified):
        self.ledger.append(dict(
            account=self.name, side='SELL', date=d, order_time='',
            code=code, model=model, exit_strategy=ex,
            ref_price=px, order_shares=shares,
            cash_before=round(cash_before, 4), cash_after=round(cash_after, 4),
            status=state, reason=reason, fee=round(fee, 4),
            realized_pnl=round(pnl, 4) if pnl is not None else None,
            fill_verified=('unverified' if unverified else 'simulated_fill_candidate'),
        ))

    def snapshot(self, d, pm):
        mv = cost = 0.0
        for c, p in self.pos.items():
            px = pm.get(c, p['price'])
            mv += p['shares'] * px
            cost += p['shares'] * p['cost_per_share']
        tot = self.cash + mv
        self.peak = max(self.peak, tot)
        dd = (tot - self.peak) / self.peak if self.peak else 0
        self.daily.append(dict(
            account=self.name, date=d, cash=round(self.cash, 4),
            n_positions=len(self.pos), position_cost=round(cost, 4),
            position_value=round(mv, 4), realized_pnl=round(self.realized, 4),
            unrealized_pnl=round(mv - cost, 4), total_fees=round(self.fees, 4),
            total_assets=round(tot, 4),
            cum_return=round(tot / self.initial - 1, 6),
            drawdown=round(dd, 6)))


def main():
    print('=' * 84)
    print('P1：账户引擎 v4（纯价格判定，不依赖 bar OHLC）')
    print('=' * 84)

    sig = pd.read_csv(os.path.join(BT5, 'phase2e_bt5_trades.csv'),
                      encoding='utf-8-sig', dtype={
                          'stock_code': str, 'target_trade_date': str,
                          'signal_time': str})
    sig = sig[sig['exit_state'] == 'ok'].copy()
    for c in ('fill_px', 'exit_px', 'exit_day'):
        sig[c] = pd.to_numeric(sig[c], errors='coerce')
    sig = sig.dropna(subset=['fill_px', 'exit_px', 'exit_day'])
    print('  信号: %d' % len(sig))

    dly = pd.read_parquet(os.path.join(OUT, 'daily_cache.parquet'))
    dly['date'] = dly['date'].astype(str)
    bar = {(r['code'], r['date']): r for _, r in dly.iterrows()}
    close_map = {(r['code'], r['date']): float(r['close'])
                 for _, r in dly.iterrows()}
    code_range = {}
    for c, g in dly.groupby('code'):
        ds = g['date'].astype(str)
        code_range[c] = (ds.min(), ds.max())
    cal = sorted(dly['date'].unique())
    ci = {x: i for i, x in enumerate(cal)}
    data_end = cal[-1]
    print('  日线: %d 条, 数据末日 %s' % (len(bar), data_end))

    minute_cache = {}

    def minute_bar(code, date, ot):
        key = (code, date)
        if key not in minute_cache:
            try:
                yr = load_year_stock(code, int(str(date)[:4]))
                b = yr.get(str(date))
                if b is not None and len(b):
                    b = b.copy()
                    b['hm'] = b['hour_min'].astype(str)
                minute_cache[key] = b
            except Exception:
                minute_cache[key] = None
        b = minute_cache[key]
        if b is None:
            return None
        if not ot or ot == 'nan':
            return None
        sub = b[b['hm'] == ot]
        return sub.iloc[0] if len(sub) else None

    def buy_check(code, d, ot, px):
        """只按「订单价格 vs 涨停价」判定，不使用任何 bar 的 OHLC

        理由：订单发生在某根K线的 open 时，该K线尚未走完，
              其 high/low/close 属于未来数据。
        """
        b = bar.get((code, d))
        if b is None:
            rng = code_range.get(code)
            if rng is None or d < rng[0] or d > rng[1]:
                return 'no_data_coverage', '数据覆盖边界', True
            return 'suspended', '当日无日线', False
        pc = float(b['prev_close']) if b['prev_close'] not in (None, '') else None
        if not pc or pc <= 0:
            return 'ok', '', False
        is_st = str(b.get('is_st', '')).strip() == '是'
        up = round(pc * (1 + limit_ratio(code, is_st)) + 1e-9, 2)
        if px >= up - 0.01:
            # 订单价已在涨停价：成交与否无法用1分钟K线证明
            return 'limit_up_unverified', '订单价处于涨停价，无盘口无法验证', True
        return 'ok', '', False

    def sell_check(code, d, px):
        """只按「卖出价 vs 跌停价」判定，不使用任何 bar 的 OHLC"""
        b = bar.get((code, d))
        if b is None:
            rng = code_range.get(code)
            if rng is None or d < rng[0] or d > rng[1]:
                return 'no_data_coverage', '退出时点无日线', True
            return 'suspended', '当日无日线', False
        pc = float(b['prev_close']) if b['prev_close'] not in (None, '') else None
        if not pc or pc <= 0:
            return 'ok', '', False
        is_st = str(b.get('is_st', '')).strip() == '是'
        dn = round(pc * (1 - limit_ratio(code, is_st)) + 1e-9, 2)
        if px <= dn + 0.01:
            return 'limit_down_unverified', '卖出价处于跌停价，无盘口无法验证', True
        return 'ok', '', False

    summary = []
    ledger_all = []
    daily_all = []
    accounts = sorted(sig.groupby(['model', 'exit_strategy']).groups.keys())

    for k, (model, ex) in enumerate(accounts, 1):
        name = '%s__%s' % (model, ex)
        g = sig[(sig['model'] == model) & (sig['exit_strategy'] == ex)].sort_values(
            ['target_trade_date', 'signal_time', 'stock_code'])
        a = Account(name)
        for d8 in sorted(set(g['target_trade_date'])):
            a.start_day()
            # 卖出
            for code in list(a.pos.keys()):
                p = a.pos[code]
                bi, di = ci.get(p['buy_date']), ci.get(d8)
                if bi is None or di is None or di - bi < p['exit_day']:
                    continue
                st, rs, unv = sell_check(code, d8, p['target_price'])
                if st in ('no_data_coverage', 'suspended',
                          'limit_down_unverified'):
                    a.blk[st] = a.blk.get(st, 0) + 1
                    a.log_sell(d8, code, model, ex, p['target_price'],
                               p['shares'], st, rs, a.cash, a.cash, 0, None, unv)
                    continue
                cb = a.cash
                a.pos.pop(code)
                amt = p['shares'] * p['target_price']
                fee = sfee(amt)
                a.cash += amt - fee
                a.fees += fee
                pnl = (amt - fee) - p['shares'] * p['cost_per_share']
                a.realized += pnl
                a.log_sell(d8, code, model, ex, p['target_price'], p['shares'],
                           'simulated_fill_candidate', 'exit_day', cb, a.cash,
                           fee, pnl, unv)
            # 买入
            for _, r in g[g['target_trade_date'] == d8].iterrows():
                code = r['stock_code']
                px = float(r['fill_px'])
                ot = str(r.get('signal_time', ''))
                if code in a.pos:
                    a.rej['already_held'] = a.rej.get('already_held', 0) + 1
                    continue
                st, rs, unv = buy_check(code, d8, ot, px)
                if st not in ('ok',):
                    a.rej[st] = a.rej.get(st, 0) + 1
                    a.log_buy(d8, ot, code, model, ex, px, 0, st, rs,
                              a.cash, a.cash, 0, unv)
                    continue
                if a.buys_today >= CFG['max_buys_per_day']:
                    a.rej['max_buys_per_day'] = a.rej.get('max_buys_per_day', 0) + 1
                    a.log_buy(d8, ot, code, model, ex, px, 0, 'max_buys_per_day',
                              '当日已买2只', a.cash, a.cash, 0, unv)
                    continue
                if len(a.pos) >= CFG['max_positions']:
                    a.rej['max_positions'] = a.rej.get('max_positions', 0) + 1
                    a.log_buy(d8, ot, code, model, ex, px, 0, 'max_positions',
                              '持仓已满', a.cash, a.cash, 0, unv)
                    continue
                slots = CFG['max_positions'] - len(a.pos)
                budget = a.cash / slots
                est = max(budget * FEE['commission_rate'], FEE['commission_min'])
                sh = int((budget - est) / px // CFG['lot']) * CFG['lot']
                while sh >= CFG['lot']:
                    amt = sh * px
                    if amt + bfee(amt) <= a.cash + 1e-9:
                        break
                    sh -= CFG['lot']
                if sh < CFG['lot']:
                    a.rej['insufficient_cash'] = a.rej.get('insufficient_cash', 0) + 1
                    a.log_buy(d8, ot, code, model, ex, px, 0,
                              'insufficient_cash', '现金不足100股', a.cash, a.cash,
                              0, unv)
                    continue
                amt = sh * px
                fee = bfee(amt)
                cost = amt + fee
                if cost > a.cash + 1e-9:
                    a.rej['overdraft'] = a.rej.get('overdraft', 0) + 1
                    continue
                cb = a.cash
                a.cash -= cost
                a.fees += fee
                a.buys_today += 1
                a.pos[code] = dict(shares=sh, cost_per_share=cost / sh,
                                   buy_date=d8, exit_day=int(r['exit_day']),
                                   price=px, target_price=float(r['exit_px']))
                a.log_buy(d8, ot, code, model, ex, px, sh,
                          'simulated_fill_candidate', 'ok', cb, a.cash, fee, unv)
            pm = {c: close_map.get((c, d8), p['price']) for c, p in a.pos.items()}
            a.snapshot(d8, pm)
        # 数据末端未平仓
        for code in list(a.pos.keys()):
            p = a.pos[code]
            a.blk['open_position_at_data_end'] = a.blk.get(
                'open_position_at_data_end', 0) + 1
            a.log_sell(data_end, code, model, ex, p['price'], p['shares'],
                       'open_position_at_data_end',
                       '数据末端未平仓，按最后有效行情计未实现盈亏',
                       a.cash, a.cash, 0, None, True)
        if a.daily:
            daily_all.append(pd.DataFrame(a.daily))
        if a.ledger:
            ledger_all.append(pd.DataFrame(a.ledger))
        eq = a.daily[-1]['total_assets'] if a.daily else a.initial
        rb = a.rej
        summary.append(dict(
            account=name, model=model, exit_strategy=ex, n_signals=len(g),
            n_buys=sum(1 for x in a.ledger if x['side'] == 'BUY'
                       and x['status'] == 'simulated_fill_candidate'),
            n_sells=sum(1 for x in a.ledger if x['side'] == 'SELL'
                        and x['status'] == 'simulated_fill_candidate'),
            n_days=len(a.daily), final_assets=round(eq, 4),
            cash=round(a.cash, 4), realized=round(a.realized, 4),
            fees=round(a.fees, 4),
            cum_return=round(eq / a.initial - 1, 6),
            max_dd=round(min([x['drawdown'] for x in a.daily] or [0]), 6),
            n_rejects=sum(rb.values()),
            rej_limit_up_at_order=rb.get('at_limit_up_at_order', 0),
            rej_limit_up_unverified=rb.get('limit_up_unverified', 0),
            rej_suspended=rb.get('suspended', 0),
            rej_no_coverage=rb.get('no_data_coverage', 0),
            rej_max_pos=rb.get('max_positions', 0),
            rej_max_day=rb.get('max_buys_per_day', 0),
            rej_cash=rb.get('insufficient_cash', 0),
            rej_held=rb.get('already_held', 0),
            blk_limit_down=blk_get(a, 'limit_down_unverified'),
            blk_sell_unverified=blk_get(a, 'sell_unverified'),
            blk_no_coverage=blk_get(a, 'no_data_coverage'),
            open_at_end=blk_get(a, 'open_position_at_data_end'),
        ))
        if k % 15 == 0:
            print('    进度 %d/%d' % (k, len(accounts)), flush=True)

    sdf = pd.DataFrame(summary)
    sdf.to_csv(os.path.join(ACC, 'account_summary_v4.csv'),
               index=False, encoding='utf-8-sig')
    if daily_all:
        pd.concat(daily_all, ignore_index=True).to_csv(
            os.path.join(ACC, 'account_daily_v4.csv'),
            index=False, encoding='utf-8-sig')
    if ledger_all:
        pd.concat(ledger_all, ignore_index=True).to_csv(
            os.path.join(ACC, 'account_ledger_v4.csv'),
            index=False, encoding='utf-8-sig')

    print('\n  已输出: account_summary_v4.csv / account_daily_v4.csv / account_ledger_v4.csv')
    print('\n=== 交易状态统计（45账户合计）===')
    print('  信号总数            %6d' % sdf['n_signals'].sum())
    print('  模拟成交候选(买入)  %6d (%.1f%%)'
          % (sdf['n_buys'].sum(),
             100 * sdf['n_buys'].sum() / sdf['n_signals'].sum()))
    print('\n  拒单：')
    for c, lb in (('rej_limit_up_at_order', '订单时刻封涨停(确认无法买)'),
                  ('rej_limit_up_unverified', '收盘涨停但无法验证'),
                  ('rej_suspended', '真停牌'),
                  ('rej_no_coverage', '数据覆盖边界'),
                  ('rej_max_pos', '持仓已满'),
                  ('rej_max_day', '当日已买2只'),
                  ('rej_cash', '现金不足100股'),
                  ('rej_held', '已持有')):
        print('    %-28s %6d' % (lb, sdf[c].sum()))
    print('\n  卖出阻塞：')
    for c, lb in (('blk_limit_down', '跌停价无法验证'),
                  ('blk_sell_unverified', '跌停但无法验证'),
                  ('blk_no_coverage', '数据覆盖边界'),
                  ('open_at_end', '数据末端未平仓')):
        print('    %-28s %6d' % (lb, sdf[c].sum()))
    print('\n  累计收益 均值 %+.2f%% 中位 %+.2f%%'
          % (100 * sdf['cum_return'].mean(), 100 * sdf['cum_return'].median()))
    print('  最大回撤 最差 %+.2f%%' % (100 * sdf['max_dd'].min()))


def blk_get(a, k):
    return a.blk.get(k, 0)


if __name__ == '__main__':
    main()
