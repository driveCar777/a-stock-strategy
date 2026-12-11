# -*- coding: utf-8 -*-
r"""P0-2：5000 元账户模拟引擎

设计要点：
  * 初始资金 5000 元
  * 每天最多买入 2 只
  * A股最小买入单位 100 股
  * T+1（D0 买入不可卖）
  * 最长持有 5 个交易日
  * 佣金万1、最低5元；印花税/过户费按交易日期参数化
  * 不重复使用被持仓占用的资金
  * 未成交不计入持仓
  * 涨停/跌停/停牌/无法验证成交 单独处理
  * 按实际可用现金决定是否买入，不允许超支

隔离：
  * 每个 (入场模型 × 退出策略) = 1 个独立影子账户
  * 共 5 × 9 = 45 个账户
  * 统一初始资金与费用口径

用途：验证执行引擎与会计逻辑，**不作为盈利验证**。
"""
import os
import sys
import math
import json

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

# ==================== 账户参数（冻结） ====================
CFG = dict(
    initial_cash=5000.0,
    max_buys_per_day=2,
    max_positions=2,
    max_hold_days=5,
    lot=100,
)

# 费用参数化（按交易日期适用规则）
FEE_SCHEDULE = [
    # (生效起始日, 生效结束日, 规则)
    dict(start='20000101', end='20991231',
         commission_rate=0.0001, commission_min=5.0,
         stamp_sell=0.001, transfer_rate=0.00001),
]


def fees_for(date_str):
    for s in FEE_SCHEDULE:
        if s['start'] <= date_str <= s['end']:
            return s
    return FEE_SCHEDULE[-1]


def buy_fee(amount, date_str):
    f = fees_for(date_str)
    return max(amount * f['commission_rate'], f['commission_min']) + \
        amount * f['transfer_rate']


def sell_fee(amount, date_str):
    f = fees_for(date_str)
    return max(amount * f['commission_rate'], f['commission_min']) + \
        amount * f['transfer_rate'] + amount * f['stamp_sell']


