# -*- coding: utf-8 -*-
"""第一阶段：数据底座采集与验证（实际运行脚本）

用法：
    $env:TUSHARE_TOKEN = "你的Token"
    python scripts/run_ingest.py
"""
import os
import sys
import json
import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from config import settings as C
from src.collectors.api_client import ApiClient, NoPermission, NoDataNow, ApiError
from src.collectors import minute as MC
from src.processors import pipeline as P
from src.database.dao import Dao

HIST_START = '2026-12-01 09:00:00'
HIST_END = '2026-12-08 15:30:00'
AUCTION_DATE = '20261208'
TODAY_C = '20261209'


def log(msg):
    print(msg, flush=True)


def main():
    log('=' * 78)
    log('A 股单股策略系统 · 数据底座采集')
    log('开始时间 %s' % datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
    log('=' * 78)

    try:
        client = ApiClient()
    except RuntimeError as e:
        log('\n' + str(e))
        return 2
    log('Token: %s' % C.mask_token(client.token))
    log('Run ID: %s' % client.run_id)

    dao = Dao()
    report = {
        'run_id': client.run_id,
        'date': datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'token_status': None,
        'stocks': [],
        'freqs': {},
        'realtime': {},
        'auction': {},
        'db': {},
        'issues': [],
        'errors': [],
    }

    # ---------- 0. Token 状态 ----------
    try:
        code, msg, data = client.token_status()
        f = data.get('fields') or []
        it = (data.get('items') or [[]])[0]
        st = dict(zip(f, it))
        report['token_status'] = {k: (C.mask_token(str(v)) if 'token' in k else v)
                                  for k, v in st.items()}
        log('Token 状态: %s  产品: %s  剩余: %s'
            % (st.get('status'), st.get('product_code'), st.get('remaining_text')))
    except Exception as e:
        report['errors'].append('token_status: %s' % e)
        log('Token 状态查询失败: %s' % e)

    # ---------- 1. 登记股票 ----------
    for code, name in C.TEST_STOCKS:
        sym, ex = code.split('.')
        dao.upsert_stock(code, sym, name, ex, P.board_of(code))
    log('已登记 %d 只测试股票' % len(C.TEST_STOCKS))

    # ---------- 2. 采集 1min 历史（分页）----------
    log('\n[1] 采集 1min 历史（%s ~ %s）' % (HIST_START, HIST_END))
    for code, name in C.TEST_STOCKS:
        try:
            rows, pages, total = MC.fetch_minute_paged(client, code, '1min', HIST_START, HIST_END)
            n_ins = dao.insert_minute_bars(rows)
            dates = sorted({r['trade_date'] for r in rows})
            log('  %-11s %-6s 拉取 %4d 根（%d 页/原始 %d 条）  入库 %4d  覆盖 %d 天'
                % (code, name, len(rows), pages, total, n_ins, len(dates)))
            report['stocks'].append(dict(ts_code=code, name=name, freq='1min',
                                         rows=len(rows), pages=pages,
                                         raw_items=total, inserted=n_ins,
                                         dates=dates))
        except NoPermission as e:
            report['errors'].append('%s 1min 无权限: %s' % (code, e))
            log('  %-11s 无权限' % code)
        except NoDataNow as e:
            report['errors'].append('%s 1min 无数据: %s' % (code, e))
            log('  %-11s 无数据（%s）' % (code, e.msg))
        except Exception as e:
            report['errors'].append('%s 1min: %s' % (code, e))
            log('  %-11s 失败 %s' % (code, e))

    # ---------- 3. 其他周期（单只验证）----------
    log('\n[2] 其他周期（601398.SH）')
    for freq in ['5min', '15min', '30min', '60min']:
        try:
            rows, pages, total = MC.fetch_minute_paged(client, '601398.SH', freq,
                                                       HIST_START, HIST_END)
            dao.insert_minute_bars(rows)
            report['freqs'][freq] = dict(rows=len(rows), pages=pages, raw_items=total)
            log('  %-6s %4d 根（%d 页）' % (freq, len(rows), pages))
        except Exception as e:
            report['freqs'][freq] = dict(error=str(e))
            log('  %-6s 失败 %s' % (freq, e))

    # ---------- 4. 实时快照 ----------
    log('\n[3] 实时行情')
    now_s = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    try:
        rtk = MC.fetch_realtime_rtk(client, [c for c, _ in C.TEST_STOCKS])
        snaps = [dict(ts_code=r['ts_code'], snapshot_at=now_s, kind='rt_k',
                      trade_time=now_s[:10], name=r['name'], pre_close=r['pre_close'],
                      open=r['open'], high=r['high'], low=r['low'], close=r['close'],
                      vol=r['vol'], amount=r['amount'],
                      raw_json=json.dumps(r, ensure_ascii=False)) for r in rtk]
        n = dao.insert_snapshot(snaps)
        report['realtime']['rt_k'] = dict(rows=len(rtk), inserted=n, data=rtk)
        log('  rt_k 批量 %d 只 -> 入库 %d' % (len(rtk), n))
        for r in rtk:
            log('    %-11s %-6s 前收%8.2f 开%8.2f 高%8.2f 低%8.2f 收%8.2f'
                % (r['ts_code'], r['name'], r['pre_close'] or 0, r['open'] or 0,
                   r['high'] or 0, r['low'] or 0, r['close'] or 0))
    except Exception as e:
        report['realtime']['rt_k'] = dict(error=str(e))
        log('  rt_k 失败 %s' % e)

    try:
        got = 0
        for code, name in C.TEST_STOCKS:
            rows = MC.fetch_realtime_rtmin(client, code)
            got += len(rows)
        report['realtime']['rt_min'] = dict(rows=got,
                                            note='收盘后无数据属预期' if got == 0 else '')
        log('  rt_min 共 %d 根%s' % (got, '（收盘后无数据，预期）' if got == 0 else ''))
    except NoDataNow as e:
        report['realtime']['rt_min'] = dict(rows=0, note=e.msg)
        log('  rt_min 无数据: %s' % e.msg)
    except Exception as e:
        report['realtime']['rt_min'] = dict(error=str(e))
        log('  rt_min 失败 %s' % e)

    # ---------- 5. 集合竞价 ----------
    log('\n[4] 集合竞价（%s）' % AUCTION_DATE)
    for kind in ['stk_auction', 'stk_auction_o', 'stk_auction_c']:
        try:
            rows = MC.fetch_auction(client, AUCTION_DATE, None, kind)
            n = dao.insert_auction(rows)
            report['auction'][kind] = dict(rows=len(rows), inserted=n)
            log('  %-14s 全市场 %5d 条 -> 入库 %d' % (kind, len(rows), n))
        except NoPermission as e:
            report['auction'][kind] = dict(error='NO_PERMISSION')
            log('  %-14s 无权限' % kind)
        except Exception as e:
            report['auction'][kind] = dict(error=str(e))
            log('  %-14s 失败 %s' % (kind, e))

    # 今日竞价（预期未生成）
    try:
        rows = MC.fetch_auction(client, TODAY_C, None, 'stk_auction_o')
        report['auction']['today_o'] = dict(rows=len(rows))
        log('  今日竞价: %d 条' % len(rows))
    except NoDataNow as e:
        report['auction']['today_o'] = dict(rows=0, note=e.msg)
        log('  今日竞价: 未生成（%s）' % e.msg)
    except Exception as e:
        report['auction']['today_o'] = dict(error=str(e))
        log('  今日竞价: 失败 %s' % e)

    # ---------- 6. 数据校验 ----------
    log('\n[5] 数据质量校验')
    all_issues = []
    for code, name in C.TEST_STOCKS:
        rows = dao.get_minute(code, '1min', ascending=True)
        iss = P.check_minute_rows(rows, '1min')
        for d, typ, sev, detail in iss:
            dao.insert_issue(client.run_id, code, d, '1min', typ, sev, detail)
            all_issues.append(dict(ts_code=code, trade_date=d, type=typ,
                                   severity=sev, detail=detail))
        log('  %-11s 问题 %d 条' % (code, len(iss)))
    report['issues'] = all_issues

    # ---------- 7. 日线聚合 ----------
    log('\n[6] 日线聚合')
    daily_report = []
    for code, name in C.TEST_STOCKS:
        rows = dao.get_minute(code, '1min', ascending=True)
        dr = P.aggregate_daily(rows)
        n = dao.upsert_daily(dr)
        daily_report.append(dict(ts_code=code, days=len(dr), upserted=n))
        log('  %-11s 聚合 %d 天' % (code, len(dr)))
        for x in dr[-3:]:
            log('    %s  O%7.2f H%7.2f L%7.2f C%7.2f  vol%12.0f  (%d根)'
                % (x['trade_date'], x['open'], x['high'], x['low'], x['close'],
                   x['vol'], x['bar_count']))
    report['daily'] = daily_report

    # ---------- 8. 一致性校验（聚合 vs 分钟）----------
    log('\n[7] 聚合一致性校验')
    consistency = []
    for code, name in C.TEST_STOCKS:
        min_rows = dao.get_minute(code, '1min', ascending=True)
        daily = {d['trade_date']: d for d in dao.get_daily(code)}
        from collections import defaultdict
        by = defaultdict(list)
        for r in min_rows:
            by[r['trade_date']].append(r)
        ok_all = True
        for d, lst in sorted(by.items()):
            lst.sort(key=lambda x: x['trade_time'])
            dd = daily.get(d)
            if not dd:
                consistency.append(dict(ts_code=code, date=d, ok=False, why='日线缺失'))
                ok_all = False
                continue
            exp = (lst[0]['open'], max(x['high'] for x in lst),
                   min(x['low'] for x in lst), lst[-1]['close'])
            got = (dd['open'], dd['high'], dd['low'], dd['close'])
            if any(abs((a or 0) - (b or 0)) > 1e-6 for a, b in zip(exp, got)):
                consistency.append(dict(ts_code=code, date=d, ok=False,
                                        why='OHLC 不一致 exp=%s got=%s' % (exp, got)))
                ok_all = False
        consistency.append(dict(ts_code=code, dates=len(by), all_ok=ok_all))
        log('  %-11s %d 天，一致性 %s' % (code, len(by), 'OK' if ok_all else '有差异'))
    report['consistency'] = consistency

    # ---------- 9. 日志落库 ----------
    client.flush_log(dao)

    # ---------- 10. 数据库统计 ----------
    report['db'] = dao.stats()
    log('\n[8] 数据库统计')
    for k, v in report['db'].items():
        log('  %-20s %d' % (k, v))

    # ---------- 输出报告 ----------
    os.makedirs(C.REPORT_DIR, exist_ok=True)
    rp = os.path.join(C.REPORT_DIR, 'stage1_ingest_report.json')
    with open(rp, 'w', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    log('\n报告已保存: %s' % rp)
    dao.close()
    log('采集结束 %s' % datetime.datetime.now().strftime('%H:%M:%S'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
