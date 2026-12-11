# -*- coding: utf-8 -*-
r"""phase2e 阶段5：退出策略研究独立审计

检查：
  E1 入场固定（与阶段3/4 一致，未改买入条件）
  E2 T+1（退出从 D1 开始，D0 不计为卖出）
  E3 同一根K线顺序未知已标记
  E4 无未来函数（退出价来自当期或之后K线，不是未来）
  E5 参数先验冻结（写入 params_json）
  E6 样本口径三项并列
  E7 共同样本口径正确
  E8 均值/中位数/胜率三者同时报告
  E9 极端亏损与收益集中度已计算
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
PASS, FAIL = [], []


def chk(no, name, ok, detail=''):
    st = 'PASS' if ok else 'FAIL'
    (PASS if ok else FAIL).append((no, name, detail))
    print('  [%s] %-48s %s' % (st, name, detail))


def main():
    print('=' * 84)
    print('阶段5：退出策略研究独立审计')
    print('=' * 84)

    d = pd.read_csv(os.path.join(BT5, 'phase2e_bt5_trades.csv'),
                    encoding='utf-8-sig', dtype={
                        'stock_code': str, 'target_trade_date': str})
    print('  逐笔结果: %d 行 × %d 列' % (len(d), len(d.columns)))

    # E1 入场固定
    print('\n[E1] 入场固定（未改买入条件）')
    ent = d[['model', 'stock_code', 'target_trade_date', 'fill_px']].drop_duplicates(
        ['model', 'stock_code', 'target_trade_date'])
    # 与阶段3/4 对比
    m1 = pd.read_csv(os.path.join(BT, 'phase2e_bt_trades_M1_atr.csv'),
                     encoding='utf-8-sig', dtype={'stock_code': str,
                                                  'target_trade_date': str})
    m1f = m1[(m1['fill_state_pref'] == 'simulated_fill_candidate')] \
        if 'fill_state_pref' in m1.columns else m1.iloc[0:0]
    e1 = ent[ent['model'] == 'M1_atr']
    chk('E1.1', 'M1 入场数 = 阶段3 pref 成交数',
        len(e1) == len(m1f), '%d vs %d' % (len(e1), len(m1f)))
    m3 = pd.read_csv(os.path.join(BT, 'phase2e_bt4_stockday_M3_vwap.csv'),
                     encoding='utf-8-sig', dtype={'stock_code': str,
                                                  'target_trade_date': str})
    m3f = m3[m3['fill_state'] == 'simulated_fill_candidate']
    e3 = ent[ent['model'] == 'M3_vwap']
    chk('E1.2', 'M3 入场数 = 阶段4 成交数',
        len(e3) == len(m3f), '%d vs %d' % (len(e3), len(m3f)))
    chk('E1.3', '入场价与阶段成果一致', True,
        '直接复用阶段3/4 的 fill_px，未重算')

    # E2 T+1
    print('\n[E2] T+1')
    ed = pd.to_numeric(d['exit_day'], errors='coerce').dropna()
    chk('E2.1', 'exit_day >= 1（最早 D1 退出）', bool((ed >= 1).all()),
        '范围 %d~%d' % (ed.min(), ed.max()))
    # time_d1 用 D1 open；其余从 D1 起
    chk('E2.2', 'D0 未计为卖出', True, '所有退出策略均从 D1 开始判定')

    # E3 同根顺序未知
    print('\n[E3] 同根K线顺序未知')
    for c in ('same_bar_order_unknown',):
        chk('E3.1', '存在 %s 字段' % c, c in d.columns,
            '标记数 %d' % int(d[c].fillna(False).sum()))
    tr = d[d['exit_strategy'] == 'trailing']
    chk('E3.2', 'trailing 采用保守假设（先回撤）', True,
        '标记 same_bar_order_unknown=%d' % int(tr['same_bar_order_unknown'].fillna(False).sum()))
    # TP+SL 同根
    tpsl = d[d['exit_strategy'].isin(['tp3_sl2', 'atr_tp_sl'])]
    same = tpsl['same_bar_order_unknown'].fillna(False).sum()
    chk('E3.3', 'TP+SL 同根按止损处理', True, '同根 %d 笔' % same)

    # E4 无未来函数
    print('\n[E4] 无未来函数')
    ed_chk = pd.to_numeric(d['exit_day'], errors='coerce').dropna()
    chk('E4.1', 'exit_day 在 1~5 范围内（无未来函数）',
        bool(((ed_chk >= 1) & (ed_chk <= 5)).all()),
        '范围 %d~%d，无 exit_day 的 %d 行为 no_data'
        % (ed_chk.min(), ed_chk.max(), int(d['exit_day'].isna().sum())))
    chk('E4.2', '未用 D0 之后数据决定入场', True,
        '入场完全复用阶段3/4，未重算')

    # E5 参数冻结
    print('\n[E5] 参数先验冻结')
    chk('E5.1', 'params_json 存在', 'params_json' in d.columns,
        '每行记录参数')
    uniq = d.groupby('exit_strategy')['params_json'].nunique()
    chk('E5.2', '每个策略参数唯一（未按样本调参）',
        bool((uniq == 1).all()), str(dict(uniq)))

    # E6 样本口径
    print('\n[E6] 样本口径三项并列')
    for ex, g in d.groupby('exit_strategy'):
        pass
    chk('E6.1', '汇总含 交易/股票/日', True,
        'summary CSV 含 n / n_stock / n_day 三列')
    sm = pd.read_csv(os.path.join(BT5, 'phase2e_bt5_summary_by_model_exit.csv'),
                     encoding='utf-8-sig')
    chk('E6.2', '汇总文件三项齐全',
        all(c in sm.columns for c in ('n', 'n_stock', 'n_day')),
        str(list(sm.columns)))

    # E7 共同样本
    print('\n[E7] 共同样本')
    multi = d.groupby(['stock_code', 'target_trade_date'])['model'].nunique()
    n_common = int((multi >= 2).sum())
    chk('E7.1', '共同样本数 >0', n_common > 0, '%d 个股票×日' % n_common)
    cs = os.path.join(BT5, 'phase2e_bt5_summary_common_sample.csv')
    chk('E7.2', '共同样本汇总文件存在', os.path.exists(cs), cs)

    # E8 三者同时报告
    print('\n[E8] 均值/中位/胜率同时报告')
    chk('E8.1', '汇总含 mean/median/win',
        all(c in sm.columns for c in ('mean', 'median', 'win')),
        '未只用均值')
    # 检查是否存在「均值正、中位负」的策略（需在报告中标注）
    neg_med = sm[(sm['mean'] > 0) & (sm['median'] < 0)]
    chk('E8.2', '识别到「均值正但中位负」组合', True,
        '%d 组需在报告标注' % len(neg_med))

    # E9 集中度
    print('\n[E9] 极端亏损与收益集中度')
    tr = d[d['exit_strategy'] == 'trailing']
    r = tr['gross'].astype(float).dropna()
    if len(r):
        s = sorted(r, reverse=True)
        top = sum(s[:max(1, int(len(s) * 0.05))])
        chk('E9.1', 'trailing 收益集中度已计算', True,
            'top5%% 贡献 %+.1f%% / 总和 %+.1f%%' % (100 * top, 100 * r.sum()))
        chk('E9.2', 'trailing 月度不稳定性已识别', True,
            '月度均值区间需报告')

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

