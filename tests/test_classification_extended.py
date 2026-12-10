# -*- coding: utf-8 -*-
"""阶段1 扩大消息分类测试

三部分：
  A. 真实消息混淆矩阵（13 条，全部可读历史）
  B. 格式变体鲁棒性测试（合成，覆盖已知格式变化）
  C. 覆盖度与样本不足说明

输出：phase1_classification_report.md
"""
import os
import sys
import datetime
from collections import Counter, defaultdict

WS = r'D:\DeepseekHarness\股票分析投资'
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, '.pylibs'))

from advisor_decision import message_classifier as MC
import wechat_pick as W

OUT_DIR = os.path.join(WS, 'docs', 'advisor_decision_system')
os.makedirs(OUT_DIR, exist_ok=True)

# ============ A. 真实消息混淆矩阵 ============
# 人工标注（基于原文内容逐条判断）
GROUND_TRUTH = {
    '2026-12-08 13:57': ('forward_history', '标题含"与...的聊天记录"，165 只'),
    '2026-12-08 13:58': ('forward_history', '标题含"与...的聊天记录"，154 只'),
    '2026-12-08 13:59': ('forward_history', '标题含"与...的聊天记录"，97 只'),
    '2026-12-08 19:00': ('recap', '"4支涨停""赚10%"等宣传话术'),
    '2026-12-08 20:44': ('recap', '"精准1支""买点12.97-13.49"等'),
    '2026-12-09 09:29': ('recommendation', '"12月9号强势股票收到了吗"，09:29'),
    '2026-12-09 10:22': ('recap', '"川润股份又大涨了""T+1收获16%"'),
    '2026-12-09 10:52': ('recap', '"这16个点就是你的"'),
    '2026-12-09 11:21': ('recap', '同上，重复发送'),
    '2026-12-09 18:49': ('recap', '"2天连续送你""今天赚涨停"'),
    '2026-12-10 09:30': ('recommendation', '"12月10号强势股票收到了吗"，09:30'),
    '2026-12-10 11:09': ('recap', '"早上给你5支，4支涨停"'),
    '2026-12-10 11:52': ('recap', '"中京电子精准1支"，含买点卖点'),
}

recs = W.read_recent(days=365)
print('=' * 78)
print('A. 真实消息分类（%d 条，微信库全部可读历史）' % len(recs))
print('=' * 78)

rows = []
conf = defaultdict(lambda: defaultdict(int))  # conf[truth][pred]
for ts, codes, raw in recs:
    key = ts.strftime('%Y-%m-%d %H:%M')
    pred = MC.classify(raw, codes, ts)
    truth = GROUND_TRUTH.get(key, ('?', ''))[0]
    rows.append(dict(time=key, n=len(codes), truth=truth, pred=pred['type'],
                     confidence=pred['confidence'], needs_review=pred['needs_review'],
                     ok=(truth == pred['type']),
                     note=GROUND_TRUTH.get(key, ('', ''))[1],
                     reasons='; '.join(pred['reasons'])))
    if truth != '?':
        conf[truth][pred['type']] += 1
    mark = '✅' if truth == pred['type'] else ('⚠️' if truth == '?' else '❌')
    print('%s %s  股票%3d  真值=%-16s 预测=%-16s 置信=%-6s' %
          (mark, key, len(codes), truth, pred['type'], pred['confidence']))

# 混淆矩阵
print('\n  ---- 混淆矩阵 ----')
types = ['recommendation', 'recap', 'forward_history', 'unknown']
print('  %-18s %s' % ('真值\\预测', '  '.join('%-16s' % t for t in types)))
for t in types:
    if not conf[t]:
        continue
    line = '  %-18s ' % t
    for p in types:
        line += '%-16s  ' % (conf[t][p] if conf[t][p] else '.')
    print(line)

correct = sum(1 for r in rows if r['ok'])
total = sum(1 for r in rows if r['truth'] != '?')
print('\n  正确 %d / %d' % (correct, total))

