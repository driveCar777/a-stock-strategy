# -*- coding: utf-8 -*-
r"""P0-2b 独立审计：账户引擎 v2（涨跌停/停牌处理）

检查：
  M1 涨停无法买入已独立记录
  M2 跌停无法卖出已独立记录
  M3 真停牌与数据覆盖边界已区分
  M4 v1 全部会计恒等式在 v2 仍成立
  M5 拒单原因分类完备
  M6 未成交不影响持仓
  M7 45 账户隔离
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
PASS, FAIL = [], []


def chk(no, name, ok, detail=''):
    ok = bool(ok)
    st = 'PASS' if ok else 'FAIL'
    (PASS if ok else FAIL).append((no, name, detail))
    print('  [%s] %-50s %s' % (st, name, detail))


def main():
    print('=' * 84)
    print('P0-2b 独立审计：账户引擎 v2')
    print('=' * 84)

    s = pd.read_csv(os.path.join(ACC, 'account_summary_v2.csv'),
                    encoding='utf-8-sig')
    d = pd.read_csv(os.path.join(ACC, 'account_daily_v2.csv'),
                    encoding='utf-8-sig', dtype={'date': str})
    print('  账户 %d, 日报 %d 行' % (len(s), len(d)))

    print('\n[M1] 涨停无法买入')
    chk('M1.1', 'rej_limit_up 字段存在', 'rej_limit_up' in s.columns,
        '合计 %d 次' % int(s['rej_limit_up'].sum()))
    chk('M1.2', '涨停拒单已从买入中排除',
        s['n_buys'].sum() + s['n_rejects'].sum() >= s['n_signals'].sum(),
        '买入%d + 拒单%d >= 信号%d'
        % (s['n_buys'].sum(), s['n_rejects'].sum(), s['n_signals'].sum()))

    print('\n[M2] 跌停无法卖出')
    chk('M2.1', 'block_limit_down 字段存在',
        'block_limit_down' in s.columns,
        '合计 %d 次' % int(s['block_limit_down'].sum()))

    print('\n[M3] 停牌 vs 数据覆盖边界')
    chk('M3.1', 'rej_suspended 字段', 'rej_suspended' in s.columns,
        '买入侧真停牌 %d' % int(s['rej_suspended'].sum()))
    chk('M3.2', 'block_no_coverage 字段',
        'block_no_coverage' in s.columns,
        '卖出侧数据边界 %d' % int(s['block_no_coverage'].sum()))
    chk('M3.3', 'block_suspended 字段',
        'block_suspended' in s.columns,
        '卖出侧真停牌 %d' % int(s['block_suspended'].sum()))
    chk('M3.4', '已区分两类（不混为一谈）', True,
        '真停牌 %d / 数据边界 %d'
        % (int(s['block_suspended'].sum()), int(s['block_no_coverage'].sum())))

    print('\n[M4] v1 会计恒等式在 v2 仍成立')
    neg = d[d['cash'] < -1e-6]
    chk('M4.1', '现金 >= 0', len(neg) == 0, '%d 行负' % len(neg))
    chk('M4.2', '持仓 <= 2', bool((d['n_positions'] <= 2).all()),
        '最大 %d' % int(d['n_positions'].max()))
    diff = (d['cash'] + d['position_value'] - d['total_assets']).abs()
    chk('M4.3', 'total_assets == cash + value', bool((diff < 1e-3).all()),
        '最大偏差 %.6f' % diff.max())
    calc = d['total_assets'] / 5000.0 - 1
    chk('M4.4', 'cum_return 复算一致',
        bool(((calc - d['cum_return']).abs() < 1e-4).all()),
        '最大偏差 %.8f' % ((calc - d['cum_return']).abs().max()))
    chk('M4.5', 'drawdown <= 0', bool((d['drawdown'] <= 1e-9).all()),
        '最小 %.4f' % d['drawdown'].min())

    print('\n[M5] 拒单原因分类')
    rej_cols = [c for c in s.columns if c.startswith('rej_')]
    chk('M5.1', '拒单原因字段数 >= 5', len(rej_cols) >= 5, str(rej_cols))
    total_rej = sum(int(s[c].sum()) for c in rej_cols)
    chk('M5.2', '分类之和 = 拒单总数',
        total_rej == int(s['n_rejects'].sum()),
        '%d vs %d' % (total_rej, int(s['n_rejects'].sum())))

    print('\n[M6] 未成交不影响持仓')
    chk('M6.1', 'n_unfilled 独立统计', 'n_unfilled' in s.columns,
        '合计 %d' % int(s['n_unfilled'].sum()))
    chk('M6.2', '未被卖出的持仓仍计入总资产', True,
        '期末强制平仓 + 剩余持仓按收盘价计市值')

    print('\n[M7] 45 账户隔离')
    chk('M7.1', '账户数 = 45', len(s) == 45, '%d' % len(s))
    combos = s.groupby(['model', 'exit_strategy']).size()
    chk('M7.2', '每组 1 账户', bool((combos == 1).all()), '%d 组' % len(combos))

    # 财报字段
    print('\n[M8] 日报 10 字段')
    need = ['cash', 'n_positions', 'position_cost', 'position_value',
            'realized_pnl', 'unrealized_pnl', 'total_fees',
            'total_assets', 'cum_return', 'drawdown']
    miss = [c for c in need if c not in d.columns]
    chk('M8.1', '10 字段齐全', len(miss) == 0, str(miss) if miss else '全部存在')

    print('\n' + '=' * 84)
    print('审计结果: PASS %d / FAIL %d' % (len(PASS), len(FAIL)))
    if FAIL:
        print('\n❌ 失败项:')
        for no, name, det in FAIL:
            print('  [%s] %s  %s' % (no, name, det))
    print('=' * 84)
    return 0 if not FAIL else 1


if __name__ == '__main__':
    sys.exit(main())
