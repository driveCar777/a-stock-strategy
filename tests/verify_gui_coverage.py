# -*- coding: utf-8 -*-
r"""验证 GUI 数据管理页覆盖率看板（任务5）"""
import os
import sys

ROOT = r'D:\DeepseekHarness\股票分析投资'
os.chdir(ROOT)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, '.pylibs'))
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')

print('=' * 78)
print('GUI 数据管理页覆盖率看板验证')
print('=' * 78)

import wechat_gui_v2 as G
app = G.App()
app.withdraw()
app.update_idletasks()
app.refresh_data()
app.update_idletasks()
txt = app.data_txt.get('1.0', 'end')
print(txt[:2600])
app.destroy()

# 断言关键字段
checks = [
    ('含日线覆盖率', '日线' in txt),
    ('含分钟覆盖率', '分钟' in txt),
    ('含竞价覆盖率', '竞价' in txt),
    ('含覆盖率百分比', '%' in txt),
    ('含日期范围', '2026-' in txt),
    ('含日线来源细分', 'derived_1min' in txt or 'aggregated' in txt),
    ('含补数队列', 'P0' in txt),
]
print('\n断言:')
ok = 0
for n, v in checks:
    print('  [%s] %s' % ('PASS' if v else 'FAIL', n))
    ok += 1 if v else 0
print('\n结果: %d/%d PASS' % (ok, len(checks)))
