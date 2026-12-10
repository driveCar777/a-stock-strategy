# -*- coding: utf-8 -*-
"""阶段2第三步：5000 元账户模拟（价格驱动策略）

对 4 个策略分别做账户模拟：
  每天最多 2 只、一手限制、最低佣金 5 元、T+1、最长持仓 5 日
"""
import os
import sys
import pandas as pd
import numpy as np

WS = r'D:\DeepseekHarness\股票分析投资'
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, '.pylibs'))
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')

OUT = os.path.join(WS, 'research', 'output')

INIT = 5000.0
MAX_POS = 2
LOT = 100
COMM_RATE = 0.0001
COMM_MIN = 5.0
STAMP = 0.001
TRANS = 0.00001
SLIP = 0.001

t = pd.read_csv(os.path.join(OUT, 'price_strategy_trades.csv'),
                encoding='utf-8-sig', dtype={'code': str})
t['code'] = t['code'].astype(str).str.zfill(6)
t['date'] = t['date'].astype(str)
t['buy_day'] = t['date'].str.replace('-', '')
t['sell_day'] = t['sell_date'].astype(str)

print('交易记录: %d' % len(t))
print('策略: %s' % t['strategy'].unique().tolist())

# 按策略 × 买卖日 构造
trades_by_strat = {s: g for s, g in t.groupby('strategy')}


def buy_fee(amount):
    return max(amount * COMM_RATE, COMM_MIN) + amount * TRANS


def sell_fee(amount):
    return max(amount * COMM_RATE, COMM_MIN) + amount * TRANS + amount * STAMP


def run_account(sub, label):
    if not len(sub):
        return None
    # 按买入日分组
    by_buy = {d: g for d, g in sub.groupby('buy_day')}
    days = sorted(by_buy.keys())
    cash = INIT
    positions = []      # [{code, shares, buy_day, buy_px, cost, sell_day, sell_px}]
    trades = []
    equity = []
    all_days = sorted(set(days) | set(sub['sell_day'].astype(str).str.replace('-', '')))

    for d in all_days:
        # 先卖出今天该卖的
        keep = []
        for p in positions:
            if p['sell_day'] == d:
                gross = p['shares'] * p['sell_px'] * (1 - SLIP)
                fee = sell_fee(gross)
                net = gross - fee
                cash += net
                trades.append(dict(code=p['code'], buy_day=p['buy_day'],
                                   sell_day=d, buy_px=p['buy_px'], sell_px=p['sell_px'],
                                   shares=p['shares'], cost=p['cost'],
                                   proceeds=net, pnl=net - p['cost'],
                                   ret=(net - p['cost']) / p['cost']))
            else:
                keep.append(p)
        positions = keep
        # 再买入
        if d in by_buy and len(positions) < MAX_POS:
            for _, r in by_buy[d].iterrows():
                if len(positions) >= MAX_POS:
                    break
                px = r['buy_px'] * (1 + SLIP)
                budget = cash / max(1, MAX_POS - len(positions))
                lots = int(budget // (px * LOT))
                if lots <= 0:
                    continue
                shares = lots * LOT
                amt = shares * px
                fee = buy_fee(amt)
                if amt + fee > cash:
                    lots -= 1
                    if lots <= 0:
                        continue
                    shares = lots * LOT
                    amt = shares * px
                    fee = buy_fee(amt)
                cash -= (amt + fee)
                positions.append(dict(code=r['code'], shares=shares, buy_day=d,
                                      buy_px=px, cost=amt + fee,
                                      sell_day=r['sell_day'].replace('-', ''),
                                      sell_px=r['sell_px']))
        # 记录权益（用成本近似市值）
        mv = sum(p['cost'] for p in positions)
        equity.append(dict(day=d, cash=cash, mv=mv, equity=cash + mv))

    # 期末强制平仓
    for p in positions:
        gross = p['shares'] * p['sell_px'] * (1 - SLIP)
        net = gross - sell_fee(gross)
        cash += net
        trades.append(dict(code=p['code'], buy_day=p['buy_day'],
                           sell_day=p['sell_day'], buy_px=p['buy_px'],
                           sell_px=p['sell_px'], shares=p['shares'],
                           cost=p['cost'], proceeds=net, pnl=net - p['cost'],
                           ret=(net - p['cost']) / p['cost']))

    eq = pd.DataFrame(equity)
    final = cash
    tr = pd.DataFrame(trades)
    max_dd = (eq['equity'] / eq['equity'].cummax() - 1).min() if len(eq) else 0
    busy_days = (eq['mv'] > 0).sum() if len(eq) else 0
    return dict(strategy=label, final=round(final, 2),
                ret=round(final / INIT - 1, 4),
                n_trades=len(tr), win=round((tr['pnl'] > 0).mean(), 4) if len(tr) else 0,
                max_dd=round(max_dd, 4),
                days=len(eq), busy_days=int(busy_days),
                idle_days=int(len(eq) - busy_days))


print('\n' + '=' * 84)
print('5000 元账户模拟（2026 样本，价格驱动策略）')
print('=' * 84)
rows = []
for s, g in trades_by_strat.items():
    r = run_account(g, s)
    if r:
        rows.append(r)
        print('  %-16s 期末%8.2f  收益%+7.2f%%  交易%3d  胜率%5.1f%%  回撤%6.2f%%  持仓天%3d 空仓%3d'
              % (r['strategy'], r['final'], 100 * r['ret'], r['n_trades'],
                 100 * r['win'], 100 * r['max_dd'], r['busy_days'], r['idle_days']))

# 组合策略：三类新策略（按日期合并，优先A>B>C）
print('\n组合策略（A+B+C，按日期合并）')
comb = []
for d, g in t[t['strategy'] != 'OLD_开盘买'].groupby('buy_day'):
    # 优先顺序 A > B > C
    for pref in ['A_VWAP回归', 'B_突破回踩', 'C_强势延续']:
        sub = g[g['strategy'] == pref]
        for _, r in sub.iterrows():
            comb.append(r)
            break   # 每天每策略最多取1只
comb = pd.DataFrame(comb)
if len(comb):
    r = run_account(comb, 'COMBO_ABC')
    if r:
        rows.append(r)
        print('  %-16s 期末%8.2f  收益%+7.2f%%  交易%3d  胜率%5.1f%%  回撤%6.2f%%'
              % (r['strategy'], r['final'], 100 * r['ret'], r['n_trades'],
                 100 * r['win'], 100 * r['max_dd']))

pd.DataFrame(rows).to_csv(os.path.join(OUT, 'price_strategy_account.csv'),
                          index=False, encoding='utf-8-sig')
print('\n已保存 price_strategy_account.csv')
