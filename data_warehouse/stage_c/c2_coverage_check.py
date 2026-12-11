# -*- coding: utf-8 -*-
r"""C2-0：试点覆盖情况核查 + 替代日期方案验证

不改数据，只读核查。
"""
import os
import sys
import io
import zipfile

BASE = r'E:\A股量化数据仓库\01_原始数据\百度网盘_2000-26.4'
SRC012 = r'E:\A股量化数据仓库\01_raw\D盘历史日线'
SRC013 = r'E:\A股量化数据仓库\01_raw\D盘历史日线2'
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\.pylibs')
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
import pandas as pd

STOCKS = ['300353.SZ', '002111.SZ', '000001.SZ']

print('=' * 78)
print('C2-0 试点覆盖核查')
print('=' * 78)

# ---------- 1. 2026-12 覆盖 ----------
print('\n[1] 用户指定试点区间 2026-12-01 ~ 2026-12-10')
ranges = []
for lbl, maxd in [('SRC012', '2025-12-31'), ('SRC013', '2025-12-31'),
                  ('BDP_Daily_None', '2026-04-24'),
                  ('BDP_Daily_Fwd', '2026-04-24'),
                  ('BDP_Daily_Bwd', '2026-04-24'),
                  ('BDP_1d_price', '2026-03-13')]:
    covered = maxd >= '2026-12-10'
    ranges.append(dict(source=lbl, max_date=maxd,
                       covers_target='YES' if covered else 'NO',
                       status='normal' if covered else 'out_of_coverage'))
    print('  %-16s 最大 %s  -> %s' % (lbl, maxd,
                                      '覆盖' if covered else '❌ 不覆盖(out_of_coverage)'))
n_covered = sum(1 for r in ranges if r['covers_target'] == 'YES')
print('\n  结论: %d / %d 个日线源覆盖 2026-12 试点区间' % (n_covered, len(ranges)))
if n_covered == 0:
    print('  🔴 全部不覆盖 -> 无法按指定日期做日线标准化试点')

# ---------- 2. 2025-12 替代区间核查 ----------
print('\n[2] 替代方案核查：2025-12-01 ~ 2025-12-10')
print('  （同月同日、上一年，全部日线源应覆盖）')
# SRC012 2025 交易日
d12 = pd.read_parquet(os.path.join(SRC012, '2025.parquet'),
                      columns=['date', 'code'])
d12['dt'] = pd.to_datetime(d12['date'].astype(str), errors='coerce')
days12 = sorted(set(d12.loc[d12['dt'].between('2025-12-01', '2025-12-10'),
                            'dt'].dt.strftime('%Y-%m-%d')))
print('  SRC012 2025-12 交易日在区间内: %s' % days12)

# 三只股票在 SRC012 中是否存在（code 格式 sz000001 / sh600xxx）
print('\n  三只股票在 SRC012 中的代码格式:')
for s in STOCKS:
    digits = s.split('.')[0]
    for pref in ('sz', 'sh', 'bj'):
        cand = pref + digits
        if cand in set(d12['code'].astype(str)):
            print('    %-12s -> %s  ✅' % (s, cand))
            break
    else:
        print('    %-12s 未在 SRC012 2025 数据中 ❌' % s)

# ---------- 3. BDP 三只股票核查 ----------
print('\n[3] BDP_1d_price 2025-12 覆盖核查')
with zipfile.ZipFile(os.path.join(BASE, r'A股分钟数据\1d_price.zip')) as z:
    names = [n for n in z.namelist() if n.endswith('.parquet')]
    dec = sorted([n for n in names if '202512' in n])
    print('  2025-12 成员数: %d' % len(dec))
    print('  前5: %s' % [os.path.basename(x)[:8] for x in dec[:5]])
    print('  末5: %s' % [os.path.basename(x)[:8] for x in dec[-5:]])
    target = [n for n in dec if any(
        d in n for d in ['20251201', '20251202', '20251203', '20251204',
                         '20251205', '20251208', '20251209', '20251210'])]
    print('  试点区间成员: %s'
          % [os.path.basename(x)[:8] for x in target])
    if target:
        df = pd.read_parquet(io.BytesIO(z.read(target[0])))
        print('  样例 %s: %d 行' % (os.path.basename(target[0]),
                                    len(df)))
        for s in STOCKS:
            hit = df[df['code'].astype(str) == s]
            print('    %-12s %s' % (s, '有' if len(hit) else '无'))

# ---------- 4. 2026-12 有哪些数据可用 ----------
print('\n[4] 2026-12-01 ~ 2026-12-10 实际可用的数据')
avail = [
    ('E:/A股数据/1min_全市场', '2026-12-04', '分钟'),
    ('E:/A股数据/1min_推荐票', '2026-12-04', '分钟'),
    ('E:/A股数据/auction_detail', '2026-12-08', '竞价'),
    ('_data_cache (API)', '2026-12-10', '分钟(7股)'),
]
for p, mx, ty in avail:
    print('  %-28s 至 %s (%s)' % (p, mx, ty))
print('\n  => 2026-12 区间只有分钟/竞价，无日线源')

pd.DataFrame(ranges).to_csv(
    r'E:\A股量化数据仓库\06_备份与校验\stage_c\c2_pilot\c2_pilot_coverage_check.csv'
    if os.path.isdir(r'E:\A股量化数据仓库\06_备份与校验\stage_c\c2_pilot')
    else (os.makedirs(r'E:\A股量化数据仓库\06_备份与校验\stage_c\c2_pilot',
                      exist_ok=True) or
          r'E:\A股量化数据仓库\06_备份与校验\stage_c\c2_pilot\c2_pilot_coverage_check.csv'),
    index=False, encoding='utf-8-sig')
print('\n已写 c2_pilot_coverage_check.csv')
