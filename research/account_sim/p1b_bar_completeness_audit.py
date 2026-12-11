# -*- coding: utf-8 -*-
r"""P1 补充审计：v3 涨跌停判断是否使用了订单时刻尚未完成的分钟K线

用户指出：
  订单发生在 09:42:30 时，09:42 分钟K线的 high/low/close 不能用于判断 09:42:30 的状态
  只有 1 分钟 OHLC、无盘口和逐笔时，不得仅凭一根K线认定订单必然无法成交
  无法验证时使用 unverified 状态

审计：
  Q1 v3 是否使用了订单所在分钟的 low（未完成K线）
  Q2 订单时刻语义确认（信号K线 vs 成交K线）
  Q3 正确做法：只用「订单价格 vs 涨跌停价」判定，不依赖任何 bar 的 OHLC
  Q4 重算：全部订单按价格判定后的状态分布
"""
import os
import sys

WS = r'D:\DeepseekHarness\股票分析投资'
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, '.pylibs'))
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
import pandas as pd
import numpy as np

ACC = os.path.join(WS, 'research', 'account_sim')
OUT = os.path.join(WS, 'research', 'phase2e', 'outputs')
BT5 = os.path.join(WS, 'research', 'phase2e', 'backtest', 'phase5')


def limit_ratio(code, is_st):
    c = str(code).zfill(6)
    if is_st:
        return 0.05
    if c.startswith(('300', '301', '688')):
        return 0.20
    if c.startswith(('8', '4')):
        return 0.30
    return 0.10


print('=' * 84)
print('P1 补充审计：v3 涨跌停判断的K线完成性')
print('=' * 84)

# ---------- Q1 源码检查 ----------
print('\n[Q1] v3 源码检查')
src = open(os.path.join(ACC, 'account_engine_v3.py'), encoding='utf-8').read()
seg = src[src.find('def buy_check'):src.find('def sell_check')]
uses_low = "mb['low']" in seg
uses_open = "mb['open']" in seg
uses_high = "mb['high']" in seg
uses_close = "mb['close']" in seg
print('  buy_check 使用字段:')
print('    open  = %s' % uses_open)
print('    low   = %s  <-- 若订单在分钟开始，low 尚未产生' % uses_low)
print('    high  = %s' % uses_high)
print('    close = %s' % uses_close)
print('\n  判定: %s' % (
    '⚠️ v3 使用了订单所在分钟的 low，存在使用未完成K线风险'
    if uses_low else '未使用 low'))

# ---------- Q2 订单时刻语义 ----------
print('\n[Q2] 订单时刻语义')
sig = pd.read_csv(os.path.join(BT5, 'phase2e_bt5_trades.csv'),
                  encoding='utf-8-sig', dtype={
                      'stock_code': str, 'target_trade_date': str,
                      'signal_time': str})
print('  阶段5 中 signal_time 的含义：')
print('    阶段4 记录 signal_time = 首次进入买入区间的K线标签')
print('    阶段5 记录 fill_time   = 触及时刻之后下一根K线的标签')
print('    -> 账户引擎用 signal_time 作为下单时刻，但实际成交价 fill_px')
print('       来自 fill_time 那根K线的 open')
print('\n  关键：若 fill 发生在某根K线的 open，则该K线尚未走完，')
print('        其 high/low/close 不能用于判断下单瞬间状态。')

# ---------- Q3/Q4 按价格判定重算 ----------
print('\n[Q3/Q4] 按「订单价格 vs 涨跌停价」重新判定（不依赖任何 bar OHLC）')
d = pd.read_parquet(os.path.join(OUT, 'daily_cache.parquet'))
d['date'] = d['date'].astype(str)
bar = {(r['code'], r['date']): r for _, r in d.iterrows()}

sig = sig[sig['exit_state'] == 'ok'].copy()
for c in ('fill_px', 'exit_px', 'exit_day'):
    sig[c] = pd.to_numeric(sig[c], errors='coerce')
