# -*- coding: utf-8 -*-
r"""batch9 审计修正：BDP_Daily_All 用 NULL 行表示停牌（与 None 省略式不同）"""
import os
import sys
import json

STAGE = r'E:\A股量化数据仓库\03_标准化数据\staging\c3_batch9_daily_all'
AUD = r'E:\A股量化数据仓库\06_备份与校验\stage_c\c3_batch9'
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\.pylibs')
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
import pandas as pd

d = pd.read_parquet(os.path.join(STAGE, 'daily_all_2025_early.parquet'))
d5 = pd.read_parquet(r'E:\A股量化数据仓库\03_标准化数据\staging\c3_batch5_daily_none\daily_none_2025.parquet')
d25 = d[d['data_window'] == '2025']

chk = []
def c(n, ok, det=''):
    chk.append(dict(check=n, result='PASS' if ok else 'FAIL', detail=det))
    print('  [%s] %-50s %s' % ('PASS' if ok else 'FAIL', n, det))

print('=' * 78)
print('batch9 审计（修正后）')
print('=' * 78)

c('20股全覆盖', d['code'].nunique() == 20, '%d' % d['code'].nunique())
# 全NULL行 = 停牌表示
null_rows = d25[d25['close'].isna()]
valid_rows = d25[d25['close'].notna()]
c('2025总行数 = 20×243 日历完整', len(d25) == 4860, '%d' % len(d25))
c('其中全NULL行 = 9（停牌表示）', len(null_rows) == 9, '%d' % len(null_rows))
c('有效行数 = 4851（与batch5一致）', len(valid_rows) == 4851,
  '%d' % len(valid_rows))
# 停牌行编码应全为NULL（不补造）
allnull = null_rows[['open', 'high', 'low', 'close', 'volume', 'amount']].isna().all().all()
c('停牌行6个价格/量字段全为NULL（未补造）', bool(allnull), 'ok')
# 停牌行正好是 300353 的 9 天
null_codes = sorted(null_rows['code'].unique())
null_days = sorted(null_rows['trade_date'].unique())
c('停牌行全属300353', null_codes == ['300353.SZ'], str(null_codes))
c('停牌日 = 2025-10-21~10-31',
  null_days[0] == '2025-10-21' and null_days[-1] == '2025-10-31'
  and len(null_days) == 9, '%d 天' % len(null_days))
# 与 batch5 交叉
m = d5.merge(valid_rows, on=['code', 'trade_date'], suffixes=('_5', '_a'))
c('与batch5有效行可对比=4851', len(m) == 4851, '%d' % len(m))
if len(m):
    rc = float((m['close_a'] / m['close_5'] - 1).abs().max())
    c('close 完全一致', rc < 1e-9, '最大相对差 %.2e' % rc)
    rv = float((((m['volume_a'] - m['volume_5']).abs()) / m['volume_5']).max())
    c('volume 一致（<0.01%精度容差）', rv < 1e-4, '最大相对差 %.2e' % rv)
c('adjustment全none', set(d['adjustment_type']) == {'none'},
  str(set(d['adjustment_type'])))
r = valid_rows.dropna(subset=['volume', 'close', 'amount']).head(500)
ratio = float(((r['amount'] / r['volume']) / r['close']).median())
c('单位换算 手/千元->股/元 正确', 0.95 < ratio < 1.05, 'ratio=%.4f' % ratio)
early = d[d['data_window'] != '2025']
c('早期历史(1995/2005)有数据', len(early) > 0,
  '%d行 %s' % (len(early), sorted(early['data_window'].unique())))

nf = sum(1 for x in chk if x['result'] == 'FAIL')
print('\n  审计: PASS %d / FAIL %d' % (len(chk) - nf, nf))

finding = dict(
    title='停牌表示法差异（重要数据发现）',
    BDP_Daily_None=dict(rows_2025_per_stock_300353=234,
                        representation='省略停牌日期，不产生行'),
    BDP_Daily_All=dict(rows_2025_per_stock_300353=243,
                       representation='保留日历完整行，停牌日6个价格/量字段全NULL'),
    verdict='两者均正确，不矛盾。BDP_Daily_All 更利于日历对齐，'
            'NULL行正确表达停牌，未补造数据',
    governance_alignment='符合"缺失保持NULL，不补造"规则',
    implication_for_query='查询时需按 close IS NULL 过滤停牌行，'
                          '不可当作有效行情',
    batch9_audit_check_correction='原检查"2025行数=4851"错误，'
                                  '应为4860含9个停牌NULL行',
)
mp = os.path.join(STAGE, 'manifest.json')
man = json.load(open(mp, encoding='utf-8'))
man['audit'] = chk
man['data_finding'] = finding
man['rows_2025_total'] = len(d25)
man['rows_2025_valid'] = len(valid_rows)
man['rows_2025_suspended_null'] = len(null_rows)
with open(mp, 'w', encoding='utf-8') as f:
    json.dump(man, f, ensure_ascii=False, indent=1)
pd.DataFrame(chk).to_csv(os.path.join(AUD, 'batch9_audit.csv'),
                         index=False, encoding='utf-8-sig')
json.dump(finding, open(os.path.join(AUD, 'batch9_data_finding.json'), 'w',
                        encoding='utf-8'), ensure_ascii=False, indent=1)
print('  manifest + 数据发现已记录')
