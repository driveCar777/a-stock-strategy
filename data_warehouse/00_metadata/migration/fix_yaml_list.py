# -*- coding: utf-8 -*-
"""修复 data_paths.py 的 YAML 列表项解析（- "..." 形式）"""
p = r'D:\DeepseekHarness\股票分析投资\data_warehouse\06_query\data_paths.py'
s = open(p, encoding='utf-8').read()

old = """        if ':' not in line:
            continue
        k, v = line.split(':', 1)"""
new = """        # YAML 列表项: "- value"
        if line.startswith('- '):
            val = line[2:].strip()
            if val.startswith('"') and val.endswith('"'):
                val = val[1:-1]
            val = val.replace('\\\\\\\\', '\\\\')
            # 找到最近的 dict 父节点
            for ind, node in reversed(stack):
                if isinstance(node, dict):
                    lst = node.setdefault('__list__', [])
                    lst.append(val)
                    break
            continue
        if ':' not in line:
            continue
        k, v = line.split(':', 1)"""
assert old in s
s = s.replace(old, new)

# cfg 取列表时需要兼容 __list__
old2 = """    c = cfg()
    wp = c.get('write_policy') or {}
    forbidden = wp.get('forbidden_write_roots') or []
    if isinstance(forbidden, str):
        forbidden = [forbidden]"""
new2 = """    c = cfg()
    wp = c.get('write_policy') or {}
    forbidden = wp.get('forbidden_write_roots') or []
    if isinstance(forbidden, dict):
        forbidden = forbidden.get('__list__', [])
    if isinstance(forbidden, str):
        forbidden = [forbidden]"""
assert old2 in s
s = s.replace(old2, new2)

old3 = """    allowed = wp.get('allowed_write_roots') or []
    if isinstance(allowed, str):
        allowed = [allowed]"""
new3 = """    allowed = wp.get('allowed_write_roots') or []
    if isinstance(allowed, dict):
        allowed = allowed.get('__list__', [])
    if isinstance(allowed, str):
        allowed = [allowed]"""
assert old3 in s
s = s.replace(old3, new3)

open(p, 'w', encoding='utf-8').write(s)
print('已修正列表解析')
