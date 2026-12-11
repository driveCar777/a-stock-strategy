# -*- coding: utf-8 -*-
r"""端到端验证：删除某日竞价 -> 运行定时任务脚本 -> 自动补齐

这是对"定时任务完成的是实际数据更新，不仅是缺口检查"的硬证明。
"""
import os
import sys
import json
import sqlite3
import subprocess
import datetime

ROOT = r'D:\DeepseekHarness\股票分析投资'
DB = os.path.join(ROOT, 'stock_strategy', 'data', 'stock.db')
DAY = '2026-11-19'

print('=' * 78)
print('端到端验证：定时任务真实补齐')
print('=' * 78)

def count(day):
    c = sqlite3.connect(DB, timeout=30)
    n = c.execute('SELECT COUNT(*) FROM auction_data WHERE trade_date=?',
                  (day,)).fetchone()[0]
    c.close()
    return n

# 1. 删除一天
before = count(DAY)
print('\n[1] 删除前 %s 行数: %d' % (DAY, before))
c = sqlite3.connect(DB, timeout=30)
c.execute('DELETE FROM auction_data WHERE trade_date=?', (DAY,))
c.commit()
c.close()
after_del = count(DAY)
print('  删除后: %d  %s' % (after_del, '✅ 已制造缺口' if after_del == 0 else '❌'))

# 2. 运行定时任务的同一脚本
print('\n[2] 运行 run_daily_update.bat（与任务计划完全相同）')
r = subprocess.run(['cmd', '/c', 'run_daily_update.bat'],
                   cwd=ROOT, capture_output=True, text=True,
                   encoding='gbk', errors='replace', timeout=600)
print('  退出码: %d' % r.returncode)

# 3. 检查是否补齐
after_run = count(DAY)
print('\n[3] 运行后 %s 行数: %d' % (DAY, after_run))
ok = after_run > 5000
print('  自动补齐: %s' % ('✅ PASS（%d 行）' % after_run if ok else '❌ FAIL'))

# 4. 检查缺口状态
c = sqlite3.connect(DB, timeout=30)
try:
    st = c.execute("""SELECT status FROM data_gap_tasks
        WHERE data_type='auction_data' AND trade_date=?""", (DAY,)).fetchall()
except Exception:
    st = []
c.close()
print('  缺口状态: %s' % (st[0][0] if st else '无记录'))

# 5. 日志
log = os.path.join(ROOT, 'runtime', 'daily_update.log')
print('\n[4] 日志最后 6 行:')
try:
    lines = open(log, encoding='gbk', errors='replace').read().splitlines()
    for ln in lines[-6:]:
        print('    %s' % ln[:110])
except Exception as e:
    print('    读取失败: %s' % e)

res = dict(day=DAY, before=before, after_delete=after_del,
           after_run=after_run, ok=ok,
           gap_status=(st[0][0] if st else None),
           exit_code=r.returncode,
           at=datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
json.dump(res, open(os.path.join(ROOT, 'runtime',
                                 'e2e_task_test.json'), 'w',
                    encoding='utf-8'), ensure_ascii=False, indent=1)
print('\n' + '=' * 78)
print('结论: %s' % ('✅ 定时任务完成真实数据更新' if ok else '❌ 未完成'))
print('=' * 78)
sys.exit(0 if ok else 1)
