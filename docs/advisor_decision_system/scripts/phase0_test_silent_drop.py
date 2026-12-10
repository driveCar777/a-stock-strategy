# -*- coding: utf-8 -*-
"""复现 GUI 的静默丢弃：逐只测试 live.latest()"""
import sys
import os
import traceback

WS = r'D:\DeepseekHarness\股票分析投资'
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, '.pylibs'))

import wechat_pick as W
import live

recs = W.read_recent(days=1)
print('read_recent 返回 %d 条' % len(recs))
if not recs:
    sys.exit()
ts, codes, raw = recs[-1]
print('最新消息 %s，解析出 %d 只' % (ts, len(codes)))
print()

MAIN = ('000', '001', '002', '003', '600', '601', '603', '605')
ok = fail = 0
for nm, cd in codes:
    full = cd + ('.SH' if cd.startswith('6') else '.SZ')
    tag = 'MAIN' if cd[:3] in MAIN else 'NON_MAIN'
    try:
        s = live.latest(full)
        if not s:
            print('  %-6s %-6s [%s] -> live.latest 返回 None ✗' % (cd, nm, tag))
            fail += 1
            continue
        px = s.get('price'); pc = s.get('pre_close'); o = s.get('open')
        missing = [k for k, v in [('price', px), ('pre_close', pc), ('open', o)] if not v]
        if missing:
            print('  %-6s %-6s [%s] -> 缺字段 %s  (数据: %s)' % (cd, nm, tag, missing, s))
            fail += 1
            continue
        gap = o / pc - 1
        print('  %-6s %-6s [%s] -> 现价%.2f 开%.2f 昨收%.2f 跳空%+.2f%% ✓'
              % (cd, nm, tag, px, o, pc, 100 * gap))
        ok += 1
    except Exception as e:
        print('  %-6s %-6s [%s] -> 异常 %r ✗' % (cd, nm, tag, e))
        fail += 1

print('\n成功 %d 只，失败 %d 只' % (ok, fail))
print('\nGUI 的代码路径：')
print('  if cd[:3] not in MAIN: continue        <- 板块过滤')
print('  s = live.latest(full)')
print('  if not s: continue                     <- 静默跳过')
print('  if not o or not pc: continue           <- 静默跳过')
print('  except Exception: continue             <- 静默跳过（第135-136行）')
