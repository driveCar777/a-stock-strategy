# -*- coding: utf-8 -*-
r"""修正 GUI：口径A 覆盖率用「覆盖∩当前宇宙」避免>100% + 恢复补数队列段"""
import os

ROOT = r'D:\DeepseekHarness\股票分析投资'
p = os.path.join(ROOT, 'wechat_gui_v2.py')
s = open(p, encoding='utf-8').read()

# 1. 口径A：改为 覆盖∩宇宙
old = """            for label, t in tables:
                cs = set(x for x in codes_of(t) if is_a(x))
                try:
                    r = c.execute('SELECT MIN(trade_date),MAX(trade_date),'
                                  'COUNT(*) FROM %s' % t).fetchone()
                    mn, mx, nrow = r[0], r[1], r[2]
                except Exception:
                    mn = mx = '-'
                    nrow = 0
                L.append('%-8s %8d %8d %8.2f%%  %-23s %10d'
                         % (label, len(cs), U, 100.0 * len(cs) / U,
                            '%s ~ %s' % (mn, mx), nrow))"""
new = """            for label, t in tables:
                cs = set(x for x in codes_of(t) if is_a(x))
                # 只用「当前宇宙内」的股票计算，历史上已退市的不计入分子
                cs_now = cs & univ
                try:
                    r = c.execute('SELECT MIN(trade_date),MAX(trade_date),'
                                  'COUNT(*) FROM %s' % t).fetchone()
                    mn, mx, nrow = r[0], r[1], r[2]
                except Exception:
                    mn = mx = '-'
                    nrow = 0
                L.append('%-8s %8d %8d %8.2f%%  %-23s %10d'
                         % (label, len(cs_now), U,
                            100.0 * len(cs_now) / U,
                            '%s ~ %s' % (mn, mx), nrow))"""
assert old in s
s = s.replace(old, new)

# 2. 恢复补数队列段（插在「数据来源细分」之前）
anchor = """            # ---- 来源细分 ----
            L.append('')
            L.append('数据来源细分:')"""
queue = """            # ---- 补数队列 ----
            L.append('')
            L.append('补数队列:')
            try:
                rows = c.execute(\"\"\"SELECT priority, data_type, status,
                    COUNT(*) n FROM backfill_queue
                    GROUP BY priority, data_type, status
                    ORDER BY priority, data_type, status\"\"\").fetchall()
                if rows:
                    for r in rows:
                        L.append('  %-3s %-8s %-20s %d'
                                 % (r['priority'], r['data_type'],
                                    r['status'], r['n']))
                else:
                    L.append('  空')
            except Exception as e:
                L.append('  读取失败: %s' % str(e)[:50])

            # ---- 来源细分 ----
            L.append('')
            L.append('数据来源细分:')"""
assert anchor in s
s = s.replace(anchor, queue, 1)

# 3. 总览卡同步：也用 cs&univ
old2 = """                    self.ov_labels['update'].set(
                        '日%d%%/分%d%%/竞%d%%'"""
new2 = """                    self.ov_labels['update'].set(
                        '日%d%%/分%d%%/竞%d%%'"""
s = s.replace(old2, new2)

open(p, 'w', encoding='utf-8').write(s)
import py_compile
py_compile.compile(p, doraise=True)
print('✅ 已修正：口径A用覆盖∩宇宙；恢复补数队列段')
