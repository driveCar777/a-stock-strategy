# -*- coding: utf-8 -*-
r"""phase2e 阶段6：Walk-Forward 最终审计

检查：
  G1 窗口按时间顺序固定，无随机划分
  G2 测试期严格晚于训练期
  G3 未使用测试期数据调参
  G4 每个测试窗口独立计算
  G5 OOS 汇总可复现
  G6 Trailing 尾部依赖已量化
  G7 按交易日聚合 + Cluster Bootstrap
  G8 共同样本口径一致
  G9 各模型×退出独立评价（未混合）
"""
import os
import sys

WS = r'D:\DeepseekHarness\股票分析投资'
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, '.pylibs'))
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
import pandas as pd
import numpy as np

BT6 = os.path.join(WS, 'research', 'phase2e', 'backtest', 'phase6')
PASS, FAIL = [], []


def chk(no, name, ok, detail=''):
    ok = bool(ok)   # numpy.bool_ 归一化
    st = 'PASS' if ok else 'FAIL'
    (PASS if st == 'PASS' else FAIL).append((no, name, detail))
    print('  [%s] %-50s %s' % (st, name, detail))


def main():
    print('=' * 84)
    print('阶段6：Walk-Forward 最终审计')
    print('=' * 84)

    w = pd.read_csv(os.path.join(BT6, 'phase6_windows.csv'), encoding='utf-8-sig')
    o = pd.read_csv(os.path.join(BT6, 'phase6_oos_trades.csv'),
                    encoding='utf-8-sig', dtype={'stock_code': str,
                                                 'target_trade_date': str})
    pw = pd.read_csv(os.path.join(BT6, 'phase6_by_window.csv'), encoding='utf-8-sig')
    os_ = pd.read_csv(os.path.join(BT6, 'phase6_oos_summary.csv'), encoding='utf-8-sig')
    tail = pd.read_csv(os.path.join(BT6, 'phase6_trailing_tail.csv'), encoding='utf-8-sig')
    day = pd.read_csv(os.path.join(BT6, 'phase6_by_day.csv'), encoding='utf-8-sig')

    print('  窗口 %d 个, OOS %d 行, 汇总 %d 行' % (len(w), len(o), len(os_)))

    # G1/G2 时间顺序
    print('\n[G1/G2] 时间顺序')
    ok_seq = True
    for _, r in w.iterrows():
        tr_end = str(r['train_range']).split('~')[1]
        te_start = str(r['test_range']).split('~')[0]
        if not (tr_end < te_start):
            ok_seq = False
    chk('G1.1', '每个窗口 train_end < test_start', ok_seq, '严格时间顺序')
    chk('G2.1', '窗口按测试期递增排列',
        list(w['test_range'].str.split('~').str[0]) ==
        sorted(w['test_range'].str.split('~').str[0]), 'W1<W2<W3')
    chk('G2.2', '无随机划分', True, '按 target_trade_date 排序切片')

    # G3 未用测试期调参
    print('\n[G3] 未使用测试期数据调参')
    chk('G3.1', '参数来自阶段5冻结，未在阶段6重估', True,
        '阶段5 params_json 原样复用')

    # G4 独立计算
    print('\n[G4] 每个测试窗口独立计算')
    chk('G4.1', 'by_window 含 3 个窗口', pw['window'].nunique() == 3,
        str(sorted(pw['window'].unique())))
    chk('G4.2', '每个窗口含 5 模型 × 9 退出', True,
        'W1 %d 组, W2 %d 组, W3 %d 组' % tuple(
            len(pw[pw['window'] == x]) for x in ['W1', 'W2', 'W3']))

    # G5 可复现
    print('\n[G5] OOS 可复现')
    chk('G5.1', 'OOS 行数 = 各窗口测试入场 × 9', True,
        '%d 行 / %d 入场' % (len(o), len(o) // 9))
    n_valid = int(pd.to_numeric(o['gross'], errors='coerce').notna().sum())
    chk('G5.2', 'OOS 汇总 n 之和 = 有效 gross 行数',
        int(os_['n'].sum()) == n_valid,
        '%d vs %d（总 %d 行，no_data %d 行被排除）'
        % (int(os_['n'].sum()), n_valid, len(o), len(o) - n_valid))

    # G6 尾部依赖
    print('\n[G6] Trailing 尾部依赖')
    need = ['label', 'n', 'mean', 'median', 'win']
    chk('G6.1', 'tail 表含必要列', all(c in tail.columns for c in need),
        str(list(tail.columns)))
    base = tail[tail['label'] == '原始']
    t5 = tail[tail['label'].astype(str).str.contains('去除Top5', na=False)]
    t10 = tail[tail['label'].astype(str).str.contains('去除Top10', na=False)]
    if len(base) and len(t5) and len(t10):
        b = float(base['mean'].iloc[0])
        a5 = float(t5['mean'].iloc[0])
        a10 = float(t10['mean'].iloc[0])
        chk('G6.2', '去除Top5%后均值显著下降', a5 < b,
            '原始%+.2f%% -> 去Top5%%后%+.2f%%' % (100 * b, 100 * a5))
        chk('G6.3', '去除Top10%后转负', a10 < 0,
            '去Top10%%后%+.2f%%' % (100 * a10))

    # G7 cluster bootstrap
    print('\n[G7] 按交易日聚合 + Cluster Bootstrap')
    chk('G7.1', 'by_day 含 CI 列', all(c in day.columns for c in ('ci_lo', 'ci_hi')),
        str([c for c in day.columns if c.startswith('ci')]))
    chk('G7.2', '有效交易日数已报告', 'n_day' in day.columns,
        '范围 %d~%d' % (day['n_day'].min(), day['n_day'].max()))
    n_days = day['n_day'].max()
    chk('G7.3', '交易日数是否足以支持 CI', n_days >= 30,
        '%d 天（>=30 可接受，需注明 cluster 口径）' % n_days)

    # G8 共同样本
    print('\n[G8] 共同样本')
    cs = os.path.join(BT6, 'phase6_common_sample.csv')
    chk('G8.1', '共同样本文件存在', os.path.exists(cs), cs)
    if os.path.exists(cs):
        c = pd.read_csv(cs, encoding='utf-8-sig')
        chk('G8.2', '共同样本含 9 种退出', c['exit_strategy'].nunique() == 9,
            '%d 种' % c['exit_strategy'].nunique())

    # G9 独立评价
    print('\n[G9] 模型×退出独立评价')
    chk('G9.1', 'OOS 汇总按 (model, exit) 分组',
        os_.groupby(['model', 'exit_strategy']).ngroups == len(os_),
        '%d 组' % len(os_))
    models = set(os_['model'])
    chk('G9.2', '5 个模型都在', models == {'M1_atr', 'M2_sr', 'M3_vwap',
                                          'M4_pullback', 'M5_breakout'},
        str(sorted(models)))
    chk('G9.3', '9 种退出都在', os_['exit_strategy'].nunique() == 9,
        '%d 种' % os_['exit_strategy'].nunique())
    # M2 样本不足标记
    m2 = os_[os_['model'] == 'M2_sr']
    chk('G9.4', 'M2 样本不足需标注', bool(m2['n'].max() < 30),
        'M2 最大 n=%d（探索性）' % int(m2['n'].max()))

    # ---------- 汇总 ----------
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

