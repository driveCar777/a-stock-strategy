# -*- coding: utf-8 -*-
r"""修正：日期格式归一化（20261208 -> 2026-12-08）"""
p = r'D:\DeepseekHarness\股票分析投资\daily_data_updater\core.py'
s = open(p, encoding='utf-8').read()

# 1. 新增归一化函数
anchor = "def is_trading_day(d, calendar):"
add = '''def norm_date(d):
    """日期归一化为 YYYY-MM-DD"""
    if d is None:
        return None
    s = str(d).strip()
    if not s:
        return None
    s = s.replace('/', '-').replace('.', '-')
    if len(s) >= 10 and s[4] == '-':
        return s[:10]
    if len(s) == 8 and s.isdigit():
        return '%s-%s-%s' % (s[:4], s[4:6], s[6:])
    return s[:10]


def is_trading_day(d, calendar):'''
assert anchor in s
s = s.replace(anchor, add, 1)

# 2. db_gaps 中归一化
old = """            have = set(str(r[0])[:10] for r in
                       c.execute('SELECT DISTINCT %s FROM %s' % (col, t)))"""
new = """            have = set(norm_date(r[0]) for r in
                       c.execute('SELECT DISTINCT %s FROM %s' % (col, t)))
            have.discard(None)"""
assert old in s
s = s.replace(old, new)

# 3. db_coverage 中 min/max 也归一化输出
old2 = """            out[t] = dict(min_date=r[0], max_date=r[1],
                          n_stocks=r[2], rows=r[3], n_days=r[4])"""
new2 = """            out[t] = dict(min_date=norm_date(r[0]),
                          max_date=norm_date(r[1]),
                          n_stocks=r[2], rows=r[3], n_days=r[4])"""
assert old2 in s
s = s.replace(old2, new2)

open(p, 'w', encoding='utf-8').write(s)
print('已修正日期归一化')
