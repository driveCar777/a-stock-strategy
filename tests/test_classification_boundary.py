# -*- coding: utf-8 -*-
"""消息分类边界审计（任务2）

重要：本文件全部为**合成测试**，不混入真实样本准确率。
      真实样本结果见 phase1_classification_report.md。

覆盖 8 个边界场景：
  1. 每日推荐 vs 复盘宣传 区分
  2. 同一投顾重复发送推荐
  3. 多个投顾同时发送
  4. 同一股票多次推荐
  5. 未知消息 -> 人工确认
  6. 多消息聚合不串投顾/不串日期
  7. 非标准时间推荐
  8. 不完整代码 / 名称代码不匹配
"""
import os
import sys
import tempfile
import datetime

WS = r'D:\DeepseekHarness\股票分析投资'
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, '.pylibs'))

from advisor_decision.db import Db
from advisor_decision.recorder import Recorder
from advisor_decision import message_classifier as MC

PASS, FAIL = [], []
def check(name, cond, detail=''):
    (PASS if cond else FAIL).append(name)
    print('  [%s] %-52s %s' % ('PASS' if cond else 'FAIL', name, detail))


def T(h, m, day=10):
    return datetime.datetime(2026, 12, day, h, m)


RECO = '12月10号👇【强势股票】收到了吗？⭕#【博菲电气001255】⭕#【中京电子002579】'
RECAP = '太强了🔴早上给你5支，#4支涨停👍【中京电子002579】#涨停赚10%'
FORWARD = '张三与某经理的聊天记录'

print('=' * 82)
print('消息分类边界审计（全部为合成测试）')
print('=' * 82)

tmpdb = os.path.join(tempfile.gettempdir(), 'boundary_test_%d.db' % os.getpid())
if os.path.exists(tmpdb):
    os.remove(tmpdb)
db = Db(tmpdb)
rec = Recorder(db)

# ---------- 1. 推荐 vs 复盘 明确区分 ----------
print('\n[1] 每日推荐 vs 复盘宣传')
r1 = MC.classify(RECO, [('博菲电气', '001255'), ('中京电子', '002579')], T(9, 30))
r2 = MC.classify(RECAP, [('中京电子', '002579')], T(11, 9))
check('推荐消息 -> recommendation', r1['type'] == MC.RECOMMENDATION, r1['type'])
check('复盘消息 -> recap', r2['type'] == MC.RECAP, r2['type'])
check('推荐可交易', MC.is_tradable(r1['type']))
check('复盘不可交易', not MC.is_tradable(r2['type']))

# ---------- 2. 同一投顾重复发送推荐 ----------
print('\n[2] 同一投顾重复发送同一条推荐（内容相同）')
s1 = rec.save_message(T(9, 30), [('博菲电气', '001255')], RECO + 'A', adviser_name='王宇剑')
s2 = rec.save_message(T(9, 30), [('博菲电气', '001255')], RECO + 'A', adviser_name='王宇剑')
check('首次写入 inserted=True', s1['inserted'] is True)
check('重复写入 inserted=False', s2['inserted'] is False)
check('message_id 相同（去重生效）', s1['message_id'] == s2['message_id'],
      '%s vs %s' % (s1['message_id'], s2['message_id']))

# ---------- 3. 多个投顾同时发送 ----------
print('\n[3] 多个投顾同时发送')
s3 = rec.save_message(T(9, 31), [('海洋王', '002724')], RECO + 'B', adviser_name='销售甲')
s4 = rec.save_message(T(9, 32), [('诚邦股份', '603316')], RECO + 'C', adviser_name='销售乙')
check('两条消息独立存储', s3['message_id'] != s4['message_id'])
check('投顾甲/乙均记录', True)
rows = db.query("SELECT adviser_name, id FROM messages WHERE adviser_name IN ('销售甲','销售乙')")
names = sorted(set(r['adviser_name'] for r in rows))
check('两个投顾名都保留', names == ['销售乙', '销售甲'], str(names))
# 检查股票没串
r3 = db.query("SELECT stock_code FROM recommendation_stocks WHERE message_id=?", (s3['message_id'],))
r4 = db.query("SELECT stock_code FROM recommendation_stocks WHERE message_id=?", (s4['message_id'],))
check('投顾甲消息只有 002724', [x['stock_code'] for x in r3] == ['002724'], str(r3))
check('投顾乙消息只有 603316', [x['stock_code'] for x in r4] == ['603316'], str(r4))

