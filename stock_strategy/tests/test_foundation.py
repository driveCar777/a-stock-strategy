# -*- coding: utf-8 -*-
"""第一阶段数据底座自检

运行：
    $env:TUSHARE_TOKEN = "你的Token"
    python tests/test_foundation.py
"""
import os
import sys
import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from config import settings as C
from src.processors import pipeline as P
from src.database.dao import Dao

PASS = []
FAIL = []


def check(name, cond, detail=''):
    (PASS if cond else FAIL).append(name)
    print('  [%s] %s %s' % ('PASS' if cond else 'FAIL', name, detail))


def main():
    print('=' * 70)
    print('数据底座自检  %s' % datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
    print('=' * 70)

    # --- 1. 标准化函数 ---
    print('\n[1] 标准化函数')
    check('代码标准化 000001', P.normalize_code('000001') == '000001.SZ')
    check('代码标准化 601398.SH', P.normalize_code('601398.SH') == '601398.SH')
    check('代码标准化 sh601398', P.normalize_code('sh601398') == '601398.SH')
    check('板块识别 601398=main_sh', P.board_of('601398.SH') == 'main_sh')
    check('板块识别 300750=gem', P.board_of('300750.SZ') == 'gem')
    check('时间标准化 20261208093000',
          P.norm_time('20261208093000') == '2026-12-08 09:30:00')
    check('交易时段 10:00', P.in_session('2026-12-08 10:00:00'))
    check('非交易时段 12:00', not P.in_session('2026-12-08 12:00:00'))
    check('非交易时段 09:00', not P.in_session('2026-12-08 09:00:00'))

    # --- 2. 聚合函数（构造数据）---
    print('\n[2] 日线聚合逻辑')
    rows = [
        dict(ts_code='TEST.SH', freq='1min', trade_time='2026-12-08 09:30:00',
             trade_date='2026-12-08', open=10.0, high=10.5, low=9.9, close=10.2,
             vol=100, amount=1000, source='t', fetched_at=''),
        dict(ts_code='TEST.SH', freq='1min', trade_time='2026-12-08 09:31:00',
             trade_date='2026-12-08', open=10.2, high=10.8, low=10.1, close=10.6,
             vol=200, amount=2000, source='t', fetched_at=''),
        dict(ts_code='TEST.SH', freq='1min', trade_time='2026-12-08 09:32:00',
             trade_date='2026-12-08', open=10.6, high=10.7, low=10.0, close=10.1,
             vol=300, amount=3000, source='t', fetched_at=''),
    ]
    dr = P.aggregate_daily(rows)
    check('聚合天数=1', len(dr) == 1)
    if dr:
        x = dr[0]
        check('日线 open=首根open', abs(x['open'] - 10.0) < 1e-9)
        check('日线 high=max', abs(x['high'] - 10.8) < 1e-9)
        check('日线 low=min', abs(x['low'] - 9.9) < 1e-9)
        check('日线 close=末根close', abs(x['close'] - 10.1) < 1e-9)
        check('日线 vol=求和', abs(x['vol'] - 600) < 1e-9)
        check('日线 amount=求和', abs(x['amount'] - 6000) < 1e-9)
        check('bar_count=3', x['bar_count'] == 3)
        check('source=aggregated_from_1min', x['source'] == 'aggregated_from_1min')
        check('adj_type=none', x['adj_type'] == 'none')

    # --- 3. 质检逻辑 ---
    print('\n[3] 质检逻辑')
    bad = [
        dict(ts_code='T.SH', freq='1min', trade_time='2026-12-08 09:30:00',
             trade_date='2026-12-08', open=10, high=9, low=11, close=10,
             vol=1, amount=1, source='t', fetched_at=''),
    ]
    iss = P.check_minute_rows(bad, '1min')
    types = {i[1] for i in iss}
    check('能检出 OHLC 非法', 'ohlc_invalid' in types, str(types))
    check('能检出数量不足', 'minute_count' in types)

    # --- 4. 数据库 ---
    print('\n[4] 数据库读写')
    if not os.path.exists(C.DB_PATH):
        check('数据库文件存在', False, C.DB_PATH)
    else:
        dao = Dao()
        st = dao.stats()
        check('stock_basic 有数据', st['stock_basic'] > 0, str(st['stock_basic']))
        check('minute_bars 有数据', st['minute_bars'] > 0, str(st['minute_bars']))
        check('daily_bars 有数据', st['daily_bars'] > 0, str(st['daily_bars']))
        check('auction_data 有数据', st['auction_data'] > 0, str(st['auction_data']))
        check('realtime_snapshots 有数据', st['realtime_snapshots'] > 0,
              str(st['realtime_snapshots']))
        check('data_sync_log 有记录', st['data_sync_log'] > 0, str(st['data_sync_log']))

        # 查询测试
        r = dao.get_minute('601398.SH', '1min')
        check('按代码+周期查询', len(r) > 0, '%d 根' % len(r))
        if r:
            check('查询结果为升序',
                  all(r[i]['trade_time'] <= r[i + 1]['trade_time'] for i in range(len(r) - 1)))
        dates = dao.get_minute_dates('601398.SH', '1min')
        check('按日期分组查询', len(dates) > 0, '%d 天' % len(dates))
        d = dao.get_daily('601398.SH')
        check('日线查询', len(d) > 0, '%d 天' % len(d))
        a = dao.get_auction(trade_date='20261208')
        check('竞价按日期查询', len(a) > 0, '%d 条' % len(a))
        dao.close()

    # --- 汇总 ---
    print('\n' + '=' * 70)
    print('PASS %d / FAIL %d' % (len(PASS), len(FAIL)))
    if FAIL:
        print('失败项: %s' % FAIL)
    print('=' * 70)
    return 0 if not FAIL else 1


if __name__ == '__main__':
    sys.exit(main())
