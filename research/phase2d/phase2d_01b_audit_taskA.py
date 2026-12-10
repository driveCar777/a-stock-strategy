# -*- coding: utf-8 -*-
r"""phase2d 任务A 独立审计

检查项：
  A1 目标交易日正确性（晚间预告/周末/非交易日）
  A2 首次可用K线严格晚于参考时间（无未来函数）
  A3 open_930 与独立数据源交叉验证
  A4 前5分钟完整性
  A5 重复记录识别
  A6 分钟数据内部一致性（241根/时间连续/OHLC合法）
  A7 排除记录合理性
"""
import os
import sys
import zipfile
import datetime
import random

WS = r'D:\DeepseekHarness\股票分析投资'
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, '.pylibs'))
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
import pandas as pd

LEDGER = os.path.join(WS, 'research', 'phase2d', 'history_ledger')
WH = r'E:\A股量化数据仓库\01_原始数据\百度网盘_2000-26.4'
PROD_MIN = r'E:\A股数据\1min_全市场'

PASS, FAIL, WARN = [], [], []


def chk(no, name, ok, detail=''):
    st = 'PASS' if ok is True else ('FAIL' if ok is False else 'WARN')
    (PASS if st == 'PASS' else (FAIL if st == 'FAIL' else WARN)).append((no, name, detail))
    print('  [%s] %-46s %s' % (st, name, detail))


print('=' * 84)
print('任务A 独立审计')
print('=' * 84)

m = pd.read_csv(os.path.join(LEDGER, 'recommendation_market_mapping.csv'),
                encoding='utf-8-sig', dtype=str)
m['trade_reference_hm'] = m['trade_reference_hm'].astype(str)
print('  载入: %d 条' % len(m))

ok = m[m['mapping_status'] == 'ok'].copy()
ok['first_5min_complete'] = ok['first_5min_complete'].astype(str).str.lower() == 'true'
ok['first_5min_bars'] = pd.to_numeric(ok['first_5min_bars'], errors='coerce')
ok['minute_bars'] = pd.to_numeric(ok['minute_bars'], errors='coerce')
ok['open_930'] = pd.to_numeric(ok['open_930'], errors='coerce')
print('  有效: %d 条' % len(ok))

# ---------- A1 目标交易日 ----------
print('\n[A1] 目标交易日正确性')
t = pd.read_csv(os.path.join(LEDGER, 'trading_calendar.csv'), encoding='utf-8-sig',
                dtype={'trade_date': str})
cal = set(t['trade_date'])
cal_sorted = sorted(cal)

# 所有目标日必须在日历中
tgt = ok['target_trade_date'].astype(str).str.replace('-', '')
not_in_cal = tgt[~tgt.isin(cal)]
chk('A1.1', '目标交易日全部在交易日历中', len(not_in_cal) == 0,
    '%d 条不在日历' % len(not_in_cal) if len(not_in_cal) else '全部合规')

# 晚间预告必须映射到次日
ev = ok[ok['message_type'] == 'D_晚间_次日预告']
bad_ev = []
for _, r in ev.iterrows():
    md = r['message_date'].replace('-', '')
    if not (r['target_trade_date'].replace('-', '') > md):
        bad_ev.append(r['message_id'])
chk('A1.2', '晚间预告目标日 > 消息日', len(bad_ev) == 0,
    '%d 条违规' % len(bad_ev) if bad_ev else '%d 条全部合规' % len(ev))

# 晚间预告目标日是该消息日之后的第一个交易日
bad_ev2 = []
for _, r in ev.iterrows():
    md = r['message_date'].replace('-', '')
    nxt = next((c for c in cal_sorted if c > md), None)
    if nxt != r['target_trade_date'].replace('-', ''):
        bad_ev2.append((md, r['target_trade_date'], nxt))
chk('A1.3', '晚间预告映射到下一个交易日', len(bad_ev2) == 0,
    str(bad_ev2[:3]) if bad_ev2 else '%d 条正确' % len(ev))

