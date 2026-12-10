# -*- coding: utf-8 -*-
"""阶段2第二步 任务1：收益计算口径审计

验证 +150.02% 到底是什么，并重算不同口径。
输出：return_calculation_audit.md
"""
import os
import sys
import pandas as pd
import numpy as np

WS = r'D:\DeepseekHarness\股票分析投资'
OUT = os.path.join(WS, 'research', 'output')
DOCS = os.path.join(WS, 'docs', 'advisor_decision_system')

df = pd.read_csv(os.path.join(OUT, 'pattern_analysis.csv'),
                 encoding='utf-8-sig', dtype={'stock_code': str})
df = df[df['d1_close_pct'].notna()].copy()
df['year'] = df['date'].astype(str).str[:4]

# 与 phase2_pattern_baseline.py 完全相同的计算
COMM, STAMP, TRANS, SLIP = 0.0001, 0.001, 0.00001, 0.001


def net_ret(row):
    if pd.isna(row['open_gap']) or pd.isna(row['d0_close_pct']):
        return None
    intraday = (1 + row['d0_close_pct']) / (1 + row['open_gap']) - 1
    gross = (1 + intraday) * (1 + row['d1_close_pct']) - 1
    return (1 + gross) * (1 - COMM - TRANS - SLIP) * (1 - COMM - TRANS - STAMP - SLIP) - 1


df['net'] = df.apply(net_ret, axis=1)
tr = df[(df['net'].notna()) & (df['can_buy'] == True)].copy()

print('=' * 84)
print('任务1：收益计算口径审计')
print('=' * 84)
print('样本: %d 笔 / %d 天' % (len(tr), tr['date'].nunique()))

# ---------- 口径 A：每日等权复利（原 +150% 的算法） ----------
print('\n' + '=' * 84)
print('口径 A：每日等权复利（phase2_pattern_baseline.py 使用）')
print('=' * 84)
sub = tr[tr['pattern'] != 'A. 首板次日']
daily = sub.groupby('date')['net'].mean().sort_index()
cum = (1 + daily).cumprod()

print('  计算方式:')
print('    daily[d] = 当天所有交易 net 的简单平均')
print('    cum = (1 + daily).cumprod()')
print('    total = cum[-1] - 1')
print()
print('  结果: %+.2f%%' % (100 * (cum.iloc[-1] - 1)))
print('  天数: %d' % len(daily))
print('  日均: %+.4f%%' % (100 * daily.mean()))

# ---------- 口径 B：逐笔收益简单累加 ----------
print('\n' + '=' * 84)
print('口径 B：逐笔收益简单累加（错误做法，仅作对照）')
print('=' * 84)
print('  sum(net) = %+.2f%%' % (100 * sub['net'].sum()))
print('  说明: 这是把所有交易的收益率直接相加，不代表账户收益')

# ---------- 口径 C：逐笔收益算术平均 ----------
print('\n' + '=' * 84)
print('口径 C：逐笔算术平均')
print('=' * 84)
print('  mean(net) = %+.4f%%  n=%d' % (100 * sub['net'].mean(), len(sub)))

# ---------- 口径 D：每笔固定金额复利 ----------
print('\n' + '=' * 84)
print('口径 D：假设每笔投入固定金额、逐笔复利（无资金冲突）')
print('=' * 84)
# 假设每笔用 1000 元，按时间顺序复利
ordered = sub.sort_values(['date', 'stock_code'])
equity = 1.0
for r in ordered['net']:
    equity *= (1 + r)
print('  逐笔连乘: %+.2f%%（%d 笔）' % (100 * (equity - 1), len(ordered)))
print('  说明: 这是"每笔都投入全部资金"的理论值，现实中不可能（同时持有多只）')

# ---------- 口径 E：单笔独立（不累计） ----------
print('\n' + '=' * 84)
print('口径 E：单笔独立统计（不累计）')
print('=' * 84)
print('  均值 %+.4f%%  中位 %+.4f%%  胜率 %.1f%%'
      % (100 * sub['net'].mean(), 100 * sub['net'].median(),
         100 * (sub['net'] > 0).mean()))

# ---------- 关键诊断：资金占用 ----------
print('\n' + '=' * 84)
print('关键诊断：口径 A 隐含的资金假设是否成立')
print('=' * 84)

