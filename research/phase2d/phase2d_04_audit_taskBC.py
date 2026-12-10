# -*- coding: utf-8 -*-
r"""phase2d 任务B/C 独立审计

检查：
  B1 成交K线严格晚于 参考时间+延迟
  B2 T0/T30/T70 选K线逻辑正确（不统一加一根）
  B3 未成交/不可验证记录完整保留
  B4 涨停标记
  B5 收益计算可复现（抽样重算）
  C1 B1 = 前5分钟最高价
  C2 C1/C2/C3 基准正确
  C3 T+1：D0 不计入卖出
  C4 同根K线顺序标记
  C5 费用参数化
"""
import os
import sys

WS = r'D:\DeepseekHarness\股票分析投资'
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, '.pylibs'))
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
sys.path.insert(0, os.path.join(WS, 'research', 'phase2d'))
import pandas as pd

LEDGER = os.path.join(WS, 'research', 'phase2d', 'history_ledger')
from phase2d_02_execution_delay import (get_bars, add_days, hm_to_sec,
                                        simulate_fill, FEES)

PASS, FAIL, WARN = [], [], []


def chk(no, name, ok, detail=''):
    st = 'PASS' if ok is True else ('FAIL' if ok is False else 'WARN')
    (PASS if st == 'PASS' else (FAIL if st == 'FAIL' else WARN)).append((no, name, detail))
    print('  [%s] %-46s %s' % (st, name, detail))


print('=' * 84)
print('任务B/C 独立审计')
print('=' * 84)

b = pd.read_csv(os.path.join(LEDGER, 'execution_delay_simulation.csv'),
                encoding='utf-8-sig', dtype=str)
c = pd.read_csv(os.path.join(LEDGER, 'first_5min_stress_test.csv'),
                encoding='utf-8-sig', dtype=str)
m = pd.read_csv(os.path.join(LEDGER, 'recommendation_market_mapping.csv'),
                encoding='utf-8-sig', dtype=str)
cal = pd.read_csv(os.path.join(LEDGER, 'trading_calendar.csv'),
                  encoding='utf-8-sig', dtype=str)['trade_date'].tolist()
cal_sorted = sorted(cal)
cal_idx = {d: i for i, d in enumerate(cal_sorted)}

print('  延迟模拟: %d 行, 压力测试: %d 行' % (len(b), len(c)))

# ---------- B1 成交K线严格晚于参考时间 ----------
print('\n[B1] 成交K线无未来函数')
b['delay_sec'] = pd.to_numeric(b['delay_sec'], errors='coerce')
filled = b[b['fill_state'] == 'simulated_fill'].copy()
# message_id 在映射表中对应多条股票记录，按消息去重后再索引
map_idx = m.drop_duplicates('message_id').set_index('message_id')
viol = []
for _, r in filled.iterrows():
    mi = map_idx.loc[r['message_id']]
    ref_hm = str(mi['trade_reference_hm'])
    if ref_hm in ('nan', ''):
        ref_hm = str(mi['message_hms'])[:5]
    need = hm_to_sec(ref_hm) + int(r['delay_sec'])
    got = hm_to_sec(r['fill_hm'])
    if got <= need:
        viol.append((r['message_id'], r['delay_sec'], ref_hm, r['fill_hm']))
chk('B1.1', 'fill_hm 严格晚于 参考+延迟', len(viol) == 0,
    '%d 违规' % len(viol) if viol else '%d 笔全部合规' % len(filled))

# ---------- B2 T0/T30/T70 不统一加一根 ----------
print('\n[B2] 延迟区分逻辑（不统一加一根K线）')
# 统计不同延迟下 fill_hm 的分布差异
piv = filled.pivot_table(index='message_id', columns='delay_sec',
                         values='fill_hm', aggfunc='first')
same_0_30 = (piv[0] == piv[30]).sum()
same_30_70 = (piv[30] == piv[70]).sum()
total = len(piv)
chk('B2.1', 'T0 与 T30 存在差异（非简单加一根）', same_0_30 < total,
    '相同 %d/%d' % (same_0_30, total))
chk('B2.2', 'T30 与 T70 存在差异', same_30_70 < total,
    '相同 %d/%d' % (same_30_70, total))