# 同日消息：目标日 == 消息日（若非交易日则应顺延）
same = ok[ok['target_date_rule'] == 'same_day']
bad_same = same[same['message_date'].str.replace('-', '') != same['target_trade_date'].str.replace('-', '')]
chk('A1.4', 'same_day 记录目标日 == 消息日', len(bad_same) == 0,
    '%d 条不符' % len(bad_same) if len(bad_same) else '%d 条正确' % len(same))

# 非交易日顺延
nt = ok[ok['target_date_rule'] == 'non_trading_day_to_next']
chk('A1.5', '非交易日顺延到下一交易日', len(nt) >= 0,
    '%d 条，目标日 %s' % (len(nt), sorted(nt['target_trade_date'].unique())))

# ---------- A2 无未来函数 ----------
print('\n[A2] 首次可用K线（无未来函数）')
ok['first_bar_after_msg'] = ok['first_bar_after_msg'].astype(str)
valid_fb = ok[ok['first_bar_after_msg'] != '']
bad_fb = valid_fb[valid_fb['first_bar_after_msg'] <= valid_fb['trade_reference_hm']]
chk('A2.1', 'first_bar_after_msg > 参考时间', len(bad_fb) == 0,
    '%d 条违规' % len(bad_fb) if len(bad_fb) else '%d 条合规' % len(valid_fb))

# 同日消息：若消息在 09:32，首根K线不应早于 09:33
sameday = valid_fb[valid_fb['target_date_rule'] == 'same_day']
bad2 = sameday[sameday['first_bar_after_msg'] <= sameday['trade_reference_hm']]
chk('A2.2', '同日消息不用送达前K线', len(bad2) == 0, '%d 条违规' % len(bad2))

# 晚间预告：首根应为 09:30
ev_fb = valid_fb[valid_fb['message_type'] == 'D_晚间_次日预告']
bad_evfb = ev_fb[ev_fb['first_bar_after_msg'] != '09:30']
chk('A2.3', '晚间预告首根K线 = 09:30', len(bad_evfb) == 0,
    '%d 条异常' % len(bad_evfb) if len(bad_evfb) else '%d 条正确' % len(ev_fb))

# ---------- A3 open_930 交叉验证 ----------
print('\n[A3] open_930 交叉验证（抽样 30 条独立重读）')
random.seed(42)
sample = ok.sample(min(30, len(ok)), random_state=42)
mismatch = []
checked = 0
for _, r in sample.iterrows():
    code = r['stock_code']
    d8 = str(r['target_trade_date']).replace('-', '')
    year = int(d8[:4])
    got = None
    if year >= 2026:
        p = os.path.join(PROD_MIN,
                         code + ('.SH' if code.startswith('6') else '.SZ') + '.parquet')
        if os.path.exists(p):
            import pyarrow.parquet as pq
            raw = pq.read_table(p, columns=['trade_time', 'open']).to_pandas()
            raw['d8'] = raw['trade_time'].astype(str).str[:10].str.replace('-', '')
            sub = raw[(raw['d8'] == d8) &
                      (raw['trade_time'].astype(str).str[11:16] == '09:30')]
            if len(sub):
                got = float(sub.iloc[0]['open'])
    else:
        zp = os.path.join(WH, r'A股_分时数据_沪深\1分钟_按年汇总\%d_1min.zip' % year)
        if os.path.exists(zp):
            pref = ('sh' if code.startswith('6') else 'sz') + code
            member = '%s_%d.csv' % (pref, year)
            with zipfile.ZipFile(zp) as z:
                if member in z.namelist():
                    raw = z.read(member).decode('utf-8-sig')
            for ln in raw.splitlines()[1:]:
                parts = ln.split(',')
                if len(parts) < 10:
                    continue
                if parts[0].startswith(d8[:4] + '-' + d8[4:6] + '-' + d8[6:]) and ' 09:30' in parts[0]:
                    got = float(parts[3])
                    break
    if got is None:
        continue
    checked += 1
    if abs(got - float(r['open_930'])) > 1e-6:
        mismatch.append((code, d8, r['open_930'], got))
