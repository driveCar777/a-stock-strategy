# -*- coding: utf-8 -*-
r"""P0-2b：5000 元账户引擎 v2 —— 补充涨停/跌停/停牌/无法验证成交处理

相对 v1 新增：
  * 买入前检查停牌 / 涨停（涨停无法买入）
  * 卖出前检查停牌 / 跌停（跌停无法卖出，顺延到下一交易日）
  * 无法验证成交单独标记（unverified）
  * 拒单原因分类统计

保留 v1 全部会计逻辑与约束。
"""
import os
import sys
import math

WS = r'D:\DeepseekHarness\股票分析投资'
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, '.pylibs'))
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
import pandas as pd
import numpy as np

BT5 = os.path.join(WS, 'research', 'phase2e', 'backtest', 'phase5')
OUT = os.path.join(WS, 'research', 'phase2e', 'outputs')
ACC = os.path.join(WS, 'research', 'account_sim')
os.makedirs(ACC, exist_ok=True)

CFG = dict(initial_cash=5000.0, max_buys_per_day=2, max_positions=2,
           max_hold_days=5, lot=100)

FEE_SCHEDULE = [
    dict(start='20000101', end='20991231', commission_rate=0.0001,
         commission_min=5.0, stamp_sell=0.001, transfer_rate=0.00001),
]

REJECT_REASONS = ['max_buys_per_day', 'max_positions', 'insufficient_cash',
                  'suspended', 'limit_up_cannot_buy', 'no_price',
                  'overdraft_guard', 'already_held']
SELL_BLOCK_REASONS = ['suspended', 'limit_down_cannot_sell', 'no_sell_price',
                      't_plus_1_violation']


def fees_for(d):
    for s in FEE_SCHEDULE:
        if s['start'] <= d <= s['end']:
            return s
    return FEE_SCHEDULE[-1]


def buy_fee(a, d):
    f = fees_for(d)
    return max(a * f['commission_rate'], f['commission_min']) + a * f['transfer_rate']


