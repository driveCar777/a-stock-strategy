# -*- coding: utf-8 -*-
r"""phase2e 阶段6：Walk-Forward 样本外验证

冻结规则：
  * 阶段2 五种入场模型不变
  * 阶段5 九种退出策略参数不变
  * 不重新选参数、不融合、不用 ML
  * 训练期仅作描述性基准（参数早已冻结）

窗口（运行前固定，按真实交易日顺序）：
  W1 test: 2025-05-01 ~ 2025-06-30   train: < 2025-05-01
  W2 test: 2025-07-01 ~ 2025-07-30   train: < 2025-07-01
  W3 test: 2026-10-26 ~ 2026-12-01   train: < 2026-10-26
"""
import os
import sys

WS = r'D:\DeepseekHarness\股票分析投资'
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, '.pylibs'))
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
import pandas as pd
import numpy as np

BT = os.path.join(WS, 'research', 'phase2e', 'backtest')
BT5 = os.path.join(BT, 'phase5')
BT6 = os.path.join(BT, 'phase6')
os.makedirs(BT6, exist_ok=True)

# ---- 固定窗口定义（运行前锁定）----
WINDOWS = [
    dict(id='W1', test_start='20250501', test_end='20250630',
         train_start='20250214', train_end='20250430',
         note='2025 中期'),
    dict(id='W2', test_start='20250701', test_end='20250730',
         train_start='20250214', train_end='20250630',
         note='2025 后期'),
    dict(id='W3', test_start='20261026', test_end='20261231',
         train_start='20250214', train_end='20250730',
         note='2026H2（日线为分钟聚合）'),
]

RNG = np.random.default_rng(20261211)


def load():
    d = pd.read_csv(os.path.join(BT5, 'phase2e_bt5_trades.csv'),
                    encoding='utf-8-sig', dtype={
                        'stock_code': str, 'target_trade_date': str})
    d['gross'] = pd.to_numeric(d['gross'], errors='coerce')
    return d


def stat_block(r):
    r = pd.Series(r).astype(float).dropna()
    if not len(r):
        return dict(n=0, mean=np.nan, median=np.nan, win=np.nan,
                    p25=np.nan, p75=np.nan, std=np.nan)
    wins = r[r > 0]
    losses = r[r <= 0]
    return dict(
        n=len(r), mean=float(r.mean()), median=float(r.median()),
        win=float((r > 0).mean()),
        p25=float(r.quantile(.25)), p75=float(r.quantile(.75)),
        std=float(r.std()),
        avg_win=float(wins.mean()) if len(wins) else np.nan,
        avg_loss=float(losses.mean()) if len(losses) else np.nan,
        pl=float(wins.mean() / abs(losses.mean())) if (len(wins) and len(losses)) else np.nan,
    )


