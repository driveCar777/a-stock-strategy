# -*- coding: utf-8 -*-
r"""phase2e 阶段1：特征正确性审计

重点：
  A1 时间边界：data_cutoff_date 严格 < target_trade_date
  A2 盘前特征不使用 T 日数据（独立重算比对）
  A3 盘中特征只用已完成K线（last_bar < predict_time）
  A4 ATR 计算正确性（独立重算）
  A5 HV 计算正确性
  A6 支撑阻力不使用未来K线
  A7 VWAP 计算与单位
  A8 样本覆盖与按日分布
  A9 NaN 与异常值
"""
import os
import sys
import datetime
from collections import Counter

WS = r'D:\DeepseekHarness\股票分析投资'
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, '.pylibs'))
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
sys.path.insert(0, os.path.join(WS, 'research', 'phase2d'))
import pandas as pd
import numpy as np

OUT = os.path.join(WS, 'research', 'phase2e', 'outputs')
LEDGER = os.path.join(WS, 'research', 'phase2d', 'history_ledger')
REPORTS = os.path.join(WS, 'research', 'phase2e', 'reports')

PASS, FAIL, WARN = [], [], []


def chk(no, name, ok, detail=''):
    st = 'PASS' if ok is True else ('FAIL' if ok is False else 'WARN')
    (PASS if st == 'PASS' else (FAIL if st == 'FAIL' else WARN)).append((no, name, detail))
    print('  [%s] %-46s %s' % (st, name, detail))


