# -*- coding: utf-8 -*-
"""补齐数据：为另外两只股票拉更多历史 + 修复日线来源污染

1. 601398 已有 2026-09-01 起 65 天
2. 000001 / 300750 只有 6 天 -> 补到 2026-06-01 起（约 130 天）
3. 清理 daily_bars 中来源不是 1min 聚合的行，重新用 1min 聚合
"""
import os
import sys
import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from config import settings as C
from src.collectors.api_client import ApiClient, NoDataNow, NoPermission
from src.collectors import minute as MC
from src.processors import pipeline as P
from src.database.dao import Dao

EXTRA_START = '2026-06-01 09:00:00'
EXTRA_END = '2026-12-08 15:30:00'
STOCKS = [('000001.SZ', '平安银行'), ('300750.SZ', '宁德时代')]


def main():
    cli = ApiClient()
    dao = Dao()
    print('采集补充历史 %s ~ %s' % (EXTRA_START, EXTRA_END))
    for code, name in STOCKS:
        rows, pages, total = MC.fetch_minute_paged(cli, code, '1min', EXTRA_START, EXTRA_END)
        n = dao.insert_minute_bars(rows)
        dates = len({r['trade_date'] for r in rows})
        print('  %-11s %-6s %5d 根（%d 页/原始 %d） 入库 %d  覆盖 %d 天'
              % (code, name, len(rows), pages, total, n, dates))

    # 修复日线：删除非 1min 聚合的行
    print('\n清理日线来源污染…')
    cur = dao.conn.execute("select count(*) from daily_bars where source != 'aggregated_from_1min'")
    print('  非 1min 来源行数:', cur.fetchone()[0])
    dao.conn.execute("delete from daily_bars where source != 'aggregated_from_1min'")
    dao.conn.commit()

    # 重新用 1min 聚合全部日线
    for code, name in C.TEST_STOCKS:
        rows = dao.get_minute(code, '1min', ascending=True)
        if not rows:
            continue
        dr = P.aggregate_daily(rows)
        dao.upsert_daily(dr)
        print('  %-11s 重新聚合 %d 天' % (code, len(dr)))

    print('\n最终覆盖:')
    for r in dao.conn.execute('select ts_code,count(*) n,min(trade_date) a,max(trade_date) b from daily_bars group by ts_code'):
        print('  %-11s %3d 天  %s ~ %s' % (r[0], r[1], r[2], r[3]))
    print('\n来源检查:')
    for r in dao.conn.execute('select source,count(*) from daily_bars group by source'):
        print('  %-28s %d' % (r[0], r[1]))
    cli.flush_log(dao)
    dao.close()


if __name__ == '__main__':
    main()
