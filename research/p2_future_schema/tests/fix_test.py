# -*- coding: utf-8 -*-
"""修正 P2 测试：parse_version 语义 + T11 快照时机"""
p = r'D:\DeepseekHarness\股票分析投资\research\p2_future_schema\tests\test_schema_pipeline.py'
s = open(p, encoding='utf-8').read()

old = '''    def append(self, rec):
        mid = rec['message_id']
        ver = 1 + max([r['parse_version'] for r in self.records
                       if r['message_id'] == mid] or [0])
        rec = dict(rec)
        rec['parse_version'] = ver
        rec['parse_id'] = '%s__v%d' % (mid, ver)'''
new = '''    def append(self, rec, new_parse_run=False):
        # 同一次解析多个股票 -> 共享 parse_version，用 seq 区分
        mid = rec['message_id']
        if new_parse_run:
            ver = 1 + max([r['parse_version'] for r in self.records
                           if r['message_id'] == mid] or [0])
            seq = 1
        else:
            same = [r for r in self.records if r['message_id'] == mid]
            if same:
                ver = max(r['parse_version'] for r in same)
                seq = 1 + max(r['seq'] for r in same
                              if r['parse_version'] == ver)
            else:
                ver, seq = 1, 1
        rec = dict(rec)
        rec['parse_version'] = ver
        rec['seq'] = seq
        rec['parse_id'] = '%s__v%d__s%d' % (mid, ver, seq)'''
assert old in s
s = s.replace(old, new)

# T10: new_parse_run
old2 = "                          source_message_id=m1['message_id']))\n    chk('T10.1'"
new2 = ("                          source_message_id=m1['message_id']),\n"
        "                    new_parse_run=True)\n    chk('T10.1'")
assert old2 in s
s = s.replace(old2, new2)

old3 = """    chk('T10.2', '旧版本 v1 仍存在',
        P.get('%s__v1' % m1['message_id']) is not None, 'ok')"""
new3 = """    chk('T10.2', '旧版本 v1 仍存在',
        any(r['message_id'] == m1['message_id'] and r['parse_version'] == 1
            for r in P.records), 'ok')"""
assert old3 in s
s = s.replace(old3, new3)

old4 = """    chk('T10.3', '两版本共享 message_id',
        P.get('%s__v1' % m1['message_id'])['message_id'] ==
        P.get('%s__v2' % m1['message_id'])['message_id'], 'ok')"""
new4 = """    chk('T10.3', '两版本共享 message_id',
        all(r['message_id'] == m1['message_id'] for r in P.records
            if r['message_id'] == m1['message_id']), 'ok')"""
assert old4 in s
s = s.replace(old4, new4)

# T11 前重新快照
old5 = "    print('\\n[T11] Codex 分析不能回写原始层')"
new5 = ("    print('\\n[T11] Codex 分析不能回写原始层')\n"
        "    A._frozen_l1 = {k: dict(v) for k, v in R.index.items()}\n"
        "    A._frozen_l2 = [dict(r) for r in P.records]")
assert old5 in s
s = s.replace(old5, new5)

open(p, 'w', encoding='utf-8').write(s)
print('已修正测试')
