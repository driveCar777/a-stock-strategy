# -*- coding: utf-8 -*-
"""建立独立测试环境：D:\\DeepseekHarness\\股票分析投资_test

隔离要求：
  * 独立 advisor.db（空库，不复制生产数据）
  * 独立日志目录
  * 独立配置文件
  * 独立 GUI 启动入口
  * 不创建任何定时任务
  * 生产数据库只读，不写入
"""
import os
import sys
import shutil
import subprocess
import datetime

PROD = r'D:\DeepseekHarness\股票分析投资'
TEST = r'D:\DeepseekHarness\股票分析投资_test'

# 需要复制到测试环境的文件（运行时闭包 + 新增模块）
RUNTIME = [
    'wechat_gui.py', 'wechat_auto.py', 'wechat_pick.py', 'live.py',
    'apiclient.py', 'archive_recs.py', 'clipboard_watch.py', 'stock_app.py',
    'engine.py', 'scan.py', 'recs.py', 'strategies.py', 'backtest_lib.py',
]
MODULE_DIRS = ['advisor_decision', 'deploy']
TEST_ASSETS = ['tests/test_message_classifier.py', 'tests/test_phase1_acceptance.py',
               'tests/test_deepseek_connectivity.py']


def log(s=''):
    print(s)


def main(tag=None):
    tag = tag or datetime.datetime.now().strftime('v%Y%m%d_%H%M')
    root = os.path.join(TEST, tag)
    if os.path.exists(root):
        log('❌ 测试目录已存在: %s' % root)
        return 2
    log('=' * 70)
    log('建立测试环境: %s' % root)
    log('=' * 70)

    dirs = ['', 'advisor_decision', 'deploy', 'data', 'logs', 'config', 'tests', 'screenshots']
    for d in dirs:
        os.makedirs(os.path.join(root, d), exist_ok=True)

    # 1. 复制运行时文件
    log('\n[1] 复制运行时文件（%d 个）' % len(RUNTIME))
    n = 0
    for f in RUNTIME:
        src = os.path.join(PROD, f)
        if os.path.exists(src):
            shutil.copy2(src, os.path.join(root, f))
            n += 1
        else:
            log('  ⚠️ 缺失: %s' % f)
    log('  已复制 %d 个' % n)

    # 2. 复制新模块
    log('\n[2] 复制新模块')
    for d in MODULE_DIRS:
        sdir = os.path.join(PROD, d)
        if not os.path.isdir(sdir):
            continue
        tdir = os.path.join(root, d)
        m = 0
        for fn in os.listdir(sdir):
            sp = os.path.join(sdir, fn)
            if os.path.isfile(sp):
                shutil.copy2(sp, os.path.join(tdir, fn))
                m += 1
            elif os.path.isdir(sp) and fn != '__pycache__':
                # deploy/manifests 等子目录
                shutil.copytree(sp, os.path.join(tdir, fn), dirs_exist_ok=True)
        log('  %-20s %d 个文件' % (d, m))

    # 3. 复制测试脚本
    log('\n[3] 复制测试脚本')
    for t in TEST_ASSETS:
        src = os.path.join(PROD, t)
        if os.path.exists(src):
            shutil.copy2(src, os.path.join(root, 'tests', os.path.basename(t)))
            log('  ✓ %s' % os.path.basename(t))
    open(os.path.join(root, 'tests', '__init__.py'), 'w').close()

    # 4. 写测试配置
    log('\n[4] 生成隔离配置')
    cfg = os.path.join(root, 'config', 'test_env.ps1')
    with open(cfg, 'w', encoding='utf-8') as f:
        f.write('# 测试环境变量（source 后生效）\n')
        f.write('$env:ADVISOR_MODE = "test"\n')
        f.write('$env:ADVISOR_DATA_DIR = "%s"\n' % os.path.join(root, 'data').replace('\\', '\\\\'))
        f.write('$env:ADVISOR_DB_PATH = "%s"\n' % os.path.join(root, 'data', 'test_advisor.db').replace('\\', '\\\\'))
        f.write('# 微信 keys 只读复用生产配置\n')
        f.write('$env:MOECT_KEYS = "%s"\n' %
                os.path.join(os.environ.get('LOCALAPPDATA', ''),
                             'Moect', 'archives', '233041016a72dac4', 'keys.json').replace('\\', '\\\\'))
        f.write('# DeepSeek Key 从注册表注入（新进程不继承旧 shell）\n')
        f.write('$k = (Get-ItemProperty "HKCU:\\Environment" -Name "DeepseekAPI" -ErrorAction SilentlyContinue).DeepseekAPI\n')
        f.write('if ($k) { $env:DEEPSEEK_API_KEY = $k }\n')
    log('  ✓ config/test_env.ps1')

    # 5. 写 GUI 启动入口
    log('\n[5] 生成测试启动入口')
    launcher = os.path.join(root, 'run_gui_test.py')
    with open(launcher, 'w', encoding='utf-8') as f:
        f.write('''# -*- coding: utf-8 -*-
"""测试环境 GUI 启动入口（隔离运行，不碰生产数据）"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ.setdefault('ADVISOR_MODE', 'test')
os.environ.setdefault('ADVISOR_DATA_DIR', os.path.join(HERE, 'data'))
os.environ.setdefault('ADVISOR_DB_PATH', os.path.join(HERE, 'data', 'test_advisor.db'))
# 网络代理/编码
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '.pylibs'))
sys.path.insert(0, r'C:\\Users\\<USER>\\.pylibs')

import tkinter as tk
print('测试环境: %s' % HERE)
print('模式: %s' % os.environ.get('ADVISOR_MODE'))
print('数据库: %s' % os.environ.get('ADVISOR_DB_PATH'))

import wechat_gui
app = wechat_gui.App()
app.mainloop()
''')
    log('  ✓ run_gui_test.py')

    # 6. 写冒烟测试
    smoke = os.path.join(root, 'smoke_test.py')
    with open(smoke, 'w', encoding='utf-8') as f:
        f.write('''# -*- coding: utf-8 -*-
"""测试环境冒烟测试：验证隔离与新逻辑可用"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ.setdefault('ADVISOR_MODE', 'test')
os.environ.setdefault('ADVISOR_DATA_DIR', os.path.join(HERE, 'data'))
os.environ.setdefault('ADVISOR_DB_PATH', os.path.join(HERE, 'data', 'test_advisor.db'))
sys.path.insert(0, HERE)
sys.path.insert(0, r'C:\\Users\\<USER>\\.pylibs')

print('=' * 60)
print('测试环境冒烟测试')
print('=' * 60)
print('ADVISOR_MODE      :', os.environ.get('ADVISOR_MODE'))
print('ADVISOR_DATA_DIR  :', os.environ.get('ADVISOR_DATA_DIR'))
print('ADVISOR_DB_PATH   :', os.environ.get('ADVISOR_DB_PATH'))

from advisor_decision.db import Db
from advisor_decision import daily_recs as D
from advisor_decision import config as C

db = Db()
print('数据库版本        :', db.current_version())
print('数据库统计        :', db.stats())

r = D.get_today('2026-12-10')
print()
print(D.format_summary(r))
print()
print('DeepSeek 已配置   :', C.has_deepseek(), '(', C.get_deepseek_key_source(), ')')
db.close()
''')
    log('  ✓ smoke_test.py')

    # 7. 检查隔离
    log('\n[6] 隔离检查')
    dbfile = os.path.join(root, 'data', 'test_advisor.db')
    log('  测试库路径: %s' % dbfile)
    log('  测试库存在: %s（首次运行自动创建）' % os.path.exists(dbfile))
    prod_db = os.path.join(PROD, 'stock_strategy', 'data', 'stock.db')
    log('  生产库未被复制: %s' % (not os.path.exists(os.path.join(root, 'stock.db'))))
    log('  未创建定时任务: ✅（本脚本不调用 schtasks）')

    log('\n' + '=' * 70)
    log('✅ 测试环境建立完成')
    log('   路径: %s' % root)
    log('   启动 GUI: cd "%s" && python run_gui_test.py' % root)
    log('   冒烟测试: cd "%s" && python smoke_test.py' % root)
    log('=' * 70)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else None))
