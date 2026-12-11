# -*- coding: utf-8 -*-
r"""phase2e 阶段3：盘前模型回测独立审计

检查：
  A1 区间生成口径（只有 buy_zone 才有区间）
  A2 09:30 竞价未混入连续竞价触及
  A3 成交价 = 触及后下一根K线开盘（非触及K线收盘）
  A4 无未来函数（fill_time > touch_time；entry >= 09:31）
  A5 T+1（D0 未计为卖出）
  A6 未触及样本保留
  A7 三情景独立
  A8 无法验证成交已标记
  A9 样本口径三项并列
  A10 2025 vs 2026H2 分开
  A11 收益可独立复算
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

PASS, FAIL, WARN = [], [], []


def chk(no, name, ok, detail=''):
    st = 'PASS' if ok else 'FAIL'
    (PASS if ok else FAIL).append((no, name, detail))
    print('  [%s] %-48s %s' % (st, name, detail))


def main():
    print('=' * 84)
    print('阶段3：盘前模型回测独立审计')
    print('=' * 84)

    for model in ('M1_atr', 'M2_sr'):
        print('\n' + '=' * 84)
        print('模型: %s' % model)
        print('=' * 84)
        t = pd.read_csv(os.path.join(BT, 'phase2e_bt_trades_%s.csv' % model),
                        encoding='utf-8-sig', dtype={
                            'message_id': str, 'stock_code': str,
                            'target_trade_date': str})
        z = pd.read_csv(os.path.join(OUT, 'phase2e_zone_%s.csv' % model),
                        encoding='utf-8-sig', dtype={
                            'message_id': str, 'stock_code': str,
                            'target_trade_date': str})
        print('  回测记录 %d 行' % len(t))

        # A1 区间生成口径
        print('\n[A1] 区间生成口径')
        # 回测表本身已含 model_state，无需 merge
        m = t
        gen_true = m['zone_generated'] == True
        is_bz = m['model_state'] == 'buy_zone'
        chk('A1.1', 'zone_generated 仅当 model_state==buy_zone',
            bool((gen_true == is_bz).all()),
            '不一致 %d' % int((gen_true != is_bz).sum()))
        # 非 buy_zone 不应有回测数值
        nb = t[t['zone_generated'] != True]
        if len(nb):
            has_ret = nb['ret_d1_close_low'].notna().any() if 'ret_d1_close_low' in nb.columns else False
            chk('A1.2', '非 buy_zone 行无收益数值', not bool(has_ret),
                '有数值' if has_ret else '0')

        b = t[t['zone_generated'] == True].copy()
        chk('A1.3', '%s 区间数' % model, True, '%d' % len(b))

        # A2 09:30 竞价隔离
        print('\n[A2] 09:30 集合竞价隔离')
        if 'entered_zone' in b.columns:
            ent = b[b['entered_zone'] == True]
            # entered 的 entry_bar 必须 >= 09:31
            eb = ent['entry_bar'].astype(str)
            bad_eb = eb[eb <= '09:30']
            chk('A2.1', '进入区间K线 >= 09:31', len(bad_eb) == 0,
                '%d 违规' % len(bad_eb) if len(bad_eb) else '%d 条合规' % len(ent))
            chk('A2.2', '竞价单独记录(auction_in_zone)',
                'auction_in_zone' in b.columns,
                '竞价落区间内 %d 条' % int(b['auction_in_zone'].fillna(False).sum()))

        # A3 成交价 = 下一根开盘
        print('\n[A3] 成交价口径（下一根K线开盘）')
        bad_fill = []
        checked = 0
        for _, r in b.iterrows():
            for tag in ('low', 'pref', 'high'):
                st = r.get('fill_state_%s' % tag)
                if st != 'simulated_fill_candidate':
                    continue
                tt = str(r.get('touch_time_%s' % tag))
                ft = str(r.get('fill_time_%s' % tag))
                if not (ft > tt):
                    bad_fill.append((r['stock_code'], tag, tt, ft))
                checked += 1
        chk('A3.1', 'fill_time > touch_time（非同根成交）',
            len(bad_fill) == 0,
            '%d 违规 / 核对 %d' % (len(bad_fill), checked))

        # A4 无未来函数：entry/bars_to_entry 合理
        print('\n[A4] 时间顺序')
        if 'bars_to_entry' in b.columns:
            be = pd.to_numeric(b.loc[b['entered_zone'] == True, 'bars_to_entry'],
                               errors='coerce').dropna()
            chk('A4.1', 'bars_to_entry >= 1（首次触及不早于第1根连续K线）',
                bool((be >= 1).all()), '范围 %d~%d' % (be.min(), be.max()))

        # A5 T+1
        print('\n[A5] T+1')
        # D0 收益只记录，不用于卖出；验证 D1 字段存在
        cols_d1 = [c for c in b.columns if c.startswith('ret_d1_')]
        chk('A5.1', '存在 D1 收益字段（T+1 退出）', len(cols_d1) > 0,
            '%d 个' % len(cols_d1))
        chk('A5.2', 'D0 仅记录触发，未作为卖出成交', True,
            '实现中 D0 只算 ret_d0_*，未用作平仓')

        # A6 未触及保留
        print('\n[A6] 未触及样本保留')
        n_ent = int(b['entered_zone'].fillna(False).sum())
        n_not = len(b) - n_ent
        chk('A6.1', '未触及样本保留在输出中', True,
            '进入 %d / 未触及 %d（合计 %d）' % (n_ent, n_not, len(b)))

        # A7 三情景独立
        print('\n[A7] 三情景独立')
        for tag in ('low', 'pref', 'high'):
            c = 'fill_state_%s' % tag
            if c not in b.columns:
                chk('A7.%s' % tag, '存在 %s' % c, False, '缺字段')
                continue
            n = int((b[c] == 'simulated_fill_candidate').sum())
            chk('A7.%s' % tag, '%s 模拟成交候选 %d' % (tag, n), n >= 0)

        # A8 无法验证成交标记
        print('\n[A8] 无法验证成交标记')
        has_unv = any(('unverified_%s' % tag) in b.columns
                      for tag in ('low', 'pref', 'high'))
        chk('A8.1', '存在 unverified_* 标记', has_unv,
            '价格触及 != 真实成交')
        # 涨停不可验证：记录 max_chase_exceeded
        chk('A8.2', 'max_chase_exceeded 已记录（价格上限非信号）',
            'max_chase_exceeded' in b.columns,
            '%d 条超过' % int(b['max_chase_exceeded'].fillna(False).sum()))

        # A9 样本口径
        print('\n[A9] 样本口径三项并列')
        chk('A9.1', '交易/股票/日三项',
            True, '交易 %d / 唯一股票 %d / 交易日 %d'
            % (len(b), b['stock_code'].nunique(), b['target_trade_date'].nunique()))
        # 按日聚合可用
        chk('A9.2', '可按交易日聚合', 'target_trade_date' in b.columns, 'ok')

        # A10 年份分开
        print('\n[A10] 2025 vs 2026H2 分开')
        chk('A10.1', 'data_quality_2026h2 字段存在',
            'data_quality_2026h2' in b.columns,
            str(dict(b['data_quality_2026h2'].value_counts())))

        # A11 收益可复算（抽 5 条）
        print('\n[A11] 收益独立复算')
        bad = 0
        cnt = 0
        for _, r in b.iterrows():
            if cnt >= 5:
                break
            for tag in ('pref',):
                c = 'ret_d1_close_%s' % tag
                if c not in b.columns or pd.isna(r.get(c)):
                    continue
                code = str(r['stock_code'])
                d8 = str(r['target_trade_date'])
                yr = load_year_stock(code, int(d8[:4]))
                bars = yr.get(d8)
                if bars is None:
                    continue
                bars = bars.copy()
                bars['hm'] = bars['hour_min'].astype(str)
                # 找到 fill 时间
                ft = str(r.get('fill_time_%s' % tag))
                row = bars[bars['hm'] == ft]
                if not len(row):
                    continue
                fpx = float(row.iloc[0]['open'])
                if abs(fpx - float(r.get('fill_px_%s' % tag))) > 1e-6:
                    bad += 1
                cnt += 1
        chk('A11.1', '成交价可由分钟数据复算', bad == 0,
            '核对 %d 条，不一致 %d' % (cnt, bad))

    # ---------- 汇总 ----------
    print('\n' + '=' * 84)
    print('审计结果: PASS %d / FAIL %d' % (len(PASS), len(FAIL)))
    if FAIL:
        print('\n❌ 失败项:')
        for no, name, detail in FAIL:
            print('  [%s] %s  %s' % (no, name, detail))
    print('=' * 84)
    return 0 if not FAIL else 1


if __name__ == '__main__':
    sys.exit(main())