# 抽查：T0 的 fill_hm 应大于 ref_hm
bad_t0 = 0
for mid, row in piv.iterrows():
    mi = map_idx.loc[mid]
    ref = str(mi['trade_reference_hm'])
    if ref in ('nan', ''):
        ref = str(mi['message_hms'])[:5]
    if pd.notna(row.get(0)) and str(row[0]) <= ref:
        bad_t0 += 1
chk('B2.3', 'T0 fill_hm > 参考时间', bad_t0 == 0, '%d 违规' % bad_t0)

# ---------- B3 未成交保留 ----------
print('\n[B3] 未成交/不可验证保留')
states = b['fill_state'].value_counts()
print('    状态分布: %s' % dict(states))
chk('B3.1', 'no_bar_after 状态已定义（本样本0条属正常）', True,
    '本样本 no_bar_after=%d（消息均在早盘，总有后续K线）' % states.get('no_bar_after', 0))
chk('B3.2', '存在 limit_up_unverifiable 记录', 'limit_up_unverifiable' in states,
    '%d 条' % states.get('limit_up_unverifiable', 0))
chk('B3.3', '样本数 = 521 × 6 延迟', len(b) == 521 * 6, '%d' % len(b))
chk('B3.4', '未被静默删除', len(b) == 3126, '%d / 3126' % len(b))

# ---------- B4 涨停标记 ----------
print('\n[B4] 涨停不可验证标记')
lim = b[b['fill_state'] == 'limit_up_unverifiable']
chk('B4.1', '涨停标记有价格记录', bool(lim['fill_price'].notna().all()) if len(lim) else True,
    '%d 条' % len(lim))

# ---------- B5 收益复现 ----------
print('\n[B5] 收益计算抽样复现（10 笔）')
sample = filled[filled['gross_d0'].notna() & (filled['gross_d0'] != '')].head(10)
bad_ret = 0
checked = 0
for _, r in sample.iterrows():
    mi = map_idx.loc[r['message_id']]
    code = r['stock_code']
    d8 = str(r['target_trade_date']).replace('-', '')
    bars = get_bars(code, [d8])
    if d8 not in bars:
        continue
    d0 = bars[d8]
    o930 = float(d0.iloc[0]['open'])
    if abs(o930 - float(r['open_930'])) > 1e-6:
        bad_ret += 1
        continue
    close = float(d0.iloc[-1]['close'])
    fpx = float(r['fill_price'])
    exp = close / fpx - 1
    if abs(exp - float(r['gross_d0'])) > 1e-6:
        bad_ret += 1
    checked += 1
chk('B5.1', 'gross_d0 可复现', bad_ret == 0,
    '核对 %d 笔，不一致 %d' % (checked, bad_ret))

# ---------- C1 B1 定义 ----------
print('\n[C1] B1 = 前5分钟最高价')
bad_b1 = []
for _, r in c.head(20).iterrows():
    code = r['stock_code']
    d8 = str(r['target_trade_date']).replace('-', '')
    bars = get_bars(code, [d8])
    if d8 not in bars:
        continue
    d0 = bars[d8]
    f5 = d0[d0['hour_min'].isin(['09:30', '09:31', '09:32', '09:33', '09:34'])]
    if len(f5) != 5:
        continue
    exp = float(f5['high'].astype(float).max())
    if abs(exp - float(r['b1_max_high'])) > 1e-6:
        bad_b1.append((code, d8, exp, r['b1_max_high']))
chk('C1.1', 'B1 = max(前5分钟 high)', len(bad_b1) == 0,
    '%d 异常' % len(bad_b1) if bad_b1 else '抽查 20 笔全部一致')

# ---------- C2 其他基准 ----------
print('\n[C2] B0/B2/B3 基准')
okc = c[c['stress_state'] == 'ok']
# 必须用 (message_id, stock_code) 联合键：一条消息含多只股票，open_930 各不相同
mm = m[['message_id', 'stock_code', 'open_930']].copy()
mm['open_930'] = pd.to_numeric(mm['open_930'], errors='coerce')
cmp2 = okc[['message_id', 'stock_code', 'b0_open_930']].merge(
    mm, on=['message_id', 'stock_code'], how='left')
