# -*- coding: utf-8 -*-
"""阶段1 验收测试：数据库 + 记录器 + 消息分类全链路

用真实微信消息（只读）跑通：
  读取 -> 分类 -> 落库 -> 查询 -> 去重 -> 状态 -> 错误
"""
import os
import sys
import tempfile

WS = r'D:\DeepseekHarness\股票分析投资'
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, '.pylibs'))

from advisor_decision.db import Db
from advisor_decision.recorder import Recorder
from advisor_decision import message_classifier as MC

PASS, FAIL = [], []
def check(name, cond, detail=''):
    (PASS if cond else FAIL).append(name)
    print('  [%s] %-44s %s' % ('PASS' if cond else 'FAIL', name, detail))

# 用独立测试库
tmpdb = os.path.join(tempfile.gettempdir(), 'advisor_test_%d.db' % os.getpid())
if os.path.exists(tmpdb):
    os.remove(tmpdb)

print('=' * 74)
print('阶段1 验收测试')
print('=' * 74)

# ---------- 1. 数据库建表 ----------
print('\n[1] 数据库建表与版本')
db = Db(tmpdb)
check('schema_version = 1', db.current_version() == 1, str(db.current_version()))
st = db.stats()
check('messages 表存在', st['messages'] == 0)
check('recommendation_stocks 表存在', st['recommendation_stocks'] == 0)
check('processing_status 表存在', st['processing_status'] == 0)
check('error_log 表存在', st['error_log'] == 0)
check('analysis_records 表存在', st['analysis_records'] == 0)

# ---------- 2. 真实消息落库 ----------
print('\n[2] 真实微信消息 -> 分类 -> 落库')
import wechat_pick as W
recs = W.read_recent(days=3)
check('读到真实消息', len(recs) > 0, '%d 条' % len(recs))

rec = Recorder(db)
results = []
for ts, codes, raw in recs:
    r = rec.save_message(ts, codes, raw)
    results.append((ts, codes, r))

from collections import Counter
tc = Counter(r['msg_type'] for _, _, r in results)
print('    分类分布: %s' % dict(tc))
check('识别出 recommendation', tc.get('recommendation', 0) >= 2, str(tc.get('recommendation')))
check('识别出 recap', tc.get('recap', 0) >= 5, str(tc.get('recap')))
check('识别出 forward_history', tc.get('forward_history', 0) >= 3, str(tc.get('forward_history')))

# ---------- 3. 去重 ----------
print('\n[3] 重复写入去重')
before = db.stats()['messages']
ts0, codes0, raw0 = recs[-1]
r1 = rec.save_message(ts0, codes0, raw0)
after = db.stats()['messages']
check('重复消息不新增行', before == after, 'before=%d after=%d' % (before, after))
check('重复消息返回 inserted=False', r1['inserted'] is False)

# ---------- 4. 查询当天推荐 ----------
print('\n[4] 查询当天可交易推荐')
for d in ['2026-12-09', '2026-12-10']:
    recs_today = rec.today_recommendations(d)
    print('    %s: %d 只 -> %s' % (d, len(recs_today),
                                   [(x['stock_code'], x['stock_name']) for x in recs_today]))
    check('%s 有推荐' % d, len(recs_today) > 0)

# 关键：宣传消息的股票不应进入可交易列表
d = '2026-12-10'
eligible = {x['stock_code'] for x in rec.today_recommendations(d)}
summary = rec.message_summary(d)
print('    12-10 消息分类:')
for s in summary:
    print('      %s %-16s 待确认=%s' % (s['msg_time'][11:], s['msg_type'], s['needs_review']))
# 11:52 宣传消息只有 002579，但 09:30 推荐也有 002579，所以应在列表里
# 验证：宣传消息本身的 trade_eligible 应为 0
rows = db.query("SELECT s.stock_code, s.trade_eligible FROM recommendation_stocks s "
                "JOIN messages m ON m.id=s.message_id "
                "WHERE m.msg_type='recap' AND substr(m.msg_time,1,10)=?", (d,))
check('宣传消息的股票 trade_eligible=0',
      all(r['trade_eligible'] == 0 for r in rows), '%d 条' % len(rows))

# ---------- 5. 处理状态 ----------
print('\n[5] 处理状态记录')
rec.set_status('2026-12-10', '002579', 'quote', 'failed', '行情接口超时', 'retry 3 次')
st_rows = db.query("SELECT * FROM processing_status WHERE stock_code='002579'")
check('状态已写入', len(st_rows) == 1)
check('状态含失败原因', st_rows and '超时' in (st_rows[0]['reason'] or ''))
rec.set_status('2026-12-10', '002579', 'quote', 'ok', '重试成功')
st_rows = db.query("SELECT * FROM processing_status WHERE stock_code='002579'")
check('同状态可更新（UPSERT）', len(st_rows) == 1 and st_rows[0]['status'] == 'ok')

# ---------- 6. 错误日志 ----------
print('\n[6] 错误日志')
rec.log_error('test', 'quote', '002579', 'timeout', '模拟异常')
errs = db.query('SELECT * FROM error_log')
check('错误已记录', len(errs) == 1)
check('错误含阶段和股票', errs[0]['stage'] == 'quote' and errs[0]['stock_code'] == '002579')

# ---------- 7. 备份与迁移 ----------
print('\n[7] 数据库备份')
bak = db.backup('test')
check('备份文件生成', bak is not None and os.path.exists(bak), os.path.basename(bak or ''))
db.close()

# 重新打开验证持久化
db2 = Db(tmpdb)
check('重开后数据仍在', db2.stats()['messages'] == after)
check('重开后版本仍为1', db2.current_version() == 1)
db2.close()

# 清理
try:
    os.remove(tmpdb)
    if bak and os.path.exists(bak):
        os.remove(bak)
except Exception:
    pass

print('\n' + '=' * 74)
print('PASS %d / FAIL %d' % (len(PASS), len(FAIL)))
if FAIL:
    print('失败项:', FAIL)
print('=' * 74)
sys.exit(0 if not FAIL else 1)