def sell_fee(a, d):
    f = fees_for(d)
    return max(a * f['commission_rate'], f['commission_min']) + \
        a * f['transfer_rate'] + a * f['stamp_sell']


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
    def __init__(self, name, cfg=CFG):
        self.name = name
        self.cfg = cfg
        self.cash = cfg['initial_cash']
        self.initial_cash = cfg['initial_cash']
        self.positions = {}
        self.realized = 0.0
        self.total_fees = 0.0
        self.buys_today = 0
        self.trades = []
        self.daily = []
        self.peak_equity = cfg['initial_cash']
        self.unfilled = []
        self.rejects = []
        self.reject_by_reason = {}
        self.sell_blocked = {}
        self.unverified = 0

    def _reject(self, code, d, reason):
        self.rejects.append(dict(date=d, code=code, reason=reason))
        self.reject_by_reason[reason] = self.reject_by_reason.get(reason, 0) + 1

    def start_day(self, d):
        self.buys_today = 0

    def can_buy(self, price, d):
        if self.buys_today >= self.cfg['max_buys_per_day']:
            return 0, 'max_buys_per_day'
        if len(self.positions) >= self.cfg['max_positions']:
            return 0, 'max_positions'
        if price is None or price <= 0 or (isinstance(price, float) and math.isnan(price)):
            return 0, 'no_price'
        slots = self.cfg['max_positions'] - len(self.positions)
        if slots <= 0:
            return 0, 'max_positions'
        budget = self.cash / slots
        f = fees_for(d)
        est = max(budget * f['commission_rate'], f['commission_min'])
        shares = int((budget - est) / price // self.cfg['lot']) * self.cfg['lot']
        while shares >= self.cfg['lot']:
            amt = shares * price
            if amt + buy_fee(amt, d) <= self.cash + 1e-9:
                return shares, 'ok'
            shares -= self.cfg['lot']
        return 0, 'insufficient_cash'

    def buy(self, code, price, d, exit_day, info, tradable):
        """tradable: dict(suspended, limit_up, unverified)"""
        if tradable.get('no_coverage'):
            self._reject(code, d, 'no_data_coverage')
            return False
        if tradable.get('suspended'):
            self._reject(code, d, 'suspended')
            return False
        if tradable.get('limit_up'):
            self._reject(code, d, 'limit_up_cannot_buy')
            return False
        if code in self.positions:
            self._reject(code, d, 'already_held')
            return False
        shares, reason = self.can_buy(price, d)
        if shares <= 0:
            self._reject(code, d, reason)
            return False
        amt = shares * price
        fee = buy_fee(amt, d)
        cost = amt + fee
        if cost > self.cash + 1e-9:
            self._reject(code, d, 'overdraft_guard')
            return False
        self.cash -= cost
        self.total_fees += fee
        if tradable.get('unverified'):
            self.unverified += 1
        self.positions[code] = dict(
            shares=shares, cost_per_share=cost / shares, buy_amount=amt,
            buy_fee=fee, buy_date=d, exit_day=exit_day, price=price,
            unverified=bool(tradable.get('unverified')))
        self.buys_today += 1
        self.trades.append(dict(type='BUY', date=d, code=code, shares=shares,
                                price=price, amount=amt, fee=fee,
                                cash_after=self.cash,
                                unverified=bool(tradable.get('unverified'))))
        return True

    def sell(self, code, price, d, reason, tradable):
        pos = self.positions.get(code)
        if pos is None:
            return False
        if d <= pos['buy_date']:
            self.unfilled.append(dict(date=d, code=code, reason='t_plus_1_violation'))
            return False
        if tradable.get('no_coverage'):
            self._block(code, d, 'no_data_coverage')
            return False
        if tradable.get('suspended'):
            self._block(code, d, 'suspended')
            return False
        if tradable.get('limit_down'):
            self._block(code, d, 'limit_down_cannot_sell')
            return False
        if price is None or price <= 0 or (isinstance(price, float) and math.isnan(price)):
            self._block(code, d, 'no_sell_price')
            return False
        self.positions.pop(code, None)
        amt = pos['shares'] * price
        fee = sell_fee(amt, d)
        proceeds = amt - fee
        self.cash += proceeds
        self.total_fees += fee
        pnl = proceeds - pos['shares'] * pos['cost_per_share']
        self.realized += pnl
        self.trades.append(dict(type='SELL', date=d, code=code,
                                shares=pos['shares'], price=price,
                                amount=amt, fee=fee, cash_after=self.cash,
                                realized_pnl=pnl, exit_reason=reason))
        return True

    def _block(self, code, d, reason):
        self.unfilled.append(dict(date=d, code=code, reason=reason))
        self.sell_blocked[reason] = self.sell_blocked.get(reason, 0) + 1

    def snapshot(self, d, price_map):
        mv = cost = 0.0
        for code, p in self.positions.items():
            px = price_map.get(code, p['price'])
            mv += p['shares'] * px
            cost += p['shares'] * p['cost_per_share']
        total = self.cash + mv
        self.peak_equity = max(self.peak_equity, total)
        dd = (total - self.peak_equity) / self.peak_equity if self.peak_equity else 0
        row = dict(account=self.name, date=d,
                   cash=round(self.cash, 4), n_positions=len(self.positions),
                   position_cost=round(cost, 4), position_value=round(mv, 4),
                   realized_pnl=round(self.realized, 4),
                   unrealized_pnl=round(mv - cost, 4),
                   total_fees=round(self.total_fees, 4),
                   total_assets=round(total, 4),
                   cum_return=round(total / self.initial_cash - 1, 6),
                   drawdown=round(dd, 6))
        self.daily.append(row)
        return row


def main():
    print('=' * 84)
    print('P0-2b：账户引擎 v2（含涨跌停/停牌处理）')
    print('=' * 84)

    sig = pd.read_csv(os.path.join(BT5, 'phase2e_bt5_trades.csv'),
                      encoding='utf-8-sig', dtype={
                          'stock_code': str, 'target_trade_date': str})
    sig = sig[sig['exit_state'] == 'ok'].copy()
    for c in ('fill_px', 'exit_px', 'exit_day'):
        sig[c] = pd.to_numeric(sig[c], errors='coerce')
    sig = sig.dropna(subset=['fill_px', 'exit_px', 'exit_day'])
    print('  可用信号: %d' % len(sig))

    dly = pd.read_parquet(os.path.join(OUT, 'daily_cache.parquet'))
    dly['date'] = dly['date'].astype(str)
    bar = {}
    for _, r in dly.iterrows():
        bar[(r['code'], r['date'])] = r
    close_map = {(r['code'], r['date']): float(r['close'])
                 for _, r in dly.iterrows()}
    cal = sorted(dly['date'].unique())
    cal_idx = {x: i for i, x in enumerate(cal)}
    # 每只股票的日线日期范围（用于区分「真停牌」和「数据覆盖边界」）
    code_range = {}
    for c0, g0 in dly.groupby('code'):
        ds = g0['date'].astype(str)
        code_range[c0] = (ds.min(), ds.max())
    print('  日线: %d 条 / %d 交易日' % (len(bar), len(cal)))

    def tradable_of(code, d):
        b = bar.get((code, d))
        if b is None:
            rng = code_range.get(code)
            if rng is None or d < rng[0] or d > rng[1]:
                # 数据覆盖边界，不是真停牌
                return dict(suspended=False, no_coverage=True,
                            limit_up=False, limit_down=False, unverified=False)
            # 在覆盖范围内但当日无日线 -> 真停牌
            return dict(suspended=True, no_coverage=False,
                        limit_up=False, limit_down=False, unverified=False)
        pc = b['prev_close']
        if pc is None or pd.isna(pc) or pc <= 0:
            return dict(suspended=False, limit_up=False, limit_down=False,
                        unverified=True)
        is_st = str(b.get('is_st', '')).strip() == '是'
        lr = limit_ratio(code, is_st)
        up = round(float(pc) * (1 + lr) + 1e-9, 2)
        dn = round(float(pc) * (1 - lr) + 1e-9, 2)
        cl = float(b['close'])
        return dict(suspended=False,
                    limit_up=(cl >= up - 0.01),
                    limit_down=(cl <= dn + 0.01),
                    unverified=False)

    summary = []
    daily_all = []
    accounts = sorted(sig.groupby(['model', 'exit_strategy']).groups.keys())
    for k, (model, ex) in enumerate(accounts, 1):
        name = '%s__%s' % (model, ex)
        g = sig[(sig['model'] == model) &
                (sig['exit_strategy'] == ex)].sort_values(
            ['target_trade_date', 'signal_time', 'stock_code'])
        acct = Account(name)
        dates = sorted(set(g['target_trade_date']))
        for d8 in dates:
            acct.start_day(d8)
            # 卖出
            for code in list(acct.positions.keys()):
                p = acct.positions[code]
                bi, di = cal_idx.get(p['buy_date']), cal_idx.get(d8)
                if bi is None or di is None:
                    continue
                if di - bi >= p['exit_day']:
                    acct.sell(code, p['target_price'], d8,
                              'exit_day_reached', tradable_of(code, d8))
            # 买入
            for _, r in g[g['target_trade_date'] == d8].iterrows():
                code = r['stock_code']
                ok = acct.buy(code, float(r['fill_px']), d8,
                              int(r['exit_day']),
                              dict(model=model, exit_strategy=ex),
                              tradable_of(code, d8))
                if ok:
                    acct.positions[code]['target_price'] = float(r['exit_px'])
            pm = {c: close_map.get((c, d8), p['price'])
                  for c, p in acct.positions.items()}
            acct.snapshot(d8, pm)
        # 期末强平
        if acct.positions and dates:
            d8 = dates[-1]
            for code in list(acct.positions.keys()):
                px = close_map.get((code, d8), acct.positions[code]['price'])
                acct.sell(code, px, d8, 'end_of_test',
                          tradable_of(code, d8))
        if acct.daily:
            daily_all.append(pd.DataFrame(acct.daily))
        eq = acct.daily[-1]['total_assets'] if acct.daily else acct.initial_cash
        rb = acct.reject_by_reason
        summary.append(dict(
            account=name, model=model, exit_strategy=ex,
            n_signals=len(g),
            n_buys=sum(1 for t in acct.trades if t['type'] == 'BUY'),
            n_sells=sum(1 for t in acct.trades if t['type'] == 'SELL'),
            n_days=len(acct.daily),
            final_assets=round(eq, 4), cash=round(acct.cash, 4),
            realized_pnl=round(acct.realized, 4),
            total_fees=round(acct.total_fees, 4),
            cum_return=round(eq / acct.initial_cash - 1, 6),
            max_drawdown=round(min([x['drawdown'] for x in acct.daily] or [0]), 6),
            n_rejects=len(acct.rejects),
            n_unfilled=len(acct.unfilled),
            n_unverified=acct.unverified,
            rej_suspended=rb.get('suspended', 0),
            rej_limit_up=rb.get('limit_up_cannot_buy', 0),
            rej_max_pos=rb.get('max_positions', 0),
            rej_max_day=rb.get('max_buys_per_day', 0),
            rej_cash=rb.get('insufficient_cash', 0),
            block_limit_down=acct.sell_blocked.get('limit_down_cannot_sell', 0),
            block_suspended=acct.sell_blocked.get('suspended', 0),
            block_no_coverage=acct.sell_blocked.get('no_data_coverage', 0),
            rej_no_coverage=rb.get('no_data_coverage', 0),
            rej_already_held=rb.get('already_held', 0),
            rej_no_price=rb.get('no_price', 0),
            rej_overdraft=rb.get('overdraft_guard', 0),
        ))
        if k % 15 == 0:
            print('    进度 %d/%d' % (k, len(accounts)), flush=True)

    sdf = pd.DataFrame(summary)
    sdf.to_csv(os.path.join(ACC, 'account_summary_v2.csv'),
               index=False, encoding='utf-8-sig')
    if daily_all:
        pd.concat(daily_all, ignore_index=True).to_csv(
            os.path.join(ACC, 'account_daily_v2.csv'),
            index=False, encoding='utf-8-sig')

    print('\n  已输出: account_summary_v2.csv / account_daily_v2.csv')
    print('\n=== 交易约束触发统计（45 账户合计）===')
    print('  信号总数        %6d' % sdf['n_signals'].sum())
    print('  实际买入        %6d (%.1f%%)'
          % (sdf['n_buys'].sum(),
             100 * sdf['n_buys'].sum() / sdf['n_signals'].sum()))
    print('  拒单总数        %6d' % sdf['n_rejects'].sum())
    print('    停牌          %6d' % sdf['rej_suspended'].sum())
    print('    数据覆盖边界  %6d' % sdf['rej_no_coverage'].sum())
    print('    涨停无法买入  %6d' % sdf['rej_limit_up'].sum())
    print('    持仓已满      %6d' % sdf['rej_max_pos'].sum())
    print('    当日已买2只   %6d' % sdf['rej_max_day'].sum())
    print('    现金不足      %6d' % sdf['rej_cash'].sum())
    print('  卖出受阻        %6d' % sdf['n_unfilled'].sum())
    print('    停牌          %6d' % sdf['block_suspended'].sum())
    print('    数据覆盖边界  %6d' % sdf['block_no_coverage'].sum())
    print('    跌停无法卖出  %6d' % sdf['block_limit_down'].sum())
    print('  无法验证成交    %6d' % sdf['n_unverified'].sum())
    print('\n  累计收益 均值 %+.2f%% 中位 %+.2f%%'
          % (100 * sdf['cum_return'].mean(), 100 * sdf['cum_return'].median()))
    print('  最大回撤 最差 %+.2f%%' % (100 * sdf['max_drawdown'].min()))


if __name__ == '__main__':
    main()