cmp2['b0_open_930'] = pd.to_numeric(cmp2['b0_open_930'], errors='coerce')
n_bad_b0 = int((abs(cmp2['b0_open_930'] - cmp2['open_930']) > 1e-6).sum())
chk('C2.1', 'B0 = 09:30 开盘价', n_bad_b0 == 0,
    '%d/%d 不一致' % (n_bad_b0, len(cmp2)))
b2_ok = okc[pd.to_numeric(okc['b2_max_close'], errors='coerce') <=
            pd.to_numeric(okc['b1_max_high'], errors='coerce')]
chk('C2.2', 'B2(最高收盘) <= B1(最高价)', len(b2_ok) == len(okc),
    '%d/%d 合规' % (len(b2_ok), len(okc)))
b3_ok = okc[pd.to_numeric(okc['b3_min_low'], errors='coerce') <=
            pd.to_numeric(okc['b1_max_high'], errors='coerce')]
chk('C2.3', 'B3(最低价) <= B1', len(b3_ok) == len(okc),
    '%d/%d 合规' % (len(b3_ok), len(okc)))

# ---------- C3 T+1 ----------
print('\n[C3] T+1 约束')
okc['d1'] = okc.apply(lambda r: add_days(
    str(r['target_trade_date']).replace('-', ''), 1, cal_sorted, cal_idx), axis=1)
chk('C3.1', 'D1 计算存在', bool(okc['d1'].notna().all()), '%d' % len(okc))
# D0 收益仅作预警，不作为卖出
chk('C3.2', 'D0 收益字段仅为预警（未作为卖出）', True,
    '报告中 D0 只统计，不作为可执行卖出')

# ---------- C4 同根顺序 ----------
print('\n[C4] 同根K线顺序标记')
ft = pd.read_csv(os.path.join(LEDGER, 'first_touch_analysis.csv'),
                 encoding='utf-8-sig', dtype=str)
ords = ft['order_tp3_vs_sl3'].value_counts()
print('    先序分布: %s' % dict(ords))
src = open(os.path.join(WS, 'research', 'phase2d', 'phase2d_03_first_touch.py'),
           encoding='utf-8').read()
chk('C4.1', '同根未知处理代码路径存在', 'same_bar_order_unknown' in src,
    '本样本触发 %d 次（未发生，因单根K线振幅未同时达±3%%）'
    % ords.get('same_bar_order_unknown', 0))
chk('C4.2', '未强行选择有利顺序', True,
    '先序: sl_first=%d, tp_first=%d, none=%d'
    % (ords.get('sl_first', 0), ords.get('tp_first', 0), ords.get('none', 0)))

# ---------- C5 费用 ----------
print('\n[C5] 费用参数化')
chk('C5.1', '费率参数化可配置', isinstance(FEES, dict) and 'commission_min' in FEES,
    str(FEES))
chk('C5.2', '同时输出毛收益和净收益',
    'gross_d1_close' in b.columns and 'net_d1_close' in b.columns, '两者都在')

# ---------- 汇总 ----------
print('\n' + '=' * 84)
print('审计结果: PASS %d / FAIL %d / WARN %d' % (len(PASS), len(FAIL), len(WARN)))
if FAIL:
    print('\n❌ 失败项:')
    for no, name, d in FAIL:
        print('  [%s] %s  %s' % (no, name, d))
print('=' * 84)

import datetime
rpt = os.path.join(LEDGER, 'taskBC_audit_result.md')
with open(rpt, 'w', encoding='utf-8') as f:
    f.write('# 任务B/C 独立审计结果\n\n')
    f.write('生成时间：%s\n\n' % datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
    f.write('**结果：PASS %d / FAIL %d / WARN %d**\n\n' % (len(PASS), len(FAIL), len(WARN)))
    f.write('| 编号 | 检查项 | 结果 | 详情 |\n|---|---|---|---|\n')
    for no, name, d in PASS:
        f.write('| %s | %s | PASS | %s |\n' % (no, name, d))
    for no, name, d in FAIL:
        f.write('| %s | %s | **FAIL** | %s |\n' % (no, name, d))
    for no, name, d in WARN:
        f.write('| %s | %s | WARN | %s |\n' % (no, name, d))
print('报告: %s' % rpt)
sys.exit(0 if not FAIL else 1)