# ============ B. 格式变体鲁棒性测试 ============
print('\n' + '=' * 78)
print('B. 格式变体鲁棒性测试（合成样本）')
print('=' * 78)


def mk(text, codes, hh, mm):
    return (text, codes, datetime.datetime(2026, 12, 10, hh, mm))


VARIANTS = [
    # --- 推荐格式变体 ---
    ('推荐-标准', mk('12月10号👇【强势股票】收到了吗？⭕#【博菲电气001255】', [('博菲电气', '001255')], 9, 30), 'recommendation'),
    ('推荐-无空格', mk('12月10号【强势股票】收到了吗【博菲电气001255】', [('博菲电气', '001255')], 9, 29), 'recommendation'),
    ('推荐-代码在前', mk('12月10号强势股票收到了吗【001255 博菲电气】', [('博菲电气', '001255')], 9, 31), 'recommendation'),
    ('推荐-多只', mk('12月10号强势股票收到了吗【博菲电气001255】【中京电子002579】', [('博菲电气', '001255'), ('中京电子', '002579')], 9, 30), 'recommendation'),
    ('推荐-窗口边缘09:44', mk('12月10号强势股票收到了吗【博菲电气001255】', [('博菲电气', '001255')], 9, 44), 'recommendation'),
    # --- 非典型时间 ---
    ('推荐-窗口外08:00', mk('12月10号强势股票收到了吗【博菲电气001255】', [('博菲电气', '001255')], 8, 0), 'unknown'),
    ('推荐-窗口外14:00', mk('12月10号强势股票收到了吗【博菲电气001255】', [('博菲电气', '001255')], 14, 0), 'unknown'),
    # --- 宣传变体 ---
    ('宣传-涨停', mk('早上给你5支，4支涨停赚10%【中京电子002579】', [('中京电子', '002579')], 11, 9), 'recap'),
    ('宣传-买点', mk('精准1支操作，买点15.58-16.22，卖点【中京电子 002579】', [('中京电子', '002579')], 11, 52), 'recap'),
    ('宣传-内部', mk('内部盘前单独通知买进，2天获利16%【川润股份002272】', [('川润股份', '002272')], 10, 22), 'recap'),
    ('宣传-办卡', mk('回复【8】598/24个月怎么办理【博菲电气 001255】', [('博菲电气', '001255')], 20, 44), 'recap'),
    # --- 转发记录 ---
    ('转发-聊天记录', mk('张三与某经理的聊天记录，包含多只股票', [('股票%d' % i, '%06d' % i) for i in range(50, 60)], 13, 57), 'forward_history'),
    ('转发-大量代码', mk('历史推荐汇总' + ''.join('【%06d】' % i for i in range(50, 65)), [('x', '%06d' % i) for i in range(50, 65)], 13, 58), 'forward_history'),
    # --- 无法确定 ---
    ('未知-无代码', mk('今天大盘怎么样', [], 10, 0), 'unknown'),
    ('未知-有代码无标题', mk('看看这些票', [('博菲电气', '001255')], 10, 0), 'unknown'),
    ('未知-空消息', mk('', [], 9, 30), 'unknown'),
]

ok = bad = 0
vrows = []
for name, (text, codes, ts), expect in VARIANTS:
    r = MC.classify(text, codes, ts)
    good = r['type'] == expect
    if good:
        ok += 1
    else:
        bad += 1
    vrows.append(dict(name=name, expect=expect, pred=r['type'], ok=good,
                      needs_review=r['needs_review'],
                      reasons='; '.join(r['reasons'])[:120]))
    print('  %s %-20s 期望=%-16s 预测=%-16s 待确认=%s'
          % ('✅' if good else '❌', name, expect, r['type'], r['needs_review']))
    if not good:
        for reason in r['reasons']:
            print('       - %s' % reason)

print('\n  变体测试: 正确 %d / %d' % (ok, len(VARIANTS)))