def main():
    print('=' * 84)
    print('阶段1：特征正确性审计')
    print('=' * 84)

    f = pd.read_csv(os.path.join(OUT, 'phase2e_model_features.csv'),
                    encoding='utf-8-sig', dtype=str)
    it = pd.read_csv(os.path.join(OUT, 'phase2e_intraday_features.csv'),
                     encoding='utf-8-sig', dtype=str)
    d = pd.read_parquet(os.path.join(OUT, 'daily_cache.parquet'))
    d['date'] = d['date'].astype(str)
    cal = sorted(d['date'].unique())
    cal_idx = {x: i for i, x in enumerate(cal)}
    by_code = {c: g.sort_values('date') for c, g in d.groupby('code')}

    print('  盘前特征: %d 行, 盘中特征: %d 行' % (len(f), len(it)))

    # ---------- A1 时间边界 ----------
    print('\n[A1] 时间边界')
    f['tdate'] = f['target_trade_date'].astype(str)
    f['cutoff'] = f['data_cutoff_date'].astype(str).str.replace('-', '')
    bad = f[f['cutoff'] >= f['tdate']]
    chk('A1.1', 'data_cutoff_date 严格早于 target_trade_date', len(bad) == 0,
        '%d 违规' % len(bad) if len(bad) else '%d 条全部合规' % len(f))

    # cutoff 必须等于 T-1 交易日
    bad_cut = []
    for _, r in f.head(200).iterrows():
        ti = cal_idx.get(r['tdate'])
        if ti is None or ti < 1:
            bad_cut.append((r['tdate'], 'no_cal'))
            continue
        if cal[ti - 1] != r['cutoff']:
            bad_cut.append((r['tdate'], r['cutoff'], cal[ti - 1]))
    chk('A1.2', 'data_cutoff_date == T-1 交易日', len(bad_cut) == 0,
        str(bad_cut[:3]) if bad_cut else '抽查 200 条全部正确')

    # ---------- A2 盘前特征不使用 T 日数据 ----------
    print('\n[A2] 盘前特征无 T 日数据（独立重算）')
    random_rows = f.sample(min(40, len(f)), random_state=42)
    bad_atr = bad_hi = bad_hv = 0
    checked = 0
    for _, r in random_rows.iterrows():
        code = r['stock_code']
        cutoff = r['cutoff']
        g = by_code.get(code)
        if g is None:
            continue
        g_hist = g[g['date'] <= cutoff]
        if len(g_hist) < 21:
            continue
        checked += 1
        # ATR14 独立重算
        n = 14
        seg = g_hist.iloc[-(n + 1):]
        trs = []
        for i in range(1, len(seg)):
            h = float(seg.iloc[i]['high'])
            l = float(seg.iloc[i]['low'])
            pc = float(seg.iloc[i - 1]['close'])
            trs.append(max(h - l, abs(h - pc), abs(l - pc)))
        exp_atr = np.mean(trs)
        got_atr = float(r['atr14'])
        if abs(exp_atr - got_atr) > 1e-6:
            bad_atr += 1
        # high20 独立重算
        exp_hi = float(g_hist.iloc[-20:]['high'].max())
        if abs(exp_hi - float(r['high20'])) > 1e-6:
            bad_hi += 1
        # HV20 独立重算
        seg2 = g_hist.iloc[-21:]['close'].astype(float)
        exp_hv = seg2.pct_change().dropna().std()
        got_hv = float(r['hv20'])
        if abs(exp_hv - got_hv) > 1e-6:
            bad_hv += 1

    chk('A2.1', 'atr14 独立重算一致', bad_atr == 0,
        '核对 %d 条，不一致 %d' % (checked, bad_atr))
    chk('A2.2', 'high20 独立重算一致', bad_hi == 0,
        '核对 %d 条，不一致 %d' % (checked, bad_hi))
    chk('A2.3', 'hv20 独立重算一致', bad_hv == 0,
        '核对 %d 条，不一致 %d' % (checked, bad_hv))

    # 关键：用 T 日数据重算应得到不同结果（证明真的没用 T 日）
    differ = 0
    test_n = 0
    for _, r in random_rows.head(20).iterrows():
        code = r['stock_code']
        cutoff = r['cutoff']
        g = by_code.get(code)
        if g is None:
            continue
        ti = cal_idx.get(r['tdate'])
        if ti is None:
            continue
        g_with_T = g[g['date'] <= r['tdate']]
        if len(g_with_T) < 21:
            continue
        exp_with_T = float(g_with_T.iloc[-20:]['high'].max())
        got = float(r['high20'])
        test_n += 1
        if abs(exp_with_T - got) > 1e-6:
            differ += 1
    chk('A2.4', '含T日重算结果不同（证明未用T日）', differ > 0,
        '%d/%d 条不同' % (differ, test_n))

    # ---------- A3 盘中特征只用已完成K线 ----------
    print('\n[A3] 盘中特征时间边界')
    it['predict_time'] = it['predict_time'].astype(str)
    bad_bar = []
    for _, r in it[it['state'] == 'ok'].iterrows():
        T = r['predict_time']
        lb = str(r['last_bar'])
        if lb >= T:
            bad_bar.append((r['stock_code'], T, lb))
    chk('A3.1', 'last_bar 严格早于 predict_time', len(bad_bar) == 0,
        '%d 违规' % len(bad_bar) if bad_bar else '全部合规')

    # bars_used 应与 last_bar < T 的根数一致
    from phase2d_02_execution_delay import load_year_stock

    def sec_of(hm):
        h, m = hm.split(':')
        return int(h) * 3600 + int(m) * 60

    bad_cnt = []
    sample = it[it['state'] == 'ok'].sample(min(30, len(it)), random_state=7)
    for _, r in sample.iterrows():
        code = r['stock_code']
        d8 = str(r['target_trade_date'])
        yr = load_year_stock(code, int(d8[:4]))
        bars = yr.get(d8)
        if bars is None:
            continue
        bars = bars.copy()
        bars['hm'] = bars['hour_min'].astype(str)
        Tsec = sec_of(r['predict_time'])
        exp = len(bars[bars['hm'].apply(sec_of) < Tsec])
        if exp != int(r['bars_used']):
            bad_cnt.append((code, d8, r['predict_time'], exp, r['bars_used']))
    chk('A3.2', 'bars_used == 已完成K线根数', len(bad_cnt) == 0,
        str(bad_cnt[:2]) if bad_cnt else '抽查 30 条全部一致')

    # ---------- A4/A5 已在 A2 覆盖 ----------
    print('\n[A4/A5] ATR/HV（已在 A2 覆盖）')
    # ATR 为正、ATR% 合理
    atr_pct = pd.to_numeric(f['atr14_pct'], errors='coerce').dropna()
    chk('A4.1', 'atr14_pct 全部为正', bool((atr_pct > 0).all()),
        '范围 %.2f%% ~ %.2f%%' % (100 * atr_pct.min(), 100 * atr_pct.max()))
    chk('A4.2', 'atr14_pct < 20%（异常值检查）', bool((atr_pct < 0.20).all()),
        '最大 %.2f%%' % (100 * atr_pct.max()))

    # ---------- A6 支撑阻力 ----------
    print('\n[A6] 支撑阻力合理性')
    hi20 = pd.to_numeric(f['high20'], errors='coerce')
    lo20 = pd.to_numeric(f['low20'], errors='coerce')
    pc = pd.to_numeric(f['prev_close'], errors='coerce')
    chk('A6.1', 'high20 >= low20', bool((hi20 >= lo20).all()),
        '%d 违规' % int((hi20 < lo20).sum()))
    chk('A6.2', 'high20 >= prev_close 或 差距合理',
        bool((hi20 >= pc).sum() / len(f) > 0.5),
        'high20 >= prev_close 占比 %.1f%%' % (100 * (hi20 >= pc).mean()))
    chk('A6.3', 'high10 <= high20', bool((pd.to_numeric(f['high10'], errors='coerce')
                                           <= hi20 + 1e-9).all()),
        '%d 违规' % int((pd.to_numeric(f['high10'], errors='coerce') > hi20).sum()))

    # ---------- A7 VWAP ----------
    print('\n[A7] VWAP 计算')
    ok = it[it['state'] == 'ok'].copy()
    vw = pd.to_numeric(ok['vwap'], errors='coerce')
    lp = pd.to_numeric(ok['last_price'], errors='coerce')
    hi_s = pd.to_numeric(ok['day_high_so_far'], errors='coerce')
    lo_s = pd.to_numeric(ok['day_low_so_far'], errors='coerce')
    inrange = (vw >= lo_s * 0.999) & (vw <= hi_s * 1.001)
    chk('A7.1', 'VWAP 落在日内高低点区间内', bool(inrange.sum() / len(ok) > 0.99),
        '%.2f%% 合规' % (100 * inrange.mean()))
    chk('A7.2', 'VWAP 为正', bool((vw > 0).all()), '最小 %.2f' % vw.min())
    dev = pd.to_numeric(ok['dev_from_vwap'], errors='coerce').dropna()
    chk('A7.3', 'dev_from_vwap 在合理区间（±30%）',
        bool((dev.abs() < 0.30).all()), '最大偏离 %.2f%%' % (100 * dev.abs().max()))

    # ---------- A8 样本覆盖 ----------
    print('\n[A8] 样本覆盖与按日分布')
    n_tr = len(f)
    n_code = f['stock_code'].nunique()
    n_day = f['tdate'].nunique()
    chk('A8.1', '样本口径：交易/股票/日',
        True, '交易 %d / 唯一股票 %d / 交易日 %d' % (n_tr, n_code, n_day))
    per_day = f.groupby('tdate').size()
    chk('A8.2', '每日样本数分布', True,
        '均值 %.1f，中位 %.0f，最小 %d，最大 %d'
        % (per_day.mean(), per_day.median(), per_day.min(), per_day.max()))
    print('    每日样本数分布:')
    for k, v in sorted(per_day.value_counts().items()):
        print('      %d 只/天: %d 天' % (k, v))

    # 按年
    print('    按年份:')
    for y, g in f.groupby(f['tdate'].str[:4]):
        print('      %s: %d 交易 / %d 股票 / %d 天'
              % (y, len(g), g['stock_code'].nunique(), g['tdate'].nunique()))

    # ---------- A9 NaN ----------
    print('\n[A9] 空值与异常')
    key_cols = ['atr14_pct', 'hv20', 'high20', 'low20', 'ma20', 'prev_close']
    for c in key_cols:
        v = pd.to_numeric(f[c], errors='coerce')
        miss = int(v.isna().sum())
        chk('A9.%s' % c, '%s 无空值' % c, miss == 0, '%d/%d 空' % (miss, len(f)))

    # ---------- 汇总 ----------
    print('\n' + '=' * 84)
    print('审计结果: PASS %d / FAIL %d / WARN %d'
          % (len(PASS), len(FAIL), len(WARN)))
    if FAIL:
        print('\n❌ 失败项:')
        for no, name, d2 in FAIL:
            print('  [%s] %s  %s' % (no, name, d2))
    print('=' * 84)

    # 写报告
    rpt = os.path.join(REPORTS, 'phase2e_feature_audit.md')
    with open(rpt, 'w', encoding='utf-8') as fh:
        fh.write('# 阶段1 特征正确性审计\n\n')
        fh.write('生成时间：%s\n\n'
                 % datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
        fh.write('**结果：PASS %d / FAIL %d / WARN %d**\n\n'
                 % (len(PASS), len(FAIL), len(WARN)))
        fh.write('| 编号 | 检查项 | 结果 | 详情 |\n|---|---|---|---|\n')
        for no, name, d2 in PASS:
            fh.write('| %s | %s | PASS | %s |\n' % (no, name, d2))
        for no, name, d2 in FAIL:
            fh.write('| %s | %s | **FAIL** | %s |\n' % (no, name, d2))
        for no, name, d2 in WARN:
            fh.write('| %s | %s | WARN | %s |\n' % (no, name, d2))
    print('报告: %s' % rpt)
    return 0 if not FAIL else 1


if __name__ == '__main__':
    sys.exit(main())