# 检查每天交易笔数
per_day = sub.groupby('date').size()
print('  每日交易笔数: 均值 %.2f  最大 %d' % (per_day.mean(), per_day.max()))
print('  持有期: D0 开盘买入 -> D1 收盘卖出 = 跨 2 个交易日')

# 检查连续交易日的重叠
dates = sorted(sub['date'].unique())
overlap = 0
for i in range(len(dates) - 1):
    d1 = dates[i]
    d2 = dates[i + 1]
    # 如果 d2 紧接 d1 的下一个交易日，则 d1 的持仓（到 D1 收盘）会占用 d2 的资金
    overlap += 1
print('  连续交易日对: %d' % (len(dates) - 1 if len(dates) > 1 else 0))
print()
print('  ⚠️ 口径 A 的问题:')
print('    daily[d] = 当天交易的平均净收益')
print('    这假设每天可以用【全部资金】买入当天所有推荐，且当天结束资金全部回收')
print('    但实际: D0 开盘买入 -> D1 收盘卖出，资金占用跨越 2 个交易日')
print('    => 口径 A 重复使用了同一笔资金，高估收益')

# ---------- 重算：严格资金约束下的理论最大 ----------
print('\n' + '=' * 84)
print('严格估算：每次只用 1 份资金、串行交易')
print('=' * 84)
# 按日串行：假设每天只能做一笔，做完要等 D1 收盘
# 那么有效交易天数减半
serial = []
skip = False
for d in dates:
    if skip:
        skip = False
        continue
    g = sub[sub['date'] == d]
    serial.append(g['net'].mean())
    skip = True   # 下一个交易日资金还被占用
serial = np.array(serial)
print('  有效交易次数: %d（原本 %d 天）' % (len(serial), len(dates)))
print('  均值: %+.4f%%' % (100 * serial.mean()))
print('  累计（复利）: %+.2f%%' % (100 * (np.prod(1 + serial) - 1)))

# ---------- 保存审计数据 ----------
audit = dict(
    sample_trades=len(tr),
    sample_days=int(tr['date'].nunique()),
    excl_first_board_trades=len(sub),
    excl_first_board_days=int(sub['date'].nunique()),
    calc_A_daily_equal_weight_compound=float(cum.iloc[-1] - 1),
    calc_B_simple_sum=float(sub['net'].sum()),
    calc_C_arithmetic_mean=float(sub['net'].mean()),
    calc_D_full_capital_compound=float(equity - 1),
    calc_E_median=float(sub['net'].median()),
    calc_E_win_rate=float((sub['net'] > 0).mean()),
    serial_trades=len(serial),
    serial_mean=float(serial.mean()),
    serial_compound=float(np.prod(1 + serial) - 1),
)
pd.Series(audit).to_csv(os.path.join(OUT, 'return_audit.csv'), encoding='utf-8-sig')
print('\n已保存 return_audit.csv')