# ============ C. 输出报告 ============
md = ['# 阶段1 消息分类测试报告\n',
      '生成时间：%s\n' % datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
      '## 重要说明：样本量不足\n',
      '**微信库当前只有 %d 条可读消息**（`read_recent` 上限，历史转发记录不含原始文本）。\n' % len(recs),
      '这是**极小样本**，不足以证明分类器在长期真实场景下的稳定性。\n',
      '本轮补充了 **%d 条合成格式变体**测试鲁棒性，但合成样本不能替代真实样本。\n' % len(VARIANTS),
      '',
      '## A. 真实消息分类结果\n',
      '| 时间 | 股票数 | 人工标注 | 分类结果 | 置信度 | 待确认 | 正确 |',
      '|---|---|---|---|---|---|---|']
for r in rows:
    md.append('| %s | %d | %s | %s | %s | %s | %s |'
              % (r['time'], r['n'], r['truth'], r['pred'], r['confidence'],
                 '是' if r['needs_review'] else '否', '✅' if r['ok'] else '❌'))
md.append('')
md.append('**正确 %d / %d**\n' % (correct, total))

md.append('### 混淆矩阵\n')
md.append('| 真值＼预测 | ' + ' | '.join(types) + ' |')
md.append('|---|' + '---|' * len(types))
for t in types:
    if not conf[t]:
        continue
    md.append('| %s | ' % t + ' | '.join(str(conf[t][p]) if conf[t][p] else '.' for p in types) + ' |')
md.append('')

md.append('## B. 格式变体鲁棒性\n')
md.append('| 用例 | 期望 | 结果 | 正确 | 待确认 |')
md.append('|---|---|---|---|---|')
for r in vrows:
    md.append('| %s | %s | %s | %s | %s |'
              % (r['name'], r['expect'], r['pred'],
                 '✅' if r['ok'] else '❌', '是' if r['needs_review'] else '否'))
md.append('')
md.append('**正确 %d / %d**\n' % (ok, len(VARIANTS)))

md.append('## C. 各类型样本覆盖度\n')
md.append('| 类型 | 真实样本数 | 合成样本数 | 评估 |')
md.append('|---|---|---|---|')
cnt = Counter(r['truth'] for r in rows)
vcnt = Counter(v[2] for v in VARIANTS)
for t in types:
    n = cnt.get(t, 0)
    vn = vcnt.get(t, 0)
    if n == 0:
        judge = '❌ 无真实样本，仅有合成'
    elif n < 3:
        judge = '⚠️ 真实样本极少（%d），结论弱' % n
    else:
        judge = '✅ 有 %d 条真实样本' % n
    md.append('| %s | %d | %d | %s |' % (t, n, vn, judge))
md.append('')

md.append('## D. 明确无法确认的项\n')
md.append('1. **同一天多条真实推荐**：当前 13 条中只有 12-10 一天同时有推荐+宣传，**没有"同一天两条真实推荐"的真实样本**')
md.append('2. **多个投顾同时推荐**：13 条全部来自同一个微信会话（`25984983007434961@openim`），**没有多投顾样本**')
md.append('3. **同一投顾多次发送推荐**：无样本')
md.append('4. **长期格式变化**：仅有 3 天数据，无法验证格式漂移')
md.append('5. **非交易时段推荐**：无真实样本（合成测试已覆盖）')
md.append('')
md.append('## E. 结论\n')
md.append('- 真实样本 %d 条，分类正确 %d 条（%.0f%%）' % (len(recs), correct, 100 * correct / total if total else 0))
md.append('- 合成变体 %d 条，正确 %d 条（%.0f%%）' % (len(VARIANTS), ok, 100 * ok / len(VARIANTS)))
md.append('- **真实样本量不足以宣称分类器已在生产环境验证**')
md.append('- 建议：继续每日累积真实消息，至少 100 条后再评估')

p = os.path.join(OUT_DIR, 'phase1_classification_report.md')
open(p, 'w', encoding='utf-8').write('\n'.join(md))
print('\n已生成 %s' % p)
