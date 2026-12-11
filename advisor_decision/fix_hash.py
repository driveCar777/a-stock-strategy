# -*- coding: utf-8 -*-
r"""修正2：hash 必须包含 codes+send_time，避免同日同标题误判重复"""
p = r'D:\DeepseekHarness\股票分析投资\advisor_decision\migrate_fix.py'
s = open(p, encoding='utf-8').read()
old = """            # hash 用 date+完整codes（避免同日同标题不同票冲突）
            h = msg_hash(raw or ('%s|%s' % (date, ' '.join(codes))), date,
                         'unknown')"""
new = """            # hash 必须含 date+send_time+codes+title，确保每行唯一
            content = '|'.join([date, send_time,
                                ' '.join(codes), title or ''])
            h = hashlib.sha256(content.encode('utf-8')).hexdigest()[:32]"""
assert old in s
s = s.replace(old, new)
open(p, 'w', encoding='utf-8').write(s)
print('已修正 hash 输入为 date|send_time|codes|title')
