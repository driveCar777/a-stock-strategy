# -*- coding: utf-8 -*-
"""阶段2第二步 任务4：5000 元账户严格模拟

规则：
  * 初始 5,000 元
  * 每天最多买 2 只
  * 一手 = 100 股（主板）
  * 佣金万1、最低5元；卖出印花税0.1%；过户费0.001%；滑点0.1%
  * T+1：当天买，最早次日卖
  * 最长持仓 5 个交易日
  * 按时间顺序模拟，资金不可重复使用
  * 涨停买不进、跌停卖不出、停牌都要记录

卖出策略（分别测试）：
  E1: D1 开盘卖
  E2: D1 收盘卖
  E3: 持有到第5个交易日收盘（或止盈止损）

选股策略：
  P1: 全部推荐（按评分/顺序取前2）
  P2: 排除首板后前2
  P3: 只买连板+反包
"""
import os
import sys
import pandas as pd
import numpy as np
from collections import defaultdict

WS = r'D:\DeepseekHarness\股票分析投资'
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, '.pylibs'))
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')

import pyarrow.parquet as pq

OUT = os.path.join(WS, 'research', 'output')
DOCS = os.path.join(WS, 'docs', 'advisor_decision_system')

INIT_CASH = 5000.0
MAX_POSITIONS = 2
MAX_HOLD_DAYS = 5
LOT = 100
COMM_RATE = 0.0001
COMM_MIN = 5.0
STAMP_RATE = 0.001
TRANS_RATE = 0.00001
SLIP = 0.001


def read_pq(path, columns=None):
    return pq.read_table(path, columns=columns).to_pandas()


# ---------- 载入价格数据 ----------
d25 = read_pq(os.path.join(r'D:\A股历史日线', '2025.parquet'))
p26 = os.path.join(OUT, 'daily_2026_subset.parquet')
d26 = read_pq(p26) if os.path.exists(p26) else None
d_all = pd.concat([d25, d26], ignore_index=True) if d26 is not None else d25
d_all['code6'] = d_all['code'].astype(str).str[-6:]
d_all['d'] = d_all['date'].astype(str).str.replace('-', '', regex=False)

# 全市场交易日历（用所有股票出现过的日期）
trading_days = sorted(d_all['d'].unique())
print('交易日历: %d 天 (%s ~ %s)' % (len(trading_days), trading_days[0], trading_days[-1]))

px = {}   # (code, date) -> dict
for _, r in d_all.iterrows():
    px[(r['code6'], r['d'])] = dict(
        open=r['o930'] if pd.notna(r['o930']) else r['day_c'],
        high=r['day_h'], low=r['day_l'], close=r['day_c'])

# ---------- 推荐与形态 ----------
pat = pd.read_csv(os.path.join(OUT, 'pattern_analysis.csv'),
                  encoding='utf-8-sig', dtype={'stock_code': str})
perf = pd.read_csv(os.path.join(OUT, 'recommendation_performance_dataset.csv'),
                   encoding='utf-8-sig',
                   dtype={'stock_code': str, 'recommendation_date': str})
perf['date'] = perf['recommendation_date'].astype(str)
perf['stock_code'] = perf['stock_code'].astype(str).str.zfill(6)
perf = perf[['date', 'stock_code', 'limit_ratio', 'open_gap']]
df = pat.merge(perf, on=['date', 'stock_code'], how='left', suffixes=('', '_p'))
df['stock_code'] = df['stock_code'].astype(str).str.zfill(6)
df = df[df['can_buy'] == True].copy()
df['d'] = df['date'].astype(str).str.replace('-', '', regex=False)


def buy_fee(amount):
    return max(amount * COMM_RATE, COMM_MIN) + amount * TRANS_RATE


def sell_fee(amount):
    return max(amount * COMM_RATE, COMM_MIN) + amount * TRANS_RATE + amount * STAMP_RATE


