# -*- coding: utf-8 -*-
"""消息分类器验证：用 2026-12-08 ~ 12-10 的 13 条真实消息回归测试"""
import os
import sys

WS = r'D:\DeepseekHarness\股票分析投资'
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, '.pylibs'))

from advisor_decision import message_classifier as MC
import wechat_pick as W

recs = W.read_recent(days=3)
print('读回 %d 条真实消息\n' % len(recs))

EXPECT = {
    '2026-12-08 13:57': 'forward_history',
    '2026-12-08 13:58': 'forward_history',
    '2026-12-08 13:59': 'forward_history',
    '2026-12-08 19:00': 'recap',
    '2026-12-08 20:44': 'recap',
    '2026-12-09 09:29': 'recommendation',
    '2026-12-09 10:22': 'recap',
    '2026-12-09 10:52': 'recap',
    '2026-12-09 11:21': 'recap',
    '2026-12-09 18:49': 'recap',
    '2026-12-10 09:30': 'recommendation',
    '2026-12-10 11:09': 'recap',
    '2026-12-10 11:52': 'recap',
}

ok = bad = 0
for ts, codes, raw in recs:
    key = ts.strftime('%Y-%m-%d %H:%M')
    r = MC.classify(raw, codes, ts)
    exp = EXPECT.get(key, '?')
    mark = '✅' if r['type'] == exp else ('⚠️' if exp == '?' else '❌')
    if exp != '?':
        if r['type'] == exp:
            ok += 1
        else:
            bad += 1
    print('%s %s  股票%3d  判定=%-16s 期望=%-16s 置信=%-6s 待确认=%s'
          % (mark, key, len(codes), r['type'], exp, r['confidence'], r['needs_review']))
    for reason in r['reasons']:
        print('       - %s' % reason)

print('\n回归结果: 正确 %d，错误 %d' % (ok, bad))
print('\n关键验证:')
tradable = [ts for ts, codes, raw in recs if MC.is_tradable(MC.classify(raw, codes, ts)['type'])]
print('  判定为可交易的推荐: %d 条' % len(tradable))
for ts in tradable:
    print('    %s' % ts.strftime('%Y-%m-%d %H:%M'))