def main():
    print('=' * 84)
    print('阶段6：Walk-Forward 样本外验证')
    print('=' * 84)
    d = load()
    print('  全样本: %d 行 (%d 入场 × 9 退出)' % (len(d), len(d) // 9))
    print('  唯一交易日: %d' % d['target_trade_date'].nunique())

    # 窗口表
    wr = []
    for w in WINDOWS:
        tr = d[(d['target_trade_date'] >= w['train_start']) &
               (d['target_trade_date'] <= w['train_end'])]
        te = d[(d['target_trade_date'] >= w['test_start']) &
               (d['target_trade_date'] <= w['test_end'])]
        wr.append(dict(
            window=w['id'], note=w['note'],
            train_range='%s~%s' % (w['train_start'], w['train_end']),
            test_range='%s~%s' % (w['test_start'], w['test_end']),
            train_trades=len(tr) // 9, test_trades=len(te) // 9,
            train_days=tr['target_trade_date'].nunique(),
            test_days=te['target_trade_date'].nunique(),
        ))
        # 标记 OOS
        d.loc[te.index, 'window'] = w['id']
    wdf = pd.DataFrame(wr)
    wdf.to_csv(os.path.join(BT6, 'phase6_windows.csv'),
               index=False, encoding='utf-8-sig')
    print('\n  窗口定义（运行前固定）:')
    print(wdf.to_string(index=False))

    oos = d[d['window'].notna()].copy()
    oos.to_csv(os.path.join(BT6, 'phase6_oos_trades.csv'),
               index=False, encoding='utf-8-sig')
    print('\n  OOS 记录: %d 行 / %d 入场' % (len(oos), len(oos) // 9))
    print('  OOS 交易日报: %d' % oos['target_trade_date'].nunique())
    print('  未被任何窗口覆盖: %d 行' % int(d['window'].isna().sum()))

    # ---------- 逐窗口 × 模型 × 退出 ----------
    rows = []
    for w in WINDOWS:
        sub = oos[oos['window'] == w['id']]
        for (m, ex), g in sub.groupby(['model', 'exit_strategy']):
            s = stat_block(g['gross'])
            rows.append(dict(window=w['id'], model=m, exit_strategy=ex,
                             n_stock=g['stock_code'].nunique(),
                             n_day=g['target_trade_date'].nunique(), **s))
    wsum = pd.DataFrame(rows)
    wsum.to_csv(os.path.join(BT6, 'phase6_by_window.csv'),
                index=False, encoding='utf-8-sig')

    # ---------- OOS 汇总（全窗口合并）----------
    rows = []
    for (m, ex), g in oos.groupby(['model', 'exit_strategy']):
        s = stat_block(g['gross'])
        rows.append(dict(model=m, exit_strategy=ex,
                         n_stock=g['stock_code'].nunique(),
                         n_day=g['target_trade_date'].nunique(), **s))
    osum = pd.DataFrame(rows)
    osum.to_csv(os.path.join(BT6, 'phase6_oos_summary.csv'),
                index=False, encoding='utf-8-sig')
    print('\n' + '=' * 84)
    print('OOS 汇总（按模型 × 退出，全窗口合并）')
    print('=' * 84)
    for m in ['M1_atr', 'M2_sr', 'M3_vwap', 'M4_pullback', 'M5_breakout']:
        g = osum[osum['model'] == m]
        if not len(g):
            continue
        print('\n【%s】' % m)
        print('  %-12s %4s %8s %8s %7s %8s' %
              ('退出', 'n', '均值', '中位', '胜率', '日数'))
        for _, x in g.iterrows():
            print('  %-12s %4d %+7.2f%% %+7.2f%% %6.1f%% %8d'
                  % (x['exit_strategy'], x['n'], 100 * x['mean'],
                     100 * x['median'], 100 * x['win'], x['n_day']))

    # ---------- 按年份 ----------
    rows = []
    for (y, m, ex), g in oos.groupby([
            oos['target_trade_date'].str[:4], 'model', 'exit_strategy']):
        s = stat_block(g['gross'])
        rows.append(dict(year=y, model=m, exit_strategy=ex,
                         n_day=g['target_trade_date'].nunique(), **s))
    pd.DataFrame(rows).to_csv(os.path.join(BT6, 'phase6_oos_by_year.csv'),
                              index=False, encoding='utf-8-sig')

    # ---------- 按月份 ----------
    rows = []
    for (mo, ex), g in oos.groupby([
            oos['target_trade_date'].str[:6], 'exit_strategy']):
        s = stat_block(g['gross'])
        rows.append(dict(month=mo, exit_strategy=ex, **{k: v for k, v in s.items()}))
    pd.DataFrame(rows).to_csv(os.path.join(BT6, 'phase6_oos_by_month.csv'),
                              index=False, encoding='utf-8-sig')

    # ---------- Trailing 尾部依赖 ----------
    print('\n' + '=' * 84)
    print('Trailing 尾部依赖分析')
    print('=' * 84)
    tr = oos[oos['exit_strategy'] == 'trailing'].copy()
    r = tr['gross'].astype(float).dropna().sort_values(ascending=False)
    rows = []
    base = stat_block(r)

    def add(label, sub):
        s = stat_block(sub)
        rows.append(dict(label=label, **s))

    add('原始', r)
    for p in (0.01, 0.05, 0.10):
        k = max(1, int(round(len(r) * p)))
        add('去除Top%.0f%% (%d笔)' % (100 * p, k), r.iloc[k:])
    add('仅Top1%', r.iloc[:max(1, int(len(r) * 0.01))])
    add('仅Top5%', r.iloc[:max(1, int(len(r) * 0.05))])
    tail = pd.DataFrame(rows)
    tail.to_csv(os.path.join(BT6, 'phase6_trailing_tail.csv'),
                index=False, encoding='utf-8-sig')
    print('  %-24s %4s %9s %9s %7s' % ('口径', 'n', '均值', '中位', '胜率'))
    for _, x in tail.iterrows():
        print('  %-24s %4d %+8.2f%% %+8.2f%% %6.1f%%'
              % (x['label'], x['n'], 100 * x['mean'], 100 * x['median'], 100 * x['win']))

    # 每笔贡献
    tot = r.sum()
    print('\n  总收益 %.1f%%（百分比点之和）' % (100 * tot))
    for p in (0.01, 0.05, 0.10):
        k = max(1, int(round(len(r) * p)))
        print('    Top%.0f%% 贡献 %+.1f%% (占 %.0f%%)'
              % (100 * p, 100 * r.iloc[:k].sum(),
                 100 * r.iloc[:k].sum() / tot if tot else 0))

    # 按股票集中度
    st = tr.groupby('stock_code')['gross'].agg(['sum', 'count']).sort_values('sum', ascending=False)
    print('\n  收益 Top5 股票:')
    for c, x in st.head(5).iterrows():
        print('    %s  贡献%+.1f%%  笔数%d' % (c, 100 * x['sum'], x['count']))
    csum = st['sum']
    print('    Top3 股票占总收益: %.0f%%'
          % (100 * csum.head(3).sum() / csum.sum() if csum.sum() else 0))

    # 最大连续亏损
    losses = (r < 0).astype(int).values
    mx = cur = 0
    for v in losses:
        cur = cur + 1 if v else 0
        mx = max(mx, cur)
    print('\n  最大连续亏损笔数: %d' % mx)
    print('  最大单笔亏损: %+.2f%%' % (100 * r.min()))

    # ---------- 按交易日聚合 + Cluster Bootstrap ----------
    print('\n' + '=' * 84)
    print('按交易日聚合（cluster）')
    print('=' * 84)
    rows = []
    for ex, g in oos.groupby('exit_strategy'):
        daily = g.groupby('target_trade_date')['gross'].apply(
            lambda x: pd.to_numeric(x, errors='coerce').mean()).dropna()
        if not len(daily):
            continue
        # cluster bootstrap by day
        means = []
        arr = daily.values
        for _ in range(2000):
            idx = RNG.integers(0, len(arr), len(arr))
            means.append(arr[idx].mean())
        means = np.array(means)
        losses = (daily < 0).astype(int).values
        mx = cur = 0
        for v in losses:
            cur = cur + 1 if v else 0
            mx = max(mx, cur)
        rows.append(dict(
            exit_strategy=ex, n_day=len(daily),
            day_mean=float(daily.mean()), day_median=float(daily.median()),
            day_win=float((daily > 0).mean()), day_std=float(daily.std()),
            ci_lo=float(np.percentile(means, 2.5)),
            ci_hi=float(np.percentile(means, 97.5)),
            max_consec_loss_day=mx,
        ))
    day = pd.DataFrame(rows)
    day.to_csv(os.path.join(BT6, 'phase6_by_day.csv'),
               index=False, encoding='utf-8-sig')
    print('  %-12s %5s %9s %9s %7s %9s %20s' %
          ('退出', '日数', '日均', '日中位', '日胜率', '日std', 'cluster95%CI'))
    for _, x in day.iterrows():
        print('  %-12s %5d %+8.2f%% %+8.2f%% %6.1f%% %8.2f%%  [%+.2f%%, %+.2f%%]'
              % (x['exit_strategy'], x['n_day'], 100 * x['day_mean'],
                 100 * x['day_median'], 100 * x['day_win'],
                 100 * x['day_std'], 100 * x['ci_lo'], 100 * x['ci_hi']))

    # ---------- 共同样本 ----------
    print('\n' + '=' * 84)
    print('共同样本复核（OOS 内）')
    print('=' * 84)
    ent = oos[['model', 'stock_code', 'target_trade_date']].drop_duplicates()
    multi = ent.groupby(['stock_code', 'target_trade_date'])['model'].nunique()
    common = multi[multi >= 2].index
    print('  多模型共同样本: %d' % len(common))
    if len(common):
        cdf = pd.DataFrame(list(common), columns=['stock_code', 'target_trade_date'])
        sub = oos.merge(cdf, on=['stock_code', 'target_trade_date'])
        rows = []
        for ex, g in sub.groupby('exit_strategy'):
            s = stat_block(g['gross'])
            rows.append(dict(exit_strategy=ex, **s))
        pd.DataFrame(rows).to_csv(os.path.join(BT6, 'phase6_common_sample.csv'),
                                  index=False, encoding='utf-8-sig')
        print('  %-12s %4s %9s %9s %7s' % ('退出', 'n', '均值', '中位', '胜率'))
        for _, x in pd.DataFrame(rows).iterrows():
            print('  %-12s %4d %+8.2f%% %+8.2f%% %6.1f%%'
                  % (x['exit_strategy'], x['n'], 100 * x['mean'],
                     100 * x['median'], 100 * x['win']))

    print('\n  已输出: phase6_windows / oos_trades / by_window / oos_summary /')
    print('          oos_by_year / oos_by_month / trailing_tail / by_day / common_sample')


if __name__ == '__main__':
    main()