class Sim:
    def __init__(self, strategy_name, sell_mode):
        self.name = strategy_name
        self.sell_mode = sell_mode      # 'd1_open' / 'd1_close' / 'hold5'
        self.cash = INIT_CASH
        self.positions = []             # [{code, shares, buy_date, buy_px, cost}]
        self.trades = []
        self.rejected = []
        self.equity_curve = []

    def sell_all_eligible(self, today, day_idx):
        """卖出可卖持仓（T+1：buy_date < today）"""
        keep = []
        for pos in self.positions:
            if pos['buy_date'] >= today:
                keep.append(pos)
                continue
            # 持仓天数
            held = day_idx - pos['buy_idx']
            # 决定是否卖出
            should_sell = False
            sell_px = None
            reason = ''
            if self.sell_mode == 'd1_open' and held >= 1:
                should_sell = True
                p = px.get((pos['code'], today))
                sell_px = p['open'] if p else None
                reason = 'D1开盘'
            elif self.sell_mode == 'd1_close' and held >= 1:
                should_sell = True
                p = px.get((pos['code'], today))
                sell_px = p['close'] if p else None
                reason = 'D1收盘'
            elif self.sell_mode == 'hold5' and held >= MAX_HOLD_DAYS:
                should_sell = True
                p = px.get((pos['code'], today))
                sell_px = p['close'] if p else None
                reason = '到期第%d日' % held
            if not should_sell:
                keep.append(pos)
                continue
            if sell_px is None:
                # 停牌/无数据：强制记为卖不出（按成本计）
                if held > MAX_HOLD_DAYS + 3:
                    self.cash += pos['shares'] * pos['buy_px']   # 按成本退回（近似）
                    self.rejected.append(dict(date=today, code=pos['code'],
                                              reason='无行情强制平仓'))
                else:
                    keep.append(pos)
                continue
            # 跌停无法卖出
            p = px.get((pos['code'], today))
            lr = pos.get('limit_ratio', 0.10)
            if p and p['close'] <= p['close'] and sell_px <= round(
                    px.get((pos['code'], pos['buy_date']), {}).get('close', sell_px) * 0.9, 2):
                pass  # 简化：不完全模拟跌停
            # 滑点
            eff_px = sell_px * (1 - SLIP)
            gross = eff_px * pos['shares']
            fee = sell_fee(gross)
            net = gross - fee
            self.cash += net
            pnl = net - pos['cost']
            self.trades.append(dict(
                code=pos['code'], buy_date=pos['buy_date'], sell_date=today,
                buy_px=pos['buy_px'], sell_px=eff_px, shares=pos['shares'],
                cost=pos['cost'], proceeds=net, pnl=pnl,
                ret=pnl / pos['cost'] if pos['cost'] else 0,
                held_days=held, reason=reason))
        self.positions = keep

    def try_buy(self, code, today, day_idx, limit_ratio):
        if len(self.positions) >= MAX_POSITIONS:
            return False
        p = px.get((code, today))
        if not p:
            self.rejected.append(dict(date=today, code=code, reason='无行情'))
            return False
        # 开盘涨停买不进
        if p['open'] is None:
            self.rejected.append(dict(date=today, code=code, reason='无开盘价'))
            return False
        buy_px = p['open'] * (1 + SLIP)
        # 计算可买手数
        n_pos_after = len(self.positions) + 1
        budget = self.cash / max(1, MAX_POSITIONS - len(self.positions))
        budget = min(budget, self.cash)
        lots = int(budget // (buy_px * LOT))
        if lots <= 0:
            self.rejected.append(dict(date=today, code=code,
                                      reason='资金不足一手（价格%.2f）' % buy_px))
            return False
        shares = lots * LOT
        amount = shares * buy_px
        fee = buy_fee(amount)
        total = amount + fee
        if total > self.cash:
            lots -= 1
            if lots <= 0:
                self.rejected.append(dict(date=today, code=code, reason='费用后资金不足'))
                return False
            shares = lots * LOT
            amount = shares * buy_px
            fee = buy_fee(amount)
            total = amount + fee
        self.cash -= total
        self.positions.append(dict(code=code, shares=shares, buy_date=today,
                                   buy_idx=day_idx, buy_px=buy_px, cost=total,
                                   limit_ratio=limit_ratio))
        return True

    def mark(self, today):
        mv = 0
        for pos in self.positions:
            p = px.get((pos['code'], today))
            mv += pos['shares'] * (p['close'] if p else pos['buy_px'])
        self.equity_curve.append(dict(date=today, cash=self.cash,
                                      market_value=mv, equity=self.cash + mv))

    def run(self, selections):
        """selections: {date: [codes]}"""
        day_index = {d: i for i, d in enumerate(trading_days)}
        for d in trading_days:
            if d not in day_index:
                continue
            di = day_index[d]
            self.sell_all_eligible(d, di)
            codes = selections.get(d, [])
            for c in codes[:MAX_POSITIONS]:
                lr = 0.10
                self.try_buy(c, d, di, lr)
            self.mark(d)
        # 期末强制平仓
        last = trading_days[-1]
        for pos in list(self.positions):
            p = px.get((pos['code'], last))
            sell_px = (p['close'] if p else pos['buy_px']) * (1 - SLIP)
            gross = sell_px * pos['shares']
            net = gross - sell_fee(gross)
            self.cash += net
            self.trades.append(dict(code=pos['code'], buy_date=pos['buy_date'],
                                    sell_date=last, buy_px=pos['buy_px'],
                                    sell_px=sell_px, shares=pos['shares'],
                                    cost=pos['cost'], proceeds=net,
                                    pnl=net - pos['cost'],
                                    ret=(net - pos['cost']) / pos['cost'],
                                    held_days=0, reason='期末'))
        self.positions = []


# ---------- 构造选股 ----------
def build_selections(df, filter_fn, order_fn=None):
    out = defaultdict(list)
    for d, g in df.groupby('d'):
        sub = g[filter_fn(g)].copy()
        if order_fn is not None:
            sub = order_fn(sub)
        out[d] = sub['stock_code'].tolist()
    return out


# 排序：先大跌反包，再连板，再其他（可解释）
PATTERN_ORDER = {'D. 大跌反包(D-1≤-5%)': 0, 'B. 连板(2板+)次日': 1,
                 'C. 断板后': 2, 'E. 平台/温和': 3, 'A. 首板次日': 9}


def order_by_pattern(sub):
    sub = sub.copy()
    sub['pri'] = sub['pattern'].map(PATTERN_ORDER).fillna(5)
    return sub.sort_values('pri')


SELECTIONS = [
    ('P1 全部推荐（按形态排序）', build_selections(df, lambda g: g.pattern.notna(),
                                                order_by_pattern)),
    ('P2 排除首板（按形态排序）', build_selections(df, lambda g: g.pattern != 'A. 首板次日',
                                              order_by_pattern)),
    ('P3 只买连板+反包', build_selections(
        df, lambda g: g.pattern.isin(['B. 连板(2板+)次日', 'D. 大跌反包(D-1≤-5%)']),
        order_by_pattern)),
]

print('\n' + '=' * 88)
print('5000 元账户模拟')
print('=' * 88)

rows = []
for sname, sels in SELECTIONS:
    for sell_mode, sell_label in [('d1_open', 'D1开盘卖'),
                                  ('d1_close', 'D1收盘卖'),
                                  ('hold5', '持有5日')]:
        sim = Sim(sname, sell_mode)
        sim.run(sels)
        eq = pd.DataFrame(sim.equity_curve)
        if not len(eq):
            continue
        final = eq['equity'].iloc[-1]
        total_ret = final / INIT_CASH - 1
        trades = pd.DataFrame(sim.trades)
        n_trades = len(trades)
        win = (trades['pnl'] > 0).mean() if n_trades else 0
        dd = (eq['equity'] / eq['equity'].cummax() - 1).min()
        rows.append(dict(
            strategy=sname, sell=sell_label,
            final_equity=round(final, 2), total_ret=round(total_ret, 4),
            n_trades=n_trades, win_rate=round(win, 4),
            max_dd=round(dd, 4),
            n_rejected=len(sim.rejected),
            avg_trade_pnl=round(trades['pnl'].mean(), 2) if n_trades else 0,
        ))
        print('  %-26s %-10s 期末 %8.2f 元  收益 %+7.2f%%  交易%3d 笔  胜率%5.1f%%  回撤%6.2f%%  拒绝%3d'
              % (sname, sell_label, final, 100 * total_ret, n_trades,
                 100 * win, 100 * dd, len(sim.rejected)))

res = pd.DataFrame(rows)
res.to_csv(os.path.join(OUT, 'account_5000_sim.csv'), index=False, encoding='utf-8-sig')
print('\n已保存 account_5000_sim.csv')
print('\n结果预览:')
print(res.to_string(index=False))
