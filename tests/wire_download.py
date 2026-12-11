# -*- coding: utf-8 -*-
r"""把真实下载接入 daily_data_updater 主流程

core.run(mode, do_download=True) 时：
  1. 缺口任务 -> 竞价逐日下载（stk_auction）
  2. 分钟缺口 -> 按股票下载（stk_mins）
  3. 日线 -> 无权限，标 source_unavailable
  4. 每步校验 + 事务入库 + 缺口状态更新
"""
import os
p = r'D:\DeepseekHarness\股票分析投资\daily_data_updater\core.py'
s = open(p, encoding='utf-8').read()

old = """        if mode in ('all', 'update') and do_download:
            report['api'] = probe_api()
            if not report['api'].get('available'):
                report['errors'].append(
                    'API 不可用，跳过下载（已记录为 source_unavailable）')
                for t in report['tasks']:
                    update_gap_status(t['data_type'], t['trade_date'],
                                      t['ts_code'], 'source_unavailable',
                                      'api_unavailable')"""

new = """        if mode in ('all', 'update') and do_download:
            report['api'] = probe_api()
            if not report['api'].get('available'):
                report['errors'].append(
                    'API 不可用，跳过下载（已记录为 source_unavailable）')
                for t in report['tasks']:
                    update_gap_status(t['data_type'], t['trade_date'],
                                      t['ts_code'], 'source_unavailable',
                                      'api_unavailable')
            else:
                report['download'] = _execute_downloads(
                    report['tasks'], report)
                report['downloaded'] = report['download'].get('ok_days', 0)
                report['failed'] = report['download'].get('fail_days', 0)"""
assert old in s
s = s.replace(old, new)

# 追加 _execute_downloads
if 'def _execute_downloads' not in s:
    s = s.replace(
        "def print_report(r):",
        '''def _execute_downloads(tasks, report):
    """真实下载执行器（串行）"""
    from . import downloader as DL
    res = dict(ok_days=0, fail_days=0, rows=0, inserted=0, detail=[],
               skipped=[])
    # 1. 竞价：按日聚合（每交易日只需 1 次调用）
    days = sorted(set(t['trade_date'] for t in tasks
                      if t['data_type'] == 'auction_data'))
    for d in days:
        update_gap_status('auction_data', d, None, 'downloading', 'auto')
        try:
            r = DL.download_auction(d, 'detail')
            if not r['ok']:
                update_gap_status('auction_data', d, None,
                                  'source_unavailable',
                                  str(r.get('error'))[:80])
                res['fail_days'] += 1
                res['detail'].append(dict(day=d, ok=False,
                                          error=r.get('error')))
                continue
            cls = DL.classify_auction_nulls(r['df'])
            w = DL.write_auction_db(r['df'], 'detail')
            update_gap_status('auction_data', d, None, 'completed', 'auto')
            res['ok_days'] += 1
            res['rows'] += r['rows']
            res['inserted'] += w['inserted']
            res['detail'].append(dict(day=d, ok=True, rows=r['rows'],
                                      inserted=w['inserted'],
                                      null_price=cls['null_price']))
        except Exception as e:
            update_gap_status('auction_data', d, None, 'failed',
                              str(e)[:80])
            res['fail_days'] += 1
            res['detail'].append(dict(day=d, ok=False,
                                      error=str(e)[:120]))
    # 2. 分钟：按股票+日
    min_tasks = [t for t in tasks if t['data_type'] == 'minute_bars']
    for t in min_tasks:
        if not t.get('ts_code'):
            res['skipped'].append('minute:%s(无股票指定)' % t['trade_date'])
            continue
        update_gap_status('minute_bars', t['trade_date'], t['ts_code'],
                          'downloading', 'auto')
        try:
            r = DL.download_minute([t['ts_code']], t['trade_date'])
            if not r['ok']:
                update_gap_status('minute_bars', t['trade_date'],
                                  t['ts_code'], 'source_unavailable',
                                  str(r.get('errors'))[:80])
                res['fail_days'] += 1
                continue
            v = DL.validate_minute(r['df'], t['trade_date'])
            if not v['ok']:
                update_gap_status('minute_bars', t['trade_date'],
                                  t['ts_code'], 'failed', 'validation')
                res['fail_days'] += 1
                continue
            w = DL.write_minute_db(r['df'])
            update_gap_status('minute_bars', t['trade_date'], t['ts_code'],
                              'completed', 'auto')
            res['ok_days'] += 1
            res['rows'] += r['rows']
            res['inserted'] += w['inserted']
        except Exception as e:
            update_gap_status('minute_bars', t['trade_date'], t['ts_code'],
                              'failed', str(e)[:80])
            res['fail_days'] += 1
    # 3. 日线：无 API 权限
    daily_tasks = [t for t in tasks if t['data_type'] == 'daily_bars']
    for t in daily_tasks:
        update_gap_status('daily_bars', t['trade_date'], t.get('ts_code'),
                          'source_unavailable',
                          'no_daily_api_permission')
        res['skipped'].append('daily:%s(无API权限)' % t['trade_date'])
    report['errors'].append(
        '日线 %d 个缺口标记 source_unavailable（API 无权限）'
        % len(daily_tasks)) if daily_tasks else None
    return res


def print_report(r):''')
    print('✅ 已添加 _execute_downloads')
else:
    print('ℹ️ 已存在')

open(p, 'w', encoding='utf-8').write(s)
print('✅ core.py 已更新')
