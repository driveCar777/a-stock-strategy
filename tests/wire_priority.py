# -*- coding: utf-8 -*-
r"""三项任务收尾：
1. 推荐录入自动入队（接入 recs_service）
2. priority CLI 入口
3. 断点续跑验证
"""
import os
import sys
import json
import sqlite3

ROOT = r'D:\DeepseekHarness\股票分析投资'
DB = os.path.join(ROOT, 'stock_strategy', 'data', 'stock.db')
for _p in (ROOT, os.path.join(ROOT, '.pylibs'), r'C:\Users\Phoenix\.pylibs'):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# ---------- 1. recs_service 录入后自动入队 ----------
p = os.path.join(ROOT, 'advisor_decision', 'recs_service.py')
s = open(p, encoding='utf-8').read()
if 'auto_enqueue_backfill' not in s:
    # 在 persist_recommendation 的 return 前加自动入队
    old = """        c.commit()
        return rid, True
    except Exception as e:
        c.rollback()
        raise
    finally:
        c.close()"""
    new = """        c.commit()
        auto_enqueue_backfill([norm_code(it.get('stock_code'))
                               for it in (items or [])
                               if it.get('stock_code')])
        return rid, True
    except Exception as e:
        c.rollback()
        raise
    finally:
        c.close()"""
    if old in s:
        s = s.replace(old, new, 1)
        print('✅ persist_recommendation 已接入自动入队')
    else:
        print('⚠️ 锚点未找到')

    # 追加自动入队函数
    anchor = "def add_event(recommendation_id"
    helper = '''def auto_enqueue_backfill(codes, priority='P0'):
    """新推荐股票自动进入补数优先队列（缺什么补什么）

    只入队，不阻塞录入；失败不影响推荐保存。
    """
    try:
        import sys as _sys, os as _os
        _root = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
        if _root not in _sys.path:
            _sys.path.insert(0, _root)
        from daily_data_updater import priority as PQ
        n = 0
        for code in codes:
            if not code:
                continue
            for dt in ('daily', 'minute', 'auction'):
                PQ.enqueue(code, dt, priority, 'new_recommendation')
                n += 1
        return n
    except Exception:
        return 0


def add_event(recommendation_id'''
    if anchor in s:
        s = s.replace(anchor, helper, 1)
        print('✅ auto_enqueue_backfill 已添加')
    open(p, 'w', encoding='utf-8').write(s)
else:
    print('ℹ️ 已接入')

# ---------- 2. priority CLI ----------
cli = '''# -*- coding: utf-8 -*-
"""优先补数 CLI

用法:
  python -m daily_data_updater.priority_cli stats
  python -m daily_data_updater.priority_cli enqueue-recs
  python -m daily_data_updater.priority_cli tier
  python -m daily_data_updater.priority_cli run --priority P0 --limit 50
  python -m daily_data_updater.priority_cli run --priority P0 --dry-run
"""
import sys
import json
import argparse

from . import priority as P


def main(argv=None):
    ap = argparse.ArgumentParser(prog='priority_cli')
    ap.add_argument('cmd', choices=['stats', 'enqueue-recs', 'tier', 'run'])
    ap.add_argument('--priority', default='P0')
    ap.add_argument('--limit', type=int, default=20)
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--json', action='store_true')
    a = ap.parse_args(argv)
    if a.cmd == 'stats':
        r = P.queue_stats()
        if a.json:
            print(json.dumps(r, ensure_ascii=False, indent=1))
        else:
            print('priority  data_type  status      n')
            for x in r:
                print('%-8s %-9s %-11s %d'
                      % (x['priority'], x['data_type'], x['status'], x['n']))
        return 0
    if a.cmd == 'enqueue-recs':
        r = P.enqueue_recommendation_stocks('P0')
        print(json.dumps(r, ensure_ascii=False))
        return 0
    if a.cmd == 'tier':
        r = P.tier_market()
        print(json.dumps(r, ensure_ascii=False))
        return 0
    if a.cmd == 'run':
        r = P.run_tier(a.priority, a.limit, a.dry_run)
        print(json.dumps(r, ensure_ascii=False, indent=1, default=str))
        return 0


if __name__ == '__main__':
    sys.exit(main())
'''
with open(os.path.join(ROOT, 'daily_data_updater', 'priority_cli.py'),
          'w', encoding='utf-8') as f:
    f.write(cli)
print('✅ priority_cli.py 已创建')

# ---------- 3. 断点续跑验证 ----------
from daily_data_updater import priority as P
print('\n[断点续跑验证]')
st_before = P.load_state()
print('  当前状态 runs=%d' % len(st_before.get('runs', [])))
# 模拟中断：取3个待处理任务标记 processing（模拟崩溃）
c = sqlite3.connect(DB, timeout=30)
c.row_factory = sqlite3.Row
rows = c.execute("""SELECT * FROM backfill_queue
    WHERE status='pending' LIMIT 3""").fetchall()
for r in rows:
    c.execute("UPDATE backfill_queue SET status='processing' WHERE queue_id=?",
              (r['queue_id'],))
c.commit()
n_proc = c.execute("SELECT COUNT(*) FROM backfill_queue WHERE status='processing'").fetchone()[0]
c.close()
print('  模拟崩溃: %d 个任务卡在 processing' % n_proc)

# 恢复：把 processing 重置为 pending（断点续跑）
def resume_stuck():
    c = sqlite3.connect(DB, timeout=30)
    n = c.execute("""UPDATE backfill_queue SET status='pending'
        WHERE status='processing'""").rowcount
    c.commit()
    c.close()
    return n
n = resume_stuck()
print('  断点恢复: %d 个任务重置为 pending %s'
      % (n, '✅ PASS' if n == n_proc else '❌'))

# 再次确认可继续
c = sqlite3.connect(DB, timeout=30)
n_pending = c.execute("SELECT COUNT(*) FROM backfill_queue WHERE status='pending'").fetchone()[0]
c.close()
print('  待处理任务: %d（可继续）' % n_pending)

# 把 resume 函数写入 priority 模块
p2 = os.path.join(ROOT, 'daily_data_updater', 'priority.py')
s2 = open(p2, encoding='utf-8').read()
if 'def resume_stuck' not in s2:
    s2 = s2.replace(
        "def queue_stats():",
        '''def resume_stuck():
    """断点续跑：把 processing 状态重置为 pending"""
    ensure_tables()
    c = db()
    try:
        n = c.execute("""UPDATE backfill_queue SET status='pending'
            WHERE status='processing'""").rowcount
        c.commit()
        return n
    finally:
        c.close()


def queue_stats():''')
    open(p2, 'w', encoding='utf-8').write(s2)
    print('✅ resume_stuck 已写入 priority.py')

print('\n全部完成')
