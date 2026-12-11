# -*- coding: utf-8 -*-
"""修复 data_paths.py 的 YAML 反斜杠还原"""
p = r'D:\DeepseekHarness\股票分析投资\data_warehouse\06_query\data_paths.py'
s = open(p, encoding='utf-8').read()

old = """        if v.startswith('"') and v.endswith('"'):
            v = v[1:-1]"""
new = """        if v.startswith('"') and v.endswith('"'):
            v = v[1:-1]
        # YAML 双引号内 \\\\ 还原为 \\
        v = v.replace('\\\\\\\\', '\\\\')"""
assert old in s, '锚点未找到'
s = s.replace(old, new)
open(p, 'w', encoding='utf-8').write(s)
print('已修正')
