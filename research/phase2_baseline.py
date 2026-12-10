# -*- coding: utf-8 -*-
"""阶段2 第四步：基准对照 + 可买入性过滤

对照方案（全部使用同一批样本、同一买入约束、同一成本）：
  A. 全部推荐等权（每天所有推荐都买，资金均分）
  B. 每天选最强 1 只（按可解释评分排序）
  C. 每天选最强 2 只
  D. 随机选 1 只（固定随机种子，模拟对照）

买入约束：
  * 09:30 开盘价买入（用 o930）
  * 若开盘即涨停（无法买入）→ 记录为未成交，收益=0，不计入盈利
  * 滑点 0.1%，佣金万1（最低5元），印花税卖出 0.1%，过户费 0.001%
  * T+1：D0 买入，最早 D1 卖
  * 卖出：D1 开盘卖出（保守假设）

严禁：
  * 用 D0 收盘价买入（那是未来数据）
  * 用最高价卖出
"""
import os
import sys
import numpy as np
import pandas as pd

WS = r'D:\DeepseekHarness\股票分析投资'
OUT = os.path.join(WS, 'research', 'output')

df = pd.read_csv(os.path.join(OUT, 'recommendation_performance_dataset.csv'),
                 encoding='utf-8-sig')
df['date'] = df['recommendation_date'].astype(str)
df = df[df['d0_close_pct'].notna()].copy()
print('有效记录: %d' % len(df))
print('日期范围: %s ~ %s' % (df['date'].min(), df['date'].max()))

# ---------- 交易成本 ----------
COMMISSION_RATE = 0.0001     # 万1
COMMISSION_MIN = 5.0
STAMP_RATE = 0.001           # 卖出印花税
TRANSFER_RATE = 0.00001      # 过户费
SLIPPAGE = 0.001             # 单边滑点 0.1%


def buy_cost_ratio():
    return COMMISSION_RATE + TRANSFER_RATE + SLIPPAGE


def sell_cost_ratio():
    return COMMISSION_RATE + TRANSFER_RATE + STAMP_RATE + SLIPPAGE


# ---------- 判断能否买入 ----------
def can_buy(row):
    """开盘即涨停 -> 买不进"""
    if pd.isna(row['open_gap']) or pd.isna(row['limit_ratio']):
        return None
    # 开盘价距离涨停价 < 0.5% 视为一字/接近一字，买不进
    if row['open_gap'] >= row['limit_ratio'] - 0.005:
        return False
    return True


df['can_buy'] = df.apply(can_buy, axis=1)
print('\n可买入性:')
print('  可买入  : %d' % (df['can_buy'] == True).sum())
print('  买不进  : %d' % (df['can_buy'] == False).sum())
print('  未知    : %d' % df['can_buy'].isna().sum())

# ---------- 交易收益（T+1：D0 开盘买入 -> D1 开盘卖出）----------
# 关键：毛收益 = D1开盘 / D0开盘 - 1
#              = (D0收盘/D0开盘) × (D1开盘/D0收盘) - 1
# 必须包含 D0 盘中涨幅，否则严重低估
df['d1_open_pct'] = df['d1_open_pct'].fillna(df['d1_close_pct'])

# D0 盘中：close/open - 1
df['d0_intraday'] = (1 + df['d0_close_pct']) / (1 + df['open_gap']) - 1

# 毛收益（开盘买、次日开盘卖）
df['gross_ret'] = (1 + df['d0_intraday']) * (1 + df['d1_open_pct']) - 1

# 扣费后
df['ret_t1_open'] = (1 + df['gross_ret']) * (1 - buy_cost_ratio()) * (1 - sell_cost_ratio()) - 1

print('\n交易收益（D0开盘买 -> D1开盘卖）:')
valid_trade = df[(df['can_buy'] == True) & df['ret_t1_open'].notna()]
print('  可交易样本: %d' % len(valid_trade))
print('  毛收益  均值: %+.2f%%  中位: %+.2f%%  胜率: %.1f%%'
      % (100 * valid_trade['gross_ret'].mean(),
         100 * valid_trade['gross_ret'].median(),
         100 * (valid_trade['gross_ret'] > 0).mean()))
print('  扣费后  均值: %+.2f%%  中位: %+.2f%%  胜率: %.1f%%'
      % (100 * valid_trade['ret_t1_open'].mean(),
         100 * valid_trade['ret_t1_open'].median(),
         100 * (valid_trade['ret_t1_open'] > 0).mean()))