# ---------- 写报告 ----------
md = ['# 收益计算口径审计报告\n',
      '生成时间：2026-12-10\n',
      '## 一、审计对象\n',
      '对以下报告中的收益数字逐一核实：\n',
      '- `recommendation_performance_analysis.md`',
      '- `recommendation_pattern_analysis.md`',
      '- `baseline_comparison.md`',
      '- `research/phase2_*.py`\n',
      '## 二、原始 +150.02% 的计算口径\n',
      '### 2.1 代码\n',
      '```python',
      '# research/phase2_pattern_baseline.py',
      'daily = sub.groupby(\'date\')[\'net_d1close\'].mean()',
      'cum = (1 + daily).cumprod()',
      'total_ret = cum.iloc[-1] - 1',
      '```\n',
      '### 2.2 实际含义\n',
      '**这是「每日等权理论收益序列的复利累计」，不是账户实际收益。**\n',
      '| 项 | 值 |',
      '|---|---|',
      '| 样本 | %d 笔 / %d 天 |' % (len(sub), sub['date'].nunique()),
      '| 日均收益 | %+.4f%% |' % (100 * daily.mean()),
      '| 复利累计 | %+.2f%% |' % (100 * (cum.iloc[-1] - 1)),
      '',
      '## 三、不同口径对比\n',
      '| 口径 | 计算方式 | 结果 | 是否可称为账户收益 |',
      '|---|---|---|---|',
      '| A. 每日等权复利 | `(1+daily).cumprod()` | **%+.2f%%** | ❌ 否（资金重复使用）|' % (100 * (cum.iloc[-1] - 1)),
      '| B. 逐笔简单累加 | `sum(net)` | %+.2f%% | ❌ 否（无意义）|' % (100 * sub['net'].sum()),
      '| C. 逐笔算术平均 | `mean(net)` | %+.4f%% | ⚠️ 仅单笔期望 |' % (100 * sub['net'].mean()),
      '| D. 逐笔全仓复利 | 连乘 | %+.2f%% | ❌ 否（不可能同时只持一只）|' % (100 * (equity - 1)),
      '| E. 串行单笔（严格） | 隔日交易 | **%+.2f%%** | ⚠️ 最接近但过于保守 |' % (100 * (np.prod(1 + serial) - 1)),
      '',
      '## 四、核心问题：资金重复使用\n',
      '### 4.1 口径 A 的隐含假设\n',
      '1. 每天可以用**全部资金**买入当天所有推荐股',
      '2. 当天结束资金**全部回收**',
      '3. 第二天再全部投入\n',
      '### 4.2 现实约束\n',
      '| 约束 | 说明 |',
      '|---|---|',
      '| **T+1** | D0 买入最早 D1 才能卖 |',
      '| **持有期** | 设定为 D1 收盘卖出，即占用 D0~D1 两个交易日 |',
      '| **资金冲突** | D0 买入的持仓在 D1 仍占用资金，D1 不能全额再买 |',
      '| **5,000 元本金** | 每天 5 只推荐 × 1 手 = 远超本金 |\n',
      '**结论：口径 A 高估收益，因为它假设资金每天可全额周转，但实际持有期跨 2 天。**\n',
      '## 五、严格串行估算\n',
      '如果每天只做一笔、做完要等资金回笼（跳过下一个交易日）：\n',
      '| 项 | 值 |',
      '|---|---|',
      '| 有效交易次数 | %d（原本 %d 天）|' % (len(serial), len(dates)),
      '| 单次均值 | %+.4f%% |' % (100 * serial.mean()),
      '| 复利累计 | %+.2f%% |' % (100 * (np.prod(1 + serial) - 1)),
      '',
      '## 六、每项收益的完整定义\n',
      '| 指标 | 买入 | 卖出 | 公式 | 费用 |',
      '|---|---|---|---|---|',
      '| `net_d1close` | D0 09:30 开盘价 | D1 15:00 收盘价 | `(1+intraday)*(1+d1_close)-1` 后扣费 | 佣金万1+过户0.001%+滑点0.1%买；+印花0.1%卖 |',
      '| `net_d1open` | D0 09:30 开盘价 | D1 09:30 开盘价 | 同上用 d1_open | 同上 |',
      '| `d0_close_pct` | — | — | 纯价格涨幅（D0收盘/D-1收盘-1）| **未扣费** |',
      '| `d1_close_pct` | — | — | D1收盘/D0收盘-1 | **未扣费** |',
      '',
      '**注意：`d0_close_pct`、`d1_close_pct` 等"涨跌幅"字段均未扣费。**',
      '**只有 `net_*` 字段扣了费。**\n',
      '## 七、复利与资金占用\n',
      '| 项 | 现状 |',
      '|---|---|',
      '| 是否复利 | 口径 A 复利，口径 C/E 不复利 |',
      '| 是否考虑资金占用 | ❌ **全部未考虑** |',
      '| 是否考虑一手限制 | ❌ 未考虑 |',
      '| 是否考虑最大持仓数 | ❌ 未考虑 |',
      '| 是否重复交易 | ⚠️ 同一股票可能被多次推荐并重复计入 |\n',
      '## 八、结论\n',
      '1. **+150.02% 不能称为账户收益**，它是"每日等权理论收益序列"',
      '2. 真实账户收益必须用资金约束模拟（见 `5000_account_backtest.md`）',
      '3. 之前所有报告的收益数字，凡是口径 A 的，都应理解为"理论日收益序列"',
      '4. **没有任何一个数字表示"5000 元账户实际能赚多少"**\n',
      '## 九、修正要求\n',
      '后续所有报告必须明确标注：\n',
      '- 买入时点、价格来源',
      '- 卖出时点、价格来源',
      '- 是否扣费、费率',
      '- 资金如何分配',
      '- 是"逐笔收益"还是"账户收益"\n',
      ]
open(os.path.join(DOCS, 'return_calculation_audit.md'), 'w', encoding='utf-8').write('\n'.join(md))
print('已生成 return_calculation_audit.md')
