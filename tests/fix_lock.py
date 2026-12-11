# -*- coding: utf-8 -*-
p = r'D:\DeepseekHarness\股票分析投资\daily_data_updater\core.py'
s = open(p, encoding='utf-8').read()

if "_LOCK_HELD" not in s:
    s = s.replace(
        "LOCK_FILE = os.path.join(STATE_DIR, 'update.lock')",
        "LOCK_FILE = os.path.join(STATE_DIR, 'update.lock')\n"
        "_LOCK_HELD = {'flag': False}")

    s = s.replace(
        "    require_mount()\n    if os.path.exists(LOCK_FILE):",
        "    require_mount()\n"
        "    if _LOCK_HELD['flag']:\n"
        "        raise LockError('本进程已有更新任务在运行')\n"
        "    if os.path.exists(LOCK_FILE):")

    s = s.replace(
        "        os.close(fd)\n        yield",
        "        os.close(fd)\n        _LOCK_HELD['flag'] = True\n        yield")

    s = s.replace(
        "    finally:\n        try:\n            os.remove(LOCK_FILE)\n"
        "        except Exception:\n            pass",
        "    finally:\n        _LOCK_HELD['flag'] = False\n"
        "        try:\n            os.remove(LOCK_FILE)\n"
        "        except Exception:\n            pass")

    open(p, 'w', encoding='utf-8').write(s)
    print('已加入进程内锁状态')
else:
    print('已存在，跳过')
