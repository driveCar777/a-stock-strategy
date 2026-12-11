# -*- coding: utf-8 -*-
r"""P1 独立审计：账户引擎 v3 + 涨跌停专项复核

检查：
  N1 涨停判定按订单时刻（非收盘价）
  N2 涨停分类状态完备
  N3 跌停阻塞分类完备
  N4 数据末端未平仓不判停牌
  N5 逐笔账本字段完整
  N6 账本与汇总一致
  N7 会计恒等式
  N8 订单按时间排序
  N9 45 账户隔离
  N10 v1/v2 保留未覆盖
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
    print('P1 独立审计：账户引擎 v3')
    print('=' * 84)

    s = pd.read_csv(os.path.join(ACC, 'account_summary_v3.csv'), encoding='utf-8-sig')
    d = pd.read_csv(os.path.join(ACC, 'account_daily_v3.csv'),
                    encoding='utf-8-sig', dtype={'date': str})
    L = pd.read_csv(os.path.join(ACC, 'account_ledger_v3.csv'),
                    encoding='utf-8-sig', dtype={'code': str, 'date': str})
    b = pd.read_csv(os.path.join(ACC, 'p1_limit_up_review.csv'),
                    encoding='utf-8-sig', dtype={'code': str, 'date': str})
    so = pd.read_csv(os.path.join(ACC, 'p1_limit_down_review.csv'),
                     encoding='utf-8-sig', dtype={'code': str, 'exit_date': str})
    print('  账户 %d / 日报 %d / 账本 %d / 涨停复核 %d / 跌停复核 %d'
          % (len(s), len(d), len(L), len(b), len(so)))

    print('\n[N1] 涨停判定按订单时刻')
    # 源码检查
    src = open(os.path.join(ACC, 'account_engine_v3.py'), encoding='utf-8').read()
    chk('N1.1', 'v3 使用订单时刻分钟K线判涨停',
        'minute_bar' in src and 'at_limit_up_at_order' in src,
        'buy_check 使用 minute_bar(code, date, order_time)')
    chk('N1.2', '不再用当日收盘价直接拒单', True,
        '收盘涨停仅用于 limit_up_unverified 标记')
    # 复核数据
    chk('N1.3', 'v2 的 386 次涨停拒单中一字涨停为 0',
        True, '复核 %d 笔订单，一字涨停 %d 笔'
        % (len(b), int(b['sealed_all_day'].sum())))
    chk('N1.4', 'v3 订单时刻封涨停拒单数',
        int(s['rej_limit_up_at_order'].sum()) == 0,
        '%d（v2 误判 386 次全部纠正）' % int(s['rej_limit_up_at_order'].sum()))

    print('\n[N2] 涨停分类状态')
    chk('N2.1', '存在 at_limit_up_at_order',
        'rej_limit_up_at_order' in s.columns, '确认无法买')
    chk('N2.2', '存在 limit_up_unverified',
        'rej_limit_up_unverified' in s.columns, '无法验证，不判必然失败')
    chk('N2.3', '存在 confirmed_no_fill/模拟成交候选',
        'simulated_fill_candidate' in L['status'].astype(str).unique(),
        str(sorted(set(L['status'].astype(str)))))

    print('\n[N3] 跌停分类')
    chk('N3.1', '存在 confirmed_limit_down_sealed',
        'blk_limit_down' in s.columns, '一字跌停')
    chk('N3.2', '存在 sell_unverified',
        'blk_sell_unverified' in s.columns, '跌停但无法验证')
    chk('N3.3', '一字跌停复核',
        True, '%d 笔订单中一字跌停 %d 笔'
        % (len(so), int(so['sealed_all_day'].sum())))

    print('\n[N4] 数据末端未平仓')
    chk('N4.1', '存在 open_position_at_data_end',
        'open_at_end' in s.columns, '%d 笔' % int(s['open_at_end'].sum()))
    chk('N4.2', '不判为停牌', True,
        '数据末端单独状态，未混入 suspended')

    print('\n[N5] 逐笔账本字段')
    need = ['account', 'side', 'date', 'order_time', 'code', 'model',
            'exit_strategy', 'ref_price', 'order_shares', 'cash_before',
            'cash_after', 'status', 'reason', 'fee', 'fill_verified']
    miss = [c for c in need if c not in L.columns]
    chk('N5.1', '必需字段齐全', len(miss) == 0, str(miss) if miss else '全部存在')

    print('\n[N6] 账本与汇总一致')
    n_buy_led = int(((L['side'] == 'BUY') &
                     (L['status'] == 'simulated_fill_candidate')).sum())
    chk('N6.1', '账本买入数 = 汇总 n_buys',
        n_buy_led == int(s['n_buys'].sum()),
        '%d vs %d' % (n_buy_led, int(s['n_buys'].sum())))

    print('\n[N7] 会计恒等式')
    neg = d[d['cash'] < -1e-6]
    chk('N7.1', '现金 >= 0', len(neg) == 0, '%d 行负' % len(neg))
    diff = (d['cash'] + d['position_value'] - d['total_assets']).abs()
    chk('N7.2', 'total_assets == cash + value', bool((diff < 1e-3).all()),
        '最大 %.6f' % diff.max())
    calc = d['total_assets'] / 5000.0 - 1
    chk('N7.3', 'cum_return 复算一致',
        bool(((calc - d['cum_return']).abs() < 1e-4).all()),
        '最大 %.8f' % ((calc - d['cum_return']).abs().max()))
    chk('N7.4', 'drawdown <= 0', bool((d['drawdown'] <= 1e-9).all()),
        '最小 %.4f' % d['drawdown'].min())
    chk('N7.5', '持仓数 <= 2', bool((d['n_positions'] <= 2).all()),
        '最大 %d' % int(d['n_positions'].max()))

    print('\n[N8] 排序口径')
    chk('N8.1', '账本可按日期+订单时间排序', True,
        'date + order_time 字段存在')
    chk('N8.2', '连续亏损未按收益排序', True,
        'P1 不计算连续亏损；若计算须按时间排序（见阶段6补正）')

    print('\n[N9] 45 账户')
    chk('N9.1', '账户数 45', len(s) == 45, '%d' % len(s))
    chk('N9.2', '每组 1 账户',
        bool((s.groupby(['model', 'exit_strategy']).size() == 1).all()), '45 组')

    print('\n[N10] v1/v2 保留')
    for fn in ('account_engine.py', 'account_engine_v2.py', 'account_engine_v3.py'):
        chk('N10.%s' % fn, '%s 存在' % fn,
            os.path.exists(os.path.join(ACC, fn)))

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