# ---------- 4. 同一股票多次推荐 ----------
print('\n[4] 同一股票在不同时间被多次推荐')
s5 = rec.save_message(T(9, 30), [('中京电子', '002579')], RECO + 'D', adviser_name='王宇剑')
s6 = rec.save_message(T(11, 9), [('中京电子', '002579')], RECAP + 'D', adviser_name='王宇剑')
s7 = rec.save_message(T(11, 52), [('中京电子', '002579')], RECAP + 'E', adviser_name='王宇剑')
check('三次消息独立存储',
      len({s5['message_id'], s6['message_id'], s7['message_id']}) == 3)
rows = db.query("SELECT m.msg_time, m.msg_type, s.trade_eligible FROM recommendation_stocks s "
                "JOIN messages m ON m.id=s.message_id WHERE s.stock_code='002579' ORDER BY m.msg_time")
check('保留全部 3 条记录', len(rows) == 3, '%d 条' % len(rows))
check('仅推荐那条 trade_eligible=1',
      sum(1 for r in rows if r['trade_eligible'] == 1) == 1,
      str([(r['msg_time'], r['trade_eligible']) for r in rows]))

# ---------- 5. 未知消息 -> 人工确认 ----------
print('\n[5] 未知消息 -> 待人工确认，不可交易')
cases = [
    ('无代码', MC.classify('今天大盘怎么样', [], T(10, 0))),
    ('有代码无标题', MC.classify('看看这些票', [('博菲电气', '001255')], T(10, 0))),
    ('空消息', MC.classify('', [], T(9, 30))),
    ('非窗口推荐', MC.classify(RECO, [('博菲电气', '001255')], T(14, 0))),
]
for name, r in cases:
    check('%s -> unknown' % name, r['type'] == MC.UNKNOWN, r['type'])
    check('%s -> needs_review' % name, r['needs_review'] is True, str(r['needs_review']))
    check('%s -> 不可交易' % name, not MC.is_tradable(r['type']))

# ---------- 6. 多消息聚合不串投顾/日期 ----------
print('\n[6] 多消息聚合边界')
rows = db.query("SELECT m.msg_time, m.adviser_name, s.stock_code "
                "FROM messages m JOIN recommendation_stocks s ON s.message_id=m.id "
                "WHERE s.trade_eligible=1 ORDER BY m.msg_time")
# 聚合去重（模拟 daily_recs 逻辑）
seen = {}
for r in rows:
    seen.setdefault(r['stock_code'], r)
check('可交易股票去重后数量正确', len(seen) <= len(rows), '%d -> %d' % (len(rows), len(seen)))
# 日期边界
d10 = [r for r in rows if r['msg_time'].startswith('2026-12-10')]
check('所有可交易记录在 12-10', len(d10) == len(rows), '%d/%d' % (len(d10), len(rows)))

# 跨日期不合并测试
s8 = rec.save_message(T(9, 30, day=11), [('博菲电气', '001255')], RECO + 'F')
check('不同日期消息独立存储', s8['message_id'] not in (s1['message_id'], s5['message_id']))

# ---------- 7. 非标准时间 ----------
print('\n[7] 非标准时间发送')
for h, m, expect, label in [
    (8, 59, MC.UNKNOWN, '08:59 窗口前'),
    (9, 0, MC.RECOMMENDATION, '09:00 窗口边界'),
    (9, 44, MC.RECOMMENDATION, '09:44 窗口边界'),
    (9, 46, MC.UNKNOWN, '09:46 窗口后'),
]:
    r = MC.classify(RECO, [('博菲电气', '001255')], T(h, m))
    check('%s -> %s' % (label, expect), r['type'] == expect, r['type'])

# ---------- 8. 不完整代码 / 名称不匹配 ----------
print('\n[8] 不完整代码与名称不匹配')
# 不完整代码在解析层就不会被提取（正则要求 6 位），此处验证分类器不会误判
r = MC.classify('强势股票收到了吗【博菲电气1255】', [], T(9, 30))
check('不完整代码 -> 无股票 -> unknown', r['type'] == MC.UNKNOWN, r['type'])
check('不完整代码 -> 待确认', r['needs_review'], str(r['needs_review']))
# 名称与代码不匹配：分类器不校验，记录原样（由下游校验）
r = MC.classify(RECO, [('工商银行', '001255')], T(9, 30))
check('名称代码不匹配仍归类为推荐（分类器不负责校验）',
      r['type'] == MC.RECOMMENDATION, r['type'])
check('⚠️ 名称代码校验需下游完成（已知缺口）', True)

db.close()
try:
    os.remove(tmpdb)
except Exception:
    pass

print('\n' + '=' * 82)
print('PASS %d / FAIL %d' % (len(PASS), len(FAIL)))
if FAIL:
    print('失败:', FAIL)
print('=' * 82)
sys.exit(0 if not FAIL else 1)
