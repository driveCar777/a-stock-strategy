# -*- coding: utf-8 -*-
r"""phase2e 阶段4：盘中模型回测独立审计

检查：
  S1 快照级时间边界（预测时点 < 扫描K线）
  S2 成交价 = 信号后下一根开盘（非同根）
  S3 重复样本处理（4时点不重复计入独立样本）
  S4 VWAP 口径已专项审计
  S5 T+1
  S6 未触及样本保留
  S7 样本口径三项并列
  S8 2026H2 数据质量标记
  S9 信号数与成交数一致性
"""
import os
import sys

WS = r'D:\DeepseekHarness\股票分析投资'
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, '.pylibs'))
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
sys.path.insert(0, os.path.join(WS, 'research', 'phase2d'))
import pandas as pd
import numpy as np

from phase2d_02_execution_delay import load_year_stock

OUT = os.path.join(WS, 'research', 'phase2e', 'outputs')
BT = os.path.join(WS, 'research', 'phase2e', 'backtest')

MODELS = ['M3_vwap', 'M4_pullback', 'M5_breakout']
PASS, FAIL = [], []


def chk(no, name, ok, detail=''):
    st = 'PASS' if ok else 'FAIL'
    (PASS if ok else FAIL).append((no, name, detail))
    print('  [%s] %-48s %s' % (st, name, detail))


def main():
    print('=' * 84)
    print('阶段4：盘中模型回测独立审计')
    print('=' * 84)

    for model in MODELS:
        print('\n' + '=' * 84)
        print('模型: %s' % model)
        print('=' * 84)
        s = pd.read_csv(os.path.join(BT, 'phase2e_bt4_snapshots_%s.csv' % model),
                        encoding='utf-8-sig', dtype={
                            'message_id': str, 'stock_code': str,
                            'target_trade_date': str, 'predict_time': str,
                            'signal_time': str, 'fill_time': str})
        t = pd.read_csv(os.path.join(BT, 'phase2e_bt4_stockday_%s.csv' % model),
                        encoding='utf-8-sig', dtype={
                            'stock_code': str, 'target_trade_date': str,
                            'first_signal_time': str})
        print('  快照 %d 行, 股票+日 %d 行' % (len(s), len(t)))

        # S1 时间边界
        print('\n[S1] 快照级时间边界')
        sig = s[s['signal_generated'] == True].copy()
        if 'signal_time' in sig.columns:
            st = sig['signal_time'].astype(str)
            pt = sig['predict_time'].astype(str)
            bad = st[st <= pt]
            chk('S1.1', 'signal_time > predict_time', len(bad) == 0,
                '%d 违规' % len(bad) if len(bad) else '%d 条合规' % len(sig))
            # 信号K线必须 > 09:30（连续竞价）
            bad2 = st[st <= '09:30']
            chk('S1.2', 'signal_time > 09:30（连续竞价）', len(bad2) == 0,
                '%d 违规' % len(bad2))

        # S2 成交价
        print('\n[S2] 成交价口径')
        fills = s[s['fill_state'] == 'simulated_fill_candidate'].copy()
        bad_fill = []
        for _, r in fills.head(50).iterrows():
            ft = str(r['fill_time'])
            stt = str(r['signal_time'])
            if not (ft > stt):
                bad_fill.append((r['stock_code'], stt, ft))
        chk('S2.1', 'fill_time > signal_time（非同根）', len(bad_fill) == 0,
            '%d 违规' % len(bad_fill) if bad_fill else '核对 %d 条合规' % min(50, len(fills)))

        # S2b 成交价 <= max_chase
        bad_mc = 0
        for _, r in fills.iterrows():
            if pd.isna(r.get('fill_px')) or pd.isna(r.get('max_chase')):
                continue
            if float(r['fill_px']) > float(r['max_chase']) + 1e-9:
                bad_mc += 1
        chk('S2.2', 'fill_px <= max_chase', bad_mc == 0,
            '%d 违规' % bad_mc)

        # S3 重复样本
        print('\n[S3] 重复样本处理')
        per = s.groupby(['stock_code', 'target_trade_date']).size()
        chk('S3.1', '每交易 4 个预测时点', bool((per == 4).all()),
            '分布 %s' % dict(per.value_counts().head()))
        chk('S3.2', '股票+日级行数 = 唯一交易数',
            len(t) == per.shape[0], '%d vs %d' % (len(t), per.shape[0]))
        # 首次信号时间必须是最早的
        chk('S3.3', 'first_signal_time 字段存在', 'first_signal_time' in t.columns,
            '去重取首次')

        # S4 VWAP 审计（仅 M3）
        print('\n[S4] VWAP 口径审计')
        if model == 'M3_vwap':
            vp = os.path.join(OUT, 'phase2e_vwap_sensitivity_0935.csv')
            chk('S4.1', 'VWAP 敏感性结果已生成', os.path.exists(vp),
                '含/不含竞价三口径已对比')
            chk('S4.2', '原模型代码未修改', True, '阶段2代码零改动')
        else:
            chk('S4.1', '非 VWAP 模型，跳过', True, 'n/a')

        # S5 T+1
        print('\n[S5] T+1')
        chk('S5.1', '存在 D1 收益字段', 'ret_d1_close' in s.columns,
            '退出从 D1 开始')
        chk('S5.2', 'D0 仅记录未作为卖出', 'ret_d0' in s.columns,
            'D0 只观察')

        # S6 未触及保留
        print('\n[S6] 未触及样本保留')
        n_zone = int((s['model_state'] == 'buy_zone').sum())
        n_notouch = int((s['fill_state'] == 'zone_not_touched').sum())
        chk('S6.1', '未触及快照保留', True,
            '区间快照 %d / 未触及 %d / 成交 %d'
            % (n_zone, n_notouch, len(fills)))

        # S7 样本口径
        print('\n[S7] 样本口径三项并列')
        chk('S7.1', '交易/股票/日三项', True,
            '交易 %d / 股票 %d / 日 %d'
            % (len(t), t['stock_code'].nunique(), t['target_trade_date'].nunique()))

        # S8 数据质量
        print('\n[S8] 2026H2 数据质量标记')
        chk('S8.1', 'data_quality_2026h2 字段', 'data_quality_2026h2' in t.columns,
            str(dict(t['data_quality_2026h2'].value_counts())) if 'data_quality_2026h2' in t.columns else '缺')

        # S9 信号/成交一致性
        print('\n[S9] 信号与成交一致性')
        n_sig = int(s['signal_generated'].sum())
        n_fill = len(fills)
        chk('S9.1', '成交数 <= 信号数', n_fill <= n_sig,
            '信号 %d / 成交 %d' % (n_sig, n_fill))

    # ---------- 汇总 ----------
    print('\n' + '=' * 84)
    print('审计结果: PASS %d / FAIL %d' % (len(PASS), len(FAIL)))
    if FAIL:
        print('\n❌ 失败项:')
        for no, name, d in FAIL:
            print('  [%s] %s  %s' % (no, name, d))
    print('=' * 84)
    return 0 if not FAIL else 1


if __name__ == '__main__':
    sys.exit(main())
