# -*- coding: utf-8 -*-
"""第二阶段：运行分析引擎并生成 6 份报告"""
import os
import sys
import json
import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from config import settings as C
from src.database.dao import Dao
from src.analysis import engine as E

STOCKS = C.TEST_STOCKS
OUT_DIR = os.path.join(ROOT, 'reports', 'stage2')


def fmt(v, nd=4):
    if v is None:
        return '—'
    if isinstance(v, float):
        return ('%.' + str(nd) + 'f') % v
    return str(v)


def pct(v, nd=2):
    if v is None:
        return '—'
    return ('%.' + str(nd) + 'f%%') % (100 * v)


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    dao = Dao()
    results = {}
    print('=' * 70)
    print('第二阶段 · 单股行为分析引擎')
    print('开始 %s' % datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
    print('=' * 70)

    for code, name in STOCKS:
        print('\n分析 %s %s …' % (code, name))
        r = E.analyze_stock(dao, code)
        r['name'] = name
        results[code] = r
        cov = r['data_coverage']
        print('  1min %d 根 / 日线 %d 天（%s ~ %s）'
              % (cov['one_min_bars'], cov['daily_days'],
                 cov['first_date'], cov['last_date']))
        for f in ['1min', '15min', '60min', 'D', 'W']:
            fr = r['freqs'].get(f) or {}
            if fr.get('error'):
                print('    %-6s 无数据' % f)
                continue
            ms = fr['market_state']
            print('    %-6s %4d 根  状态=%-16s %s'
                  % (f, fr['n'], ms['state'], ms['label']))

    # ============ 报告 1：趋势 ============
    L = ['# 单股趋势分析报告\n',
         '生成时间：%s\n' % datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
         '算法版本：%s\n' % E.B.ALGO_VERSION,
         '> 指标口径见文末「计算口径」章节。所有指标只使用当前及之前数据。\n']
    for code, name in STOCKS:
        r = results[code]
        L.append('\n## %s %s\n' % (code, name))
        L.append('数据覆盖：1min %d 根 / 日线 %d 天（%s ~ %s）\n'
                 % (r['data_coverage']['one_min_bars'], r['data_coverage']['daily_days'],
                    r['data_coverage']['first_date'], r['data_coverage']['last_date']))
        L.append('| 周期 | 收盘 | MA5 | MA10 | MA20 | MA60 | 偏离MA20 | MA20斜率 | 趋势 | 持续 |')
        L.append('|---|---|---|---|---|---|---|---|---|---|')
        for f in ['1min', '5min', '15min', '30min', '60min', 'D', 'W']:
            fr = r['freqs'].get(f) or {}
            if fr.get('error'):
                continue
            t = fr['trend']
            ma = t['ma']
            L.append('| %s | %s | %s | %s | %s | %s | %s | %s | %s | %d |'
                     % (f, fmt(t.get('close')), fmt(ma.get(5), 2), fmt(ma.get(10), 2),
                        fmt(ma.get(20), 2), fmt(ma.get(60), 2),
                        pct(t['deviation'].get(20)), fmt(t['ma_slope_pct_per_bar'].get(20), 5),
                        t['trend'], t['trend_duration_bars']))
        # 依据
        fr = r['freqs'].get('D') or {}
        if not fr.get('error'):
            L.append('\n**日线判定依据：**\n')
            for e in fr['trend']['evidence']:
                L.append('- %s' % e)
            L.append('')

    # ============ 报告 2：波动 ============
    L2 = ['# 波动规律分析报告\n',
          '生成时间：%s\n' % datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')]
    for code, name in STOCKS:
        r = results[code]
        L2.append('\n## %s %s\n' % (code, name))
        L2.append('| 周期 | ATR14 | ATR占价% | 均振幅 | 最近反弹 | 最近回撤 | 高波动持续 | 波动等级 |')
        L2.append('|---|---|---|---|---|---|---|---|')
        for f in ['1min', '5min', '15min', '30min', '60min', 'D']:
            fr = r['freqs'].get(f) or {}
            if fr.get('error'):
                continue
            v = fr['volatility']
            L2.append('| %s | %s | %s | %s | %s | %s | %d | %s |'
                      % (f, fmt(v.get('atr'), 5), fmt(v.get('atr_pct'), 4),
                         pct(v.get('bar_amplitude_avg')),
                         pct((v.get('recent_bounce') or {}).get('change')),
                         pct((v.get('recent_drawdown') or {}).get('change')),
                         v.get('high_vol_duration_bars', 0),
                         v.get('volatility_level', '—')))
        # 1min 时段波动
        v1 = (r['freqs'].get('1min') or {}).get('volatility') or {}
        if v1.get('session'):
            L2.append('\n**分钟级时段波动特征：**\n')
            L2.append('| 时段 | 天数 | 平均收益 | 平均振幅 |')
            L2.append('|---|---|---|---|')
            for ses, s in v1['session'].items():
                L2.append('| %s | %d | %s | %s |'
                          % (ses, s['n'], pct(s['avg_ret'], 3), pct(s['avg_amp'], 3)))
        L2.append('')

    # ============ 报告 3：支撑压力 ============
    L3 = ['# 支撑压力区域分析报告\n',
          '生成时间：%s\n' % datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
          '> 历史区域仅描述过去的成交密集与转折位置，**不构成未来买卖信号**。\n']
    for code, name in STOCKS:
        r = results[code]
        L3.append('\n## %s %s\n' % (code, name))
        for f in ['D', '60min']:
            fr = r['freqs'].get(f) or {}
            if fr.get('error'):
                continue
            sr = fr['support_resistance']
            L3.append('\n### %s 周期（现价 %s）\n' % (f, fmt(sr.get('current_price'))))
            L3.append('| 区域下沿 | 区域上沿 | 中心 | 触及次数 | 类型 | 最近距今 | 触及后均值 | 突破次数 | 距现价 |')
            L3.append('|---|---|---|---|---|---|---|---|---|')
            for z in sr['zones']:
                L3.append('| %.4f | %.4f | %.4f | %d | %s | %d根 | %s | %d | %s |'
                          % (z['low'], z['high'], z['center'], z['touches'],
                             '/'.join(z['kinds']), z['last_touch_bars_ago'],
                             pct(z['after_touch_avg']), z['break_count'],
                             ('现价高 %.2f%%' % (100 * z['distance_pct']))
                             if z.get('relation') == 'below_price'
                             else ('现价低 %.2f%%' % (-100 * z['distance_pct']))))
            for e in sr['evidence']:
                L3.append('- %s' % e)

    # ============ 报告 4：量价 ============
    L4 = ['# 量价分析报告\n',
          '生成时间：%s\n' % datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')]
    for code, name in STOCKS:
        r = results[code]
        L4.append('\n## %s %s\n' % (code, name))
        vp = r.get('volume_price_1min') or {}
        L4.append('| 指标 | 值 |\n|---|---|')
        L4.append('| 当日 VWAP | %s |' % fmt(vp.get('vwap_current_day')))
        L4.append('| 收盘相对 VWAP | %s |' % pct(vp.get('close_vs_vwap')))
        L4.append('| 相对成交量 | %s |' % fmt(vp.get('rel_volume_last'), 3))
        L4.append('| 成交额变化率 | %s |' % pct(vp.get('amount_change_pct')))
        L4.append('| 上涨根均量 | %s |' % fmt(vp.get('up_vol_avg'), 0))
        L4.append('| 下跌根均量 | %s |' % fmt(vp.get('dn_vol_avg'), 0))
        L4.append('| 涨跌量比 | %s |' % fmt(vp.get('up_dn_vol_ratio'), 3))
        L4.append('| 价量背离 | %s |' % vp.get('divergence'))
        L4.append('')
        if vp.get('session'):
            L4.append('**时段量价特征：**\n')
            L4.append('| 时段 | 平均成交量 | 平均成交额 | 上涨占比 | 上涨均量 | 下跌均量 |')
            L4.append('|---|---|---|---|---|---|')
            for ses, s in vp['session'].items():
                L4.append('| %s | %.0f | %.0f | %s | %.0f | %.0f |'
                          % (ses, s['avg_vol'] or 0, s['avg_amount'] or 0,
                             pct(s['up_ratio'], 1), s['up_vol_avg'] or 0,
                             s['dn_vol_avg'] or 0))
        L4.append('')
        for e in vp.get('evidence', []):
            L4.append('- %s' % e)
        L4.append('')

    # ============ 报告 5：多周期对比 ============
    L5 = ['# 多周期对比报告\n',
          '生成时间：%s\n' % datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')]
    for code, name in STOCKS:
        r = results[code]
        L5.append('\n## %s %s\n' % (code, name))
        L5.append('| 周期 | 根数 | 首根 | 末根 | 趋势 | 市场状态 | ATR占价% |')
        L5.append('|---|---|---|---|---|---|---|')
        for f in ['1min', '5min', '15min', '30min', '60min', 'D', 'W']:
            fr = r['freqs'].get(f) or {}
            if fr.get('error'):
                L5.append('| %s | 无数据 | — | — | — | — | — |' % f)
                continue
            L5.append('| %s | %d | %s | %s | %s | %s | %s |'
                      % (f, fr['n'], str(fr['first_time'])[:16],
                         str(fr['last_time'])[:16],
                         fr['trend']['trend'], fr['market_state']['label'],
                         fmt(fr['volatility'].get('atr_pct'), 3)))
        L5.append('')
        mx = r['freqs'].get('1min') or {}
        if not mx.get('error'):
            L5.append('**1min 市场状态依据：**\n')
            for e in mx['market_state']['evidence']:
                L5.append('- %s' % e)
            L5.append('')

    # ============ 报告 6：数据质量与异常 ============
    L6 = ['# 数据质量与计算异常报告\n',
          '生成时间：%s\n' % datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')]
    st = dao.stats()
    L6.append('## 数据库统计\n')
    L6.append('| 表 | 行数 |\n|---|---|')
    for k, v in st.items():
        L6.append('| %s | %d |' % (k, v))
    L6.append('')
    issues = dao.get_issues()
    L6.append('## 数据质量问题\n')
    if not issues:
        L6.append('未发现数据质量问题（data_issues = 0）。\n')
    else:
        L6.append('| 股票 | 日期 | 类型 | 级别 | 说明 |\n|---|---|---|---|---|')
        for i in issues[:100]:
            L6.append('| %s | %s | %s | %s | %s |'
                      % (i['ts_code'], i['trade_date'], i['issue_type'],
                         i['severity'], str(i['detail'])[:60]))
    L6.append('')
    L6.append('## 各周期数据完整性\n')
    L6.append('| 股票 | 周期 | 根数 | 交易日 | 日均根数 |\n|---|---|---|---|---|')
    for code, name in STOCKS:
        r = results[code]
        for f in ['1min', '5min', '15min', '30min', '60min', 'D', 'W']:
            fr = r['freqs'].get(f) or {}
            if fr.get('error'):
                continue
            days = r['data_coverage']['daily_days'] if f in ('D', 'W') else None
            L6.append('| %s | %s | %d | %s | — |' % (code, f, fr['n'], days or '—'))
    L6.append('')
    L6.append('## 计算异常\n')
    errs = []
    for code, name in STOCKS:
        for f, fr in results[code]['freqs'].items():
            if fr.get('error'):
                errs.append('%s %s: %s' % (code, f, fr['error']))
    if errs:
        for e in errs:
            L6.append('- %s' % e)
    else:
        L6.append('所有周期均成功计算，无异常。\n')

    files = {
        '01_trend.md': L, '02_volatility.md': L2, '03_support_resistance.md': L3,
        '04_volume_price.md': L4, '05_multi_period.md': L5, '06_data_quality.md': L6,
    }
    for fn, lines in files.items():
        with open(os.path.join(OUT_DIR, fn), 'w', encoding='utf-8') as f:
            f.write('\n'.join(lines))
        print('  生成 reports/stage2/%s' % fn)

    with open(os.path.join(OUT_DIR, 'analysis_result.json'), 'w', encoding='utf-8') as f:
        json.dump(results, f, ensure_ascii=False, indent=2, default=str)
    print('  生成 reports/stage2/analysis_result.json')
    dao.close()
    return 0


if __name__ == '__main__':
    sys.exit(main())