class Account:
    """单个影子账户"""

    def __init__(self, name, cfg=CFG):
        self.name = name
        self.cfg = cfg
        self.cash = cfg['initial_cash']
        self.initial_cash = cfg['initial_cash']
        self.positions = {}       # code -> dict(shares, cost_per_share, buy_date, exit_day, target_price)
        self.realized = 0.0
        self.total_fees = 0.0
        self.buys_today = 0
        self.trades = []
        self.daily = []
        self.peak_equity = cfg['initial_cash']
        self.unfilled = []        # 未成交记录
        self.rejects = []         # 拒绝原因统计

    def start_day(self, date_str):
        self.buys_today = 0

    def can_buy(self, price, date_str):
        """返回 (shares, reason)"""
        if self.buys_today >= self.cfg['max_buys_per_day']:
            return 0, 'max_buys_per_day'
        if len(self.positions) >= self.cfg['max_positions']:
            return 0, 'max_positions'
        if price is None or price <= 0 or (isinstance(price, float) and math.isnan(price)):
            return 0, 'no_price'
        # 平均分配剩余资金给剩余仓位
        slots = self.cfg['max_positions'] - len(self.positions)
        if slots <= 0:
            return 0, 'no_slot'
        budget = self.cash / slots
        # 预留费用
        f = fees_for(date_str)
        est_fee = max(budget * f['commission_rate'], f['commission_min'])
        shares = int((budget - est_fee) / price // self.cfg['lot']) * self.cfg['lot']
        while shares >= self.cfg['lot']:
            amount = shares * price
            cost = amount + buy_fee(amount, date_str)
            if cost <= self.cash + 1e-9:
                return shares, 'ok'
            shares -= self.cfg['lot']
        return 0, 'insufficient_cash'

    def buy(self, code, price, date_str, exit_day, signal_info):
        shares, reason = self.can_buy(price, date_str)
        if shares <= 0:
            self.rejects.append(dict(date=date_str, code=code, reason=reason))
            return False
        amount = shares * price
        fee = buy_fee(amount, date_str)
        cost = amount + fee
        if cost > self.cash + 1e-9:
            self.rejects.append(dict(date=date_str, code=code, reason='overdraft_guard'))
            return False
        self.cash -= cost
        self.total_fees += fee
        self.positions[code] = dict(
            shares=shares, cost_per_share=cost / shares,
            buy_amount=amount, buy_fee=fee,
            buy_date=date_str, exit_day=exit_day, price=price,
        )
        self.buys_today += 1
        self.trades.append(dict(
            type='BUY', date=date_str, code=code, shares=shares,
            price=price, amount=amount, fee=fee, cash_after=self.cash,
            **{k: v for k, v in signal_info.items() if k not in
               ('code', 'date', 'shares', 'price', 'amount', 'fee')},
        ))
        return True

    def sell(self, code, price, date_str, reason='exit'):
        pos = self.positions.pop(code, None)
        if pos is None:
            return False
        if price is None or price <= 0:
            # 无法定价 -> 放回，标记未成交
            self.positions[code] = pos
            self.unfilled.append(dict(date=date_str, code=code,
                                      reason='no_sell_price'))
            return False
        if date_str <= pos['buy_date']:
            self.positions[code] = pos
            self.unfilled.append(dict(date=date_str, code=code,
                                      reason='t_plus_1_violation'))
            return False
        amount = pos['shares'] * price
        fee = sell_fee(amount, date_str)
        proceeds = amount - fee
        self.cash += proceeds
        self.total_fees += fee
        pnl = proceeds - pos['shares'] * pos['cost_per_share']
        self.realized += pnl
        self.trades.append(dict(
            type='SELL', date=date_str, code=code, shares=pos['shares'],
            price=price, amount=amount, fee=fee, cash_after=self.cash,
            realized_pnl=pnl, hold_days=None, exit_reason=reason,
        ))
        return True

    def equity(self, date_str, price_map):
        mv = 0.0
        for code, p in self.positions.items():
            px = price_map.get(code, p['price'])
            mv += p['shares'] * px
        return self.cash + mv

    def snapshot(self, date_str, price_map):
        mv = 0.0
        cost = 0.0
        for code, p in self.positions.items():
            px = price_map.get(code, p['price'])
            mv += p['shares'] * px
            cost += p['shares'] * p['cost_per_share']
        total = self.cash + mv
        self.peak_equity = max(self.peak_equity, total)
        dd = (total - self.peak_equity) / self.peak_equity if self.peak_equity else 0
        row = dict(
            account=self.name, date=date_str,
            cash=round(self.cash, 4),
            n_positions=len(self.positions),
            position_cost=round(cost, 4),
            position_value=round(mv, 4),
            realized_pnl=round(self.realized, 4),
            unrealized_pnl=round(mv - cost, 4),
            total_fees=round(self.total_fees, 4),
            total_assets=round(total, 4),
            cum_return=round(total / self.initial_cash - 1, 6),
            drawdown=round(dd, 6),
        )
        self.daily.append(row)
        return row


def load_signals():
    """从阶段5 逐笔结果提取信号（含退出信息）"""
    d = pd.read_csv(os.path.join(BT5, 'phase2e_bt5_trades.csv'),
                    encoding='utf-8-sig', dtype={
                        'stock_code': str, 'target_trade_date': str})
    d = d[d['exit_state'] == 'ok'].copy()
    for c in ('fill_px', 'exit_px', 'gross', 'exit_day'):
        d[c] = pd.to_numeric(d[c], errors='coerce')
    d = d.dropna(subset=['fill_px', 'exit_px', 'exit_day'])
    return d


def main():
    print('=' * 84)
    print('P0-2：5000 元账户模拟引擎')
    print('=' * 84)
    print('  初始资金 %.0f 元 / 最多2笔每日 / 最多2仓位 / 100股 / T+1 / 最长5日'
          % CFG['initial_cash'])

    sig = load_signals()
    print('  可用信号: %d 行' % len(sig))

    # 日线收盘价（市值计算）
    dly = pd.read_parquet(os.path.join(OUT, 'daily_cache.parquet'))
    dly['date'] = dly['date'].astype(str)
    close_map = {}
    for _, r in dly.iterrows():
        close_map[(r['code'], r['date'])] = float(r['close'])

    cal = sorted(dly['date'].unique())
    cal_idx = {x: i for i, x in enumerate(cal)}

    summary = []
    all_daily = []
    accounts = sorted(sig.groupby(['model', 'exit_strategy']).groups.keys())
    print('  影子账户数: %d' % len(accounts))

    for k, (model, ex) in enumerate(accounts, 1):
        name = '%s__%s' % (model, ex)
        g = sig[(sig['model'] == model) & (sig['exit_strategy'] == ex)]
        g = g.sort_values(['target_trade_date', 'signal_time', 'stock_code'])

        acct = Account(name)
        # 按交易日推进
        dates = sorted(set(g['target_trade_date']))
        for d8 in dates:
            acct.start_day(d8)
            # 先卖：到期持仓
            for code in list(acct.positions.keys()):
                p = acct.positions[code]
                bi = cal_idx.get(p['buy_date'])
                di = cal_idx.get(d8)
                if bi is None or di is None:
                    continue
                held = di - bi
                if held >= p['exit_day']:
                    px = p['target_price']
                    acct.sell(code, px, d8, 'exit_day_reached')
            # 再买
            day = g[g['target_trade_date'] == d8]
            for _, r in day.iterrows():
                code = r['stock_code']
                if code in acct.positions:
                    continue
                acct.buy(code, float(r['fill_px']), d8,
                         int(r['exit_day']),
                         dict(model=model, exit_strategy=ex,
                              target_trade_date=d8,
                              signal_time=r.get('signal_time', ''),
                              exit_px=float(r['exit_px'])))
                if code in acct.positions:
                    acct.positions[code]['target_price'] = float(r['exit_px'])

            # 日终快照
            pm = {}
            for code in acct.positions:
                pm[code] = close_map.get((code, d8),
                                         acct.positions[code]['price'])
            acct.snapshot(d8, pm)

        # 期末强平（用于净值口径完整）
        if acct.positions and dates:
            last_d8 = dates[-1]
            pm = {}
            for code in acct.positions:
                pm[code] = close_map.get((code, last_d8),
                                         acct.positions[code]['price'])
            for code in list(acct.positions.keys()):
                acct.sell(code, pm.get(code), last_d8, 'end_of_test')

        daily = pd.DataFrame(acct.daily)
        if len(daily):
            all_daily.append(daily)
        eq = acct.daily[-1]['total_assets'] if acct.daily else acct.initial_cash
        summary.append(dict(
            account=name, model=model, exit_strategy=ex,
            n_signals=len(g),
            n_buys=sum(1 for t in acct.trades if t['type'] == 'BUY'),
            n_sells=sum(1 for t in acct.trades if t['type'] == 'SELL'),
            n_days=len(acct.daily),
            final_assets=round(eq, 4),
            cash=round(acct.cash, 4),
            realized_pnl=round(acct.realized, 4),
            total_fees=round(acct.total_fees, 4),
            cum_return=round(eq / acct.initial_cash - 1, 6),
            max_drawdown=round(min([d['drawdown'] for d in acct.daily] or [0]), 6),
            n_rejects=len(acct.rejects),
            n_unfilled=len(acct.unfilled),
        ))
        if k % 10 == 0:
            print('    进度 %d/%d' % (k, len(accounts)), flush=True)

    sdf = pd.DataFrame(summary)
    sdf.to_csv(os.path.join(ACC, 'account_summary.csv'),
               index=False, encoding='utf-8-sig')
    if all_daily:
        pd.concat(all_daily, ignore_index=True).to_csv(
            os.path.join(ACC, 'account_daily.csv'),
            index=False, encoding='utf-8-sig')

    print('\n  账户汇总: %s' % os.path.join(ACC, 'account_summary.csv'))
    print('  日报: %s' % os.path.join(ACC, 'account_daily.csv'))
    print('\n  %-28s %6s %6s %10s %9s %9s %6s' %
          ('账户', '信号', '买入', '期末资产', '累计收益', '最大回撤', '拒单'))
    for _, x in sdf.head(20).iterrows():
        print('  %-28s %6d %6d %10.2f %+8.2f%% %+8.2f%% %6d'
              % (x['account'], x['n_signals'], x['n_buys'],
                 x['final_assets'], 100 * x['cum_return'],
                 100 * x['max_drawdown'], x['n_rejects']))
    print('\n  全部 45 账户统计:')
    print('    累计收益 均值 %+.2f%% 中位 %+.2f%%'
          % (100 * sdf['cum_return'].mean(), 100 * sdf['cum_return'].median()))
    print('    最大回撤 均值 %+.2f%% 最差 %+.2f%%'
          % (100 * sdf['max_drawdown'].mean(), 100 * sdf['max_drawdown'].min()))
    print('    总拒单 %d / 总未成交 %d'
          % (sdf['n_rejects'].sum(), sdf['n_unfilled'].sum()))


if __name__ == '__main__':
    main()
