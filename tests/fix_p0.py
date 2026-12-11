# -*- coding: utf-8 -*-
p = r'D:\DeepseekHarness\股票分析投资\tests\run_p0_daily.py'
s = open(p, encoding='utf-8').read()
old = """c = sqlite3.connect(DB, timeout=60)
rows = c.execute(\"\"\"SELECT * FROM backfill_queue
    WHERE priority='P0' AND data_type='daily' AND status='pending'
    ORDER BY queue_id\"\"\").fetchall()"""
new = """c = sqlite3.connect(DB, timeout=60)
c.row_factory = sqlite3.Row
rows = c.execute(\"\"\"SELECT * FROM backfill_queue
    WHERE priority='P0' AND data_type='daily' AND status='pending'
    ORDER BY queue_id\"\"\").fetchall()"""
if old in s:
    s = s.replace(old, new)
    print('已加 row_factory')
else:
    # 兜底：在 rows = 前插入
    s = s.replace("rows = c.execute(\"\"\"SELECT * FROM backfill_queue",
                  "c.row_factory = sqlite3.Row\nrows = c.execute(\"\"\"SELECT * FROM backfill_queue", 1)
    print('已兜底插入 row_factory')
open(p, 'w', encoding='utf-8').write(s)
