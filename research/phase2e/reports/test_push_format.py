# -*- coding: utf-8 -*-
"""发送格式测试推送（用今天真实数据，标题标注为测试）"""
import sys
import os
import datetime

WS = r'D:\DeepseekHarness\股票分析投资'
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, '.pylibs'))
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')

import wechat_auto as wa
import wechat_pick as wp
import live

DATA = [('中百集团', '000759'), ('东信和平', '002017'), ('梦网科技', '002123'),
        ('电科网安', '002268'), ('南宁百货', '600712')]

picks = []
for nm, cd in DATA:
    full = cd + ('.SH' if cd.startswith('6') else '.SZ')
    try:
        s = live.latest(full)
        if not s:
            continue
        px = s['price']
        pc = s['pre_close']
        o = s.get('open')
        if not o or not pc:
            continue
        gap = o / pc - 1
        pos = px / o - 1
        v, why = wp.judge(gap, pos)
        picks.append(dict(code=cd, name=nm, px=px, open=o, pc=pc,
                          gap=gap, pos=pos, verdict=v, why=why))
    except Exception as e:
        print('跳过 %s: %s' % (cd, e))

ts = datetime.datetime.now()
msg, buys = wa.format_alert(picks, ts)
title = '【格式测试】' + wa.format_title(picks, ts)

print('标题: %s' % title)
print('正文:')
print(msg)
print()
print('正在推送…')
resp = wa.push_wechat(title, msg)
print('推送返回: %s' % resp)
