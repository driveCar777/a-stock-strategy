# -*- coding: utf-8 -*-
r"""全市场覆盖清单 + gap 幂等验证 + 补齐任务估算"""
import os
import sys
import json
import sqlite3
import datetime

ROOT = r'D:\DeepseekHarness\股票分析投资'
DB = os.path.join(ROOT, 'stock_strategy', 'data', 'stock.db')
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, '.pylibs'))
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
from daily_data_updater import core as U

OUT = os.path.join(ROOT, 'runtime')
os.makedirs(OUT, exist_ok=True)

print('=' * 78)
print('全市场覆盖清单')
print('=' * 78)

# ---------- 1. gap 幂等验证 ----------
print('\n[1] gap 幂等验证')
for i in range(3):
    U.register_gap('auction_data', '2026-11-10', None, 'test_idem')
c = sqlite3.connect(DB, timeout=30)
n = c.execute("SELECT COUNT(*) FROM data_gap_tasks WHERE trade_date='2026-11-10'").fetchone()[0]
print('  注册3次 -> %d 行  %s' % (n, '✅ PASS' if n == 1 else '❌ FAIL'))
c.execute("DELETE FROM data_gap_tasks WHERE reason='test_idem'")
c.commit()
c.close()

# ---------- 2. 股票宇宙 ----------
print('\n[2] 股票宇宙')
d1 = r'E:\A股数据\1min_全市场'
files = sorted(f.replace('.parquet', '') for f in os.listdir(d1)
               if f.endswith('.parquet'))
print('  1min_全市场 文件: %d 只' % len(files))

c = sqlite3.connect(DB, timeout=60)
auction_codes = set(r[0] for r in c.execute(
    'SELECT DISTINCT ts_code FROM auction_data'))
print('  auction_data 覆盖股票: %d 只' % len(auction_codes))

daily_codes = set(r[0] for r in c.execute(
    'SELECT DISTINCT ts_code FROM daily_bars'))
minute_codes = set(r[0] for r in c.execute(
    'SELECT DISTINCT ts_code FROM minute_bars'))
print('  daily_bars 覆盖: %d 只' % len(daily_codes))
print('  minute_bars 覆盖: %d 只' % len(minute_codes))

# ---------- 3. 覆盖率 ----------
print('\n[3] 覆盖率')
universe = set(files) | auction_codes
print('  有效股票宇宙: %d 只' % len(universe))
cov = dict()
for nm, s in [('daily_bars', daily_codes), ('minute_bars', minute_codes),
              ('auction_data', auction_codes)]:
    cov[nm] = dict(covered=len(s), universe=len(universe),
                   rate=round(100.0 * len(s) / max(1, len(universe)), 3),
                   missing=len(universe - s))
    print('  %-14s %5d / %d  (%.2f%%)  缺 %d'
          % (nm, len(s), len(universe), cov[nm]['rate'], cov[nm]['missing']))

# ---------- 4. 日期范围 ----------
print('\n[4] 日期范围')
ranges = {}
for t, col in [('daily_bars', 'trade_date'), ('minute_bars', 'trade_date'),
               ('auction_data', 'trade_date')]:
    r = c.execute('SELECT MIN(%s),MAX(%s),COUNT(DISTINCT %s) FROM %s'
                  % (col, col, col, t)).fetchone()
    ranges[t] = dict(min=r[0], max=r[1], days=r[2])
    print('  %-14s %s ~ %s  (%d 日)' % (t, r[0], r[1], r[2]))

# ---------- 5. 缺口明细（auction 为例，按日） ----------
print('\n[5] auction 缺口日期（近30交易日）')
cal = U.load_calendar()
today = datetime.date.today().strftime('%Y-%m-%d')
recent = [x for x in cal if x <= today][-30:]
have = set(r[0] for r in c.execute(
    'SELECT DISTINCT trade_date FROM auction_data'))
miss_auction = [x for x in recent if x not in have]
print('  应有 %d 日，实际 %d 日，缺 %d 日'
      % (len(recent), len(recent) - len(miss_auction), len(miss_auction)))
print('  缺失: %s' % miss_auction[:10])

# ---------- 6. 补齐任务估算 ----------
print('\n[6] 补齐任务估算（按接口能力）')
# stk_auction: 1 次调用/交易日 → 全市场一次
# stk_mins: 1 次调用/股票/日 → 241根
n_auction_days = len(miss_auction)
est_auction = n_auction_days * 1
# 分钟：假设补 3 只测试股票 × 缺失日
miss_min = [x for x in recent if x not in
            set(r[0] for r in c.execute(
                'SELECT DISTINCT trade_date FROM minute_bars'
                ' WHERE ts_code="000001.SZ"'))]
est_min = len(miss_min) * 3
# 全市场分钟（若有权限）
est_full_min = n_auction_days * len(universe)
print('  竞价补数: %d 日 × 1 次 = %d 次调用' % (n_auction_days, est_auction))
print('  分钟补数(3股): %d 日 × 3 股 = %d 次调用' % (len(miss_min), est_min))
print('  全市场分钟(3850股×%d日): %d 次调用 ≈ %.1f 小时(@1.2s/次)'
      % (n_auction_days, est_full_min, est_full_min * 1.2 / 3600))
print('  日线: ❌ 无 API 权限，无法下载（只能依赖文件源）')

rows = c.execute('SELECT COUNT(*) FROM minute_bars').fetchone()[0]
c.close()

res = dict(
    generated_at=datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
    universe=len(universe),
    coverage=cov,
    date_ranges=ranges,
    auction_missing_days=miss_auction,
    estimate=dict(auction_calls=est_auction,
                  minute_3stock_calls=est_min,
                  full_market_minute_calls=est_full_min,
                  full_market_hours=round(est_full_min * 1.2 / 3600, 1)),
    api_capability=dict(
        minute='✅ 支持按股票+日期范围下载（已验证）',
        auction='✅ 支持按交易日全市场下载（已验证）',
        daily='❌ 无权限（daily/stk_daily/daily_bar/pro_bar 均 not purchased）',
    ),
)
p = os.path.join(OUT, 'market_coverage.json')
json.dump(res, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('\n已写 %s' % p)