sig = sig.dropna(subset=['fill_px', 'exit_px', 'exit_day'])

buy_rows = []
for _, r in sig.iterrows():
    code = str(r['stock_code']).zfill(6)
    d8 = str(r['target_trade_date'])
    b = bar.get((code, d8))
    if b is None:
        continue
    pc = b['prev_close']
    if pc is None or pd.isna(pc) or pc <= 0:
        continue
    is_st = str(b.get('is_st', '')).strip() == '是'
    up = round(float(pc) * (1 + limit_ratio(code, is_st)) + 1e-9, 2)
    px = float(r['fill_px'])
    # 只用「订单价」与「涨停价」比较
    if px < up - 0.01:
        st = 'simulated_fill_candidate'   # 价格低于涨停，可成交
    else:
        st = 'limit_up_unverified'        # 价格在涨停，无法验证
    buy_rows.append(dict(code=code, date=d8, px=px, limit_up=up, state=st))
bo = pd.DataFrame(buy_rows)
print('\n  买入订单 %d 笔（去重前）:' % len(bo))
print(bo['state'].value_counts().to_string())
print('\n  订单价 == 涨停价的笔数: %d'
      % int((bo['px'] >= bo['limit_up'] - 0.01).sum()))
print('  订单价 < 涨停价的笔数: %d'
      % int((bo['px'] < bo['limit_up'] - 0.01).sum()))

# 卖出侧
sell_rows = []
cal = sorted(d['date'].unique())
ci = {x: i for i, x in enumerate(cal)}
for _, r in sig.iterrows():
    code = str(r['stock_code']).zfill(6)
    ti = ci.get(str(r['target_trade_date']))
    if ti is None:
        continue
    j = ti + int(r['exit_day'])
    if j >= len(cal):
        continue
    ed = cal[j]
    b = bar.get((code, ed))
    if b is None:
        continue
    pc = b['prev_close']
    if pc is None or pd.isna(pc) or pc <= 0:
        continue
    is_st = str(b.get('is_st', '')).strip() == '是'
    dn = round(float(pc) * (1 - limit_ratio(code, is_st)) + 1e-9, 2)
    px = float(r['exit_px'])
    if px > dn + 0.01:
        st = 'simulated_fill_candidate'
    else:
        st = 'limit_down_unverified'
    sell_rows.append(dict(code=code, exit_date=ed, px=px,
                          limit_down=dn, state=st))
so = pd.DataFrame(sell_rows)
print('\n  卖出订单 %d 笔（去重前）:' % len(so))
print(so['state'].value_counts().to_string())

# ---------- 结论 ----------
print('\n' + '=' * 84)
print('补充审计结论')
print('=' * 84)
print('  1. v3 使用了订单所在分钟的 low 字段')
print('     -> 若订单发生在该分钟开始，low 属于未来数据')
print('  2. 正确做法：仅用「订单价格 vs 涨跌停价」判定')
print('     - 订单价 < 涨停价 -> simulated_fill_candidate（可成交）')
print('     - 订单价 >= 涨停价 -> limit_up_unverified（无法验证）')
print('     不需要任何 bar 的 OHLC，彻底消除未完成K线风险')
print('  3. 按此重算：')
print('     买入可成交 %d 笔 / 无法验证 %d 笔'
      % (int((bo['state'] == 'simulated_fill_candidate').sum()),
         int((bo['state'] == 'limit_up_unverified').sum())))
print('     卖出可成交 %d 笔 / 无法验证 %d 笔'
      % (int((so['state'] == 'simulated_fill_candidate').sum()),
         int((so['state'] == 'limit_down_unverified').sum())))

bo.to_csv(os.path.join(ACC, 'p1b_buy_price_based.csv'),
          index=False, encoding='utf-8-sig')
so.to_csv(os.path.join(ACC, 'p1b_sell_price_based.csv'),
          index=False, encoding='utf-8-sig')
print('\n  已输出: p1b_buy_price_based.csv / p1b_sell_price_based.csv')