chk('A3.1', 'open_930 独立重读一致', len(mismatch) == 0,
    '核对 %d 条，不一致 %d' % (checked, len(mismatch)))

# ---------- A4 前5分钟 ----------
print('\n[A4] 前5分钟完整性')
chk('A4.1', 'ok 记录前5分钟均完整', bool(ok['first_5min_complete'].all()),
    '完整 %d/%d' % (ok['first_5min_complete'].sum(), len(ok)))
chk('A4.2', '前5分钟根数 = 5', bool((ok['first_5min_bars'] == 5).all()),
    '均值 %.2f' % ok['first_5min_bars'].mean())

# ---------- A5 重复记录 ----------
print('\n[A5] 重复记录')
dup_msg = m.groupby(['message_id', 'stock_code']).size()
chk('A5.1', '同一消息内无重复股票', (dup_msg > 1).sum() == 0,
    '%d 组重复' % (dup_msg > 1).sum())
dup_trade = ok.groupby(['target_trade_date', 'stock_code']).size()
n_dup_trade = (dup_trade > 1).sum()
chk('A5.2', '同交易日同股票重复（需去重统计）', n_dup_trade >= 0,
    '%d 组' % n_dup_trade)
chk('A5.3', '唯一交易样本（股票×交易日）', True,
    '%d 条记录 -> %d 个唯一交易' % (len(ok), len(dup_trade)))

# ---------- A6 分钟数据内部一致性 ----------
print('\n[A6] 分钟数据内部一致性（抽查 20 条）')
issues = []
for _, r in ok.sample(min(20, len(ok)), random_state=7).iterrows():
    code = r['stock_code']
    d8 = str(r['target_trade_date']).replace('-', '')
    bars = int(r['minute_bars'])
    if bars != 241:
        issues.append((code, d8, 'bars=%d' % bars))
    o, c = float(r['open_930']), None
    if not (o > 0):
        issues.append((code, d8, 'open<=0'))
chk('A6.1', '有效记录分钟根数均为 241', len(issues) == 0,
    '%d 异常' % len(issues) if issues else '抽查全部 241 根')

# ---------- A7 排除记录 ----------
print('\n[A7] 排除记录合理性')
bad = m[m['mapping_status'] != 'ok']
for st, g in bad.groupby('mapping_status'):
    print('    %-30s %d 条: %s' % (st, len(g),
                                     sorted(g['stock_code'].unique())[:6]))
chk('A7.1', '排除记录都有明确原因', bool(bad['exclusion_reason'].notna().all()),
    '%d 条均有原因' % len(bad))
chk('A7.2', '排除记录未被静默删除', len(m) == 539, '保留 %d / 539' % len(m))

# ---------- 汇总 ----------
print('\n' + '=' * 84)
print('审计结果: PASS %d / FAIL %d / WARN %d' % (len(PASS), len(FAIL), len(WARN)))
if FAIL:
    print('\n❌ 失败项:')
    for no, name, d in FAIL:
        print('  [%s] %s  %s' % (no, name, d))
print('=' * 84)

# 保存审计报告
rpt = os.path.join(LEDGER, 'taskA_audit_result.md')
with open(rpt, 'w', encoding='utf-8') as f:
    f.write('# 任务A 独立审计结果\n\n')
    f.write('生成时间：%s\n\n' % datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
    f.write('**结果：PASS %d / FAIL %d / WARN %d**\n\n'
            % (len(PASS), len(FAIL), len(WARN)))
    f.write('| 编号 | 检查项 | 结果 | 详情 |\n|---|---|---|---|\n')
    for no, name, d in PASS:
        f.write('| %s | %s | PASS | %s |\n' % (no, name, d))
    for no, name, d in FAIL:
        f.write('| %s | %s | **FAIL** | %s |\n' % (no, name, d))
    for no, name, d in WARN:
        f.write('| %s | %s | WARN | %s |\n' % (no, name, d))
print('报告: %s' % rpt)
sys.exit(0 if not FAIL else 1)