print('  成本拖累: %.2f%%/笔' % (100 * (valid_trade['gross_ret'].mean()
                                       - valid_trade['ret_t1_open'].mean())))

# ---------- 可解释评分（用于选股排序）----------
# 只用决策时点可用的信息：竞价涨幅、昨日涨跌幅、开盘涨幅
# 不含任何未来数据
def score_row(row):
    s = 0.0
    # 竞价涨幅：3%-9.5% 最优（基于前面的分档结果）
    g = row['auction_gap']
    if pd.notna(g):
        if 0.03 <= g < 0.095:
            s += 3
        elif g >= 0.095:
            s += 1      # 太高可能买不进
        elif 0 <= g < 0.03:
            s += 1
        elif g < -0.03:
            s -= 3      # 严重低开
    # 昨日涨停：二板接力
    p = row['prev_pct']
    if pd.notna(p):
        if p >= 0.095:
            s += 2
        elif p <= -0.05:
            s += 1      # 反包
    return s


df['score'] = df.apply(score_row, axis=1)

print('\n评分分布:')
print(df['score'].value_counts().sort_index().to_string())

# ---------- 基准对照 ----------
print('\n' + '=' * 84)
print('基准对照')
print('=' * 84)

# 只在可交易样本上做
tr = df[(df['can_buy'] == True) & df['ret_t1_open'].notna()].copy()
print('对照组样本池: %d 条，%d 个交易日' % (len(tr), tr['date'].nunique()))


def daily_stat(sub, label):
    """按日计算：等权收益、胜率"""
    daily = sub.groupby('date')['ret_t1_open'].mean()
    return dict(label=label, n_trades=len(sub), n_days=len(daily),
                mean_ret=daily.mean(), median_ret=daily.median(),
                win_rate=(daily > 0).mean(),
                total_ret=(1 + daily).prod() - 1,
                max_dd=((1 + daily).cumprod() / (1 + daily).cumprod().cummax() - 1).min())


results = []
# A. 全部
results.append(daily_stat(tr, 'A. 全部买入'))
# B. 每天最强 1 只
top1 = tr.sort_values('score', ascending=False).groupby('date').head(1)
results.append(daily_stat(top1, 'B. 每天选1只'))
# C. 每天最强 2 只
top2 = tr.sort_values('score', ascending=False).groupby('date').head(2)
results.append(daily_stat(top2, 'C. 每天选2只'))
# D. 随机 1 只
rng = np.random.default_rng(42)
rand1 = tr.sample(frac=1, random_state=42).groupby('date').head(1)
results.append(daily_stat(rand1, 'D. 随机选1只'))

print('\n  %-16s %6s %6s %10s %10s %8s %10s %10s' %
      ('方案', '交易数', '天数', '日均收益', '中位收益', '日胜率', '累计收益', '最大回撤'))
for r in results:
    print('  %-16s %6d %6d %+9.2f%% %+9.2f%% %7.1f%% %+9.2f%% %9.2f%%'
          % (r['label'], r['n_trades'], r['n_days'],
             100 * r['mean_ret'], 100 * r['median_ret'],
             100 * r['win_rate'], 100 * r['total_ret'], 100 * r['max_dd']))

# ---------- 分组：能否买入的差异 ----------
print('\n' + '=' * 84)
print('买不进 vs 买得进 的表现差异')
print('=' * 84)
for flag, label in [(False, '开盘涨停买不进'), (True, '可买入')]:
    g = df[df['can_buy'] == flag]
    if not len(g):
        continue
    print('  %-14s n=%3d  D0均值%+7.2f%%  D0涨停率%5.1f%%  D1均值%+7.2f%%'
          % (label, len(g), 100 * g['d0_close_pct'].mean(),
             100 * g['d0_touch_limit'].mean(),
             100 * g['d1_close_pct'].mean() if g['d1_close_pct'].notna().any() else 0))

# ---------- 保存 ----------
p = os.path.join(OUT, 'baseline_comparison.csv')
pd.DataFrame(results).to_csv(p, index=False, encoding='utf-8-sig')
print('\n已保存: %s' % p)
df.to_csv(os.path.join(OUT, 'dataset_with_score.csv'), index=False, encoding='utf-8-sig')
