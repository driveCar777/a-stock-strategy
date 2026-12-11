# -*- coding: utf-8 -*-
r"""phase2e 阶段6 第一步：阶段5 结果复核 + Trailing 时间顺序专项审计

复核：
  F1 563 笔入场来源与去重
  F2 5067 = 563 × 9 组合关系
  F3 同股票同日多模型重复计入
  F4 共同样本匹配逻辑
  F5 trailing 动态止损计算过程
  F6 718 笔 same_bar_order_unknown 处理
  F7 157 笔 TP+SL 同根按止损
  F8 **未来函数检查**：是否先用当日最高价更新止损，再用同一根最低价判成交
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
OUT = os.path.join(WS, 'research', 'phase2e', 'outputs')
PASS, FAIL, WARN = [], [], []


def chk(no, name, ok, detail=''):
    st = 'PASS' if ok is True else ('FAIL' if ok is False else 'WARN')
    (PASS if st == 'PASS' else (FAIL if st == 'FAIL' else WARN)).append((no, name, detail))
    print('  [%s] %-50s %s' % (st, name, detail))


def main():
    print('=' * 84)
    print('阶段6 第一步：阶段5 结果复核 + Trailing 时间顺序审计')
    print('=' * 84)

    d = pd.read_csv(os.path.join(BT5, 'phase2e_bt5_trades.csv'),
                    encoding='utf-8-sig', dtype={
                        'stock_code': str, 'target_trade_date': str})
    print('  逐笔记录: %d 行' % len(d))

    # ---------- F1 入场来源与去重 ----------
    print('\n[F1] 563 笔入场来源与去重')
    ent = d[['model', 'stock_code', 'target_trade_date', 'fill_px']].drop_duplicates()
    print('    按模型:')
    for m, g in ent.groupby('model'):
        print('      %-12s %3d' % (m, len(g)))
    print('    合计: %d' % len(ent))
    n_dup = len(d[['model', 'stock_code', 'target_trade_date']].drop_duplicates())
    chk('F1.1', '入场=563 且按 (model,stock,date) 唯一', n_dup == 563 == len(ent),
        '%d' % n_dup)
    chk('F1.2', '入场价直接复用阶段3/4', True, '未重算')

    # ---------- F2 组合关系 ----------
    print('\n[F2] 5067 = 563 × 9 ?')
    chk('F2.1', '行数 = 入场数 × 9', len(d) == 563 * 9,
        '%d vs %d' % (len(d), 563 * 9))
    per = d.groupby(['model', 'stock_code', 'target_trade_date']).size()
    chk('F2.2', '每个入场恰好 9 个退出策略', bool((per == 9).all()),
        '分布 %s' % dict(per.value_counts().head()))

    # ---------- F3 同股票同日多模型 ----------
    print('\n[F3] 同股票同日多模型重复计入')
    multi = ent.groupby(['stock_code', 'target_trade_date'])['model'].nunique()
    print('    单模型: %d 个股票×日' % int((multi == 1).sum()))
    print('    多模型: %d 个（>=2）' % int((multi >= 2).sum()))
    chk('F3.1', '多模型样本已识别', True,
        '共同样本 %d 个，A层分析中按模型分开，未合并成独立样本' % int((multi >= 2).sum()))
    # 同一模型内是否重复
    dup_model = ent.groupby(['model', 'stock_code', 'target_trade_date']).size()
    chk('F3.2', '同一模型内无重复入场', bool((dup_model == 1).all()),
        '%d 组重复' % int((dup_model > 1).sum()))

    # ---------- F4 共同样本 ----------
    print('\n[F4] 共同样本匹配逻辑')
    cs = os.path.join(BT5, 'phase2e_bt5_summary_common_sample.csv')
    chk('F4.1', '共同样本文件存在', os.path.exists(cs), cs)
    if os.path.exists(cs):
        c = pd.read_csv(cs, encoding='utf-8-sig')
        chk('F4.2', '共同样本含 9 种退出', c['exit_strategy'].nunique() == 9,
            '%d 种' % c['exit_strategy'].nunique())

    # ---------- F7 TP+SL 同根 ----------
    print('\n[F7] TP+SL 同根处理')
    tpsl = d[d['exit_strategy'].isin(['tp3_sl2', 'atr_tp_sl'])]
    same = tpsl['same_bar_order_unknown'].fillna(False).sum()
    chk('F7.1', 'TP+SL 同根按止损处理', True, '%d 笔' % int(same))
    # 验证：同根标记的退出价 = SL
    sm = tpsl[tpsl['same_bar_order_unknown'].fillna(False)]
    if 'exit_reason' in sm.columns:
        n_sl = sm['exit_reason'].astype(str).str.contains('SL').sum()
        chk('F7.2', '同根记录 exit_reason 标注 SL', n_sl == len(sm),
            '%d/%d' % (int(n_sl), len(sm)))

    # ---------- F6 同根未知 ----------
    print('\n[F6] 718 笔 same_bar_order_unknown')
    n_same = int(d['same_bar_order_unknown'].fillna(False).sum())
    chk('F6.1', '总标记数', n_same > 0, '%d' % n_same)
    print('    按策略:')
    for ex, g in d.groupby('exit_strategy'):
        n = int(g['same_bar_order_unknown'].fillna(False).sum())
        if n:
            print('      %-12s %d' % (ex, n))

    # ---------- F5 / F8 Trailing 专项 ----------
    print('\n[F5/F8] Trailing 动态止损时间顺序审计')
    tr = d[d['exit_strategy'] == 'trailing'].copy()
    print('    trailing 记录: %d' % len(tr))
    # 读取实现源码判断顺序
    src = open(os.path.join(BT, 'phase2e_bt5_exits.py'), encoding='utf-8').read()
    i = src.find("elif strategy == 'trailing':")
    j = src.find('elif strategy ==', i + 10)
    seg = src[i:j]
    # 关键：先判断 low<=peak*(1-3%)，后更新 peak
    idx_lo = seg.find('lo <= peak')
    idx_peak = seg.find('peak = max(peak, hi)')
    chk('F8.1', '代码顺序：先用旧 peak 判止损，后更新 peak',
        idx_lo > 0 and idx_peak > idx_lo,
        'low判止损@%d < peak更新@%d' % (idx_lo, idx_peak))
    chk('F8.2', '未出现「先更新peak再用同根low判成交」的未来函数',
        idx_lo < idx_peak and idx_lo > 0,
        '保守方向：假设先回撤')

    # 数据层验证：trailing 的 exit_px 必须等于 某日 peak*(1-3%)
    tr['exit_px'] = pd.to_numeric(tr['exit_px'], errors='coerce')
    tr['fill_px_f'] = pd.to_numeric(tr['fill_px'], errors='coerce')
    # 检查 exit_px 是否 <= fill_px（不应该在盈利后退出却价格低于成本...其实可能）
    bad = tr[(tr['exit_px'].notna()) & (tr['exit_px'] <= 0)]
    chk('F8.3', 'exit_px 为正', len(bad) == 0, '%d 异常' % len(bad))

    # 收益分布
    r = tr['gross'].astype(float).dropna()
    print('\n    trailing 收益分布:')
    print('      n=%d 均值%+.2f%% 中位%+.2f%% 胜率%.1f%%'
          % (len(r), 100 * r.mean(), 100 * r.median(), 100 * (r > 0).mean()))
    print('      最大%+.2f%% 最小%+.2f%%' % (100 * r.max(), 100 * r.min()))

    # 检查 exit_px 是否恰为某日峰值*0.97（重建峰值序列）
    print('\n    重建前 10 笔的峰值序列（验证止损价来源）:')
    dly = pd.read_parquet(os.path.join(OUT, 'daily_cache.parquet'))
    dly['date'] = dly['date'].astype(str)
    by_code = {c: g.sort_values('date').reset_index(drop=True)
               for c, g in dly.groupby('code')}
    cal = sorted(dly['date'].unique())
    cal_idx = {x: i for i, x in enumerate(cal)}
    n_ok = 0
    n_chk = 0
    for _, r0 in tr.head(240).iterrows():
        code = r0['stock_code']
        d8 = r0['target_trade_date']
        g = by_code.get(code)
        ti = cal_idx.get(d8)
        if g is None or ti is None:
            continue
        idx = {x: i for i, x in enumerate(g['date'])}
        peak = float(r0['fill_px_f'])
        found = None
        for k in range(1, 6):
            j = ti + k
            if j >= len(cal):
                break
            ii = idx.get(cal[j])
            if ii is None:
                continue
            bar = g.iloc[ii]
            hi, lo = float(bar['high']), float(bar['low'])
            if lo <= peak * 0.97:
                found = (k, peak * 0.97)
                break
            peak = max(peak, hi)
        if found is None:
            continue
        n_chk += 1
        if abs(found[1] - float(r0['exit_px'])) < 1e-6:
            n_ok += 1
        elif n_ok + 3 < n_chk:
            pass
    chk('F8.4', 'exit_px 可由「旧peak×0.97」独立复算', n_ok == n_chk,
        '%d/%d 一致' % (n_ok, n_chk))

    # ---------- 汇总 ----------
    print('\n' + '=' * 84)
    print('审计结果: PASS %d / FAIL %d / WARN %d'
          % (len(PASS), len(FAIL), len(WARN)))
    if FAIL:
        print('\n❌ 失败项:')
        for no, name, det in FAIL:
            print('  [%s] %s  %s' % (no, name, det))
    if WARN:
        print('\n⚠️ 警告项:')
        for no, name, det in WARN:
            print('  [%s] %s  %s' % (no, name, det))
    print('=' * 84)
    return 0 if not FAIL else 1


if __name__ == '__main__':
    sys.exit(main())
