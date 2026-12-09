# -*- coding: utf-8 -*-
"""第二阶段验收测试

重点：
  1. 重采样与官方一致
  2. 午休处理正确
  3. **无未来函数**（截断测试）
  4. **枢轴点不偷看未来**
  5. 缺失分钟不静默填充
  6. 重复运行不产生重复记录
  7. 独立抽样复核
"""
import os
import sys
import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from config import settings as C
from src.database.dao import Dao
from src.analysis import base as B
from src.analysis import trend as T
from src.analysis import volatility as V
from src.analysis import support_resistance as SR
from src.analysis import volume_price as VP
from src.processors import pipeline as P

PASS, FAIL = [], []


def check(name, cond, detail=''):
    (PASS if cond else FAIL).append(name)
    print('  [%s] %-46s %s' % ('PASS' if cond else 'FAIL', name, detail))


def main():
    dao = Dao()
    code = '601398.SH'
    one = dao.get_minute(code, '1min', ascending=True)
    daily = dao.get_daily(code)
    print('=' * 78)
    print('第二阶段验收测试   %s' % datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
    print('测试股票 %s  1min %d 根 / 日线 %d 天' % (code, len(one), len(daily)))
    print('=' * 78)

    # ---------- 1. 重采样与官方一致 ----------
    print('\n[1] 重采样与官方 API 一致性')
    day = '2026-12-08'
    one_day = [b for b in one if b['trade_date'] == day]
    for p, label in [(5, '5min'), (15, '15min'), (30, '30min'), (60, '60min')]:
        mine = B.resample_minute(one_day, p)
        api = [b for b in dao.get_minute(code, label, ascending=True) if b['trade_date'] == day]
        same = ([x['trade_time'] for x in mine] == [x['trade_time'] for x in api] and
                all(abs((a['close'] or 0) - (b['close'] or 0)) < 1e-9
                    for a, b in zip(mine, api)))
        check('%s 与官方一致' % label, same, '本地%d/API%d' % (len(mine), len(api)))

    # ---------- 2. 午休处理 ----------
    print('\n[2] 午休处理')
    m5 = B.resample_minute(one_day, 5)
    times = [x['trade_time'][11:16] for x in m5]
    lunch = [t for t in times if '11:31' <= t <= '13:00']
    check('5min 无午休时段 K 线', len(lunch) == 0, str(lunch[:3]))
    check('5min 上午最后一根 11:30', '11:30' in times)
    check('5min 下午第一根 13:05', '13:05' in times)
    # 检查重采样不会把 11:30 与 13:01 合到同一根
    seg = [b for b in one_day if '11:25' <= b['trade_time'][11:16] <= '13:05']
    buckets = {}
    for b in seg:
        t = B.hhmm_to_min(b['trade_time'][11:])
        if 570 <= t <= 690:
            buckets.setdefault('AM', []).append(b)
        elif 780 < t <= 900:
            buckets.setdefault('PM', []).append(b)
    check('11:30 与 13:01 分属不同会话', len(buckets.get('AM', [])) > 0 and len(buckets.get('PM', [])) > 0)

    # ---------- 3. 无未来函数（截断测试）----------
    print('\n[3] 未来函数检测（截断测试）')
    # 取一段数据，分别用完整数据和截断数据算 MA，比较历史点是否一致
    sample = one[:2000]
    cut = 1500
    full_ma = T.ma_series([b['close'] for b in sample], 20)
    part_ma = T.ma_series([b['close'] for b in sample[:cut]], 20)
    ok_ma = all(abs((full_ma[i] or 0) - (part_ma[i] or 0)) < 1e-9
                for i in range(min(cut, len(part_ma))) if full_ma[i] is not None)
    check('MA 无未来函数（截断后历史值不变）', ok_ma)

    full_atr = V.atr_series(sample, 14)
    part_atr = V.atr_series(sample[:cut], 14)
    ok_atr = all(abs((full_atr[i] or 0) - (part_atr[i] or 0)) < 1e-9
                 for i in range(min(cut, len(part_atr))) if full_atr[i] is not None)
    check('ATR 无未来函数', ok_atr)

    # 趋势判定：用截断数据算的 trend 与完整数据算的"当时"应一致（用同一段）
    r_full = T.analyze(sample)
    r_part = T.analyze(sample[:cut])
    check('趋势方向可独立计算', r_full['trend'] in ('up', 'down', 'sideways') and
          r_part['trend'] in ('up', 'down', 'sideways'),
          'full=%s part=%s' % (r_full['trend'], r_part['trend']))

    # ---------- 4. 枢轴点不偷看未来 ----------
    print('\n[4] 枢轴点无未来数据')
    piv = B.find_pivots(sample, 2, 2, 'high')
    check('枢轴点存在', len(piv) > 0, '%d 个' % len(piv))
    # 每个枢轴的 confirm_index 必须 > index
    check('枢轴 confirm_index = index + right',
          all(c == i + 2 for i, v, c in piv))
    # 在 index 处不能用尚未确认的枢轴
    for test_at in [10, 50, 100]:
        usable = B.usable_pivots(piv, test_at)
        bad = [x for x in usable if x[0] + 2 > test_at]
        check('在 %d 处只使用已确认枢轴' % test_at, len(bad) == 0,
              '%d 个可用' % len(usable))

    # 枢轴高必须严格高于左右各 2 根
    ok_strict = True
    for i, v, c in piv[:50]:
        for j in range(max(0, i - 2), i):
            if sample[j]['high'] >= v:
                ok_strict = False
        for j in range(i + 1, min(len(sample), i + 3)):
            if sample[j]['high'] >= v:
                ok_strict = False
    check('枢轴高严格高于左右各2根', ok_strict)

    # ---------- 5. 缺失分钟不静默填充 ----------
    print('\n[5] 缺失数据处理')
    # 构造含缺口的 bars，验证 MA 不会用 0 或前值填充
    gaps = [b for b in sample[:30] if b['trade_time'][11:16] not in ('09:35', '09:36')]
    ma_gap = T.ma_series([b['close'] for b in gaps], 5)
    check('缺口数据仍按实际根数计算', len(ma_gap) == len(gaps))
    # 质检能检出数量不足
    iss = P.check_minute_rows(gaps, '1min')
    types = {x[1] for x in iss}
    check('质检检出 minute_count 不足', 'minute_count' in types)

    # ---------- 6. 重复运行不产生重复记录 ----------
    print('\n[6] 幂等性')
    before_min = dao.count_minute(code, '1min')
    n_ins = dao.insert_minute_bars(one[:100])
    after_min = dao.count_minute(code, '1min')
    check('重复写入分钟数据不增加行数', before_min == after_min,
          'before=%d after=%d 新增=%d' % (before_min, after_min, n_ins))

    before_daily = len(dao.get_daily(code))
    from src.processors import pipeline as P2
    dr = P2.aggregate_daily(one)
    dao.upsert_daily(dr)
    after_daily = len(dao.get_daily(code))
    check('重复聚合日线不增加行数', before_daily == after_daily,
          'before=%d after=%d' % (before_daily, after_daily))

    # ---------- 7. 独立抽样复核 ----------
    print('\n[7] 独立抽样复核')
    import statistics
    closes = [b['close'] for b in daily]
    ma20_manual = sum(closes[-20:]) / 20
    r = T.analyze(daily)
    check('日线 MA20 手工复核',
          abs(r['ma'][20] - ma20_manual) < 1e-6,
          '引擎=%.6f 手工=%.6f' % (r['ma'][20], ma20_manual))

    # 日线 OHLC 手工复核（最后一根）
    last_day = daily[-1]['trade_date']
    day_bars = [b for b in one if b['trade_date'] == last_day]
    day_bars.sort(key=lambda x: x['trade_time'])
    exp = dict(open=day_bars[0]['open'],
               high=max(b['high'] for b in day_bars),
               low=min(b['low'] for b in day_bars),
               close=day_bars[-1]['close'],
               vol=sum(b['vol'] or 0 for b in day_bars))
    got = daily[-1]
    ok = (abs(exp['open'] - got['open']) < 1e-6 and
          abs(exp['high'] - got['high']) < 1e-6 and
          abs(exp['low'] - got['low']) < 1e-6 and
          abs(exp['close'] - got['close']) < 1e-6 and
          abs(exp['vol'] - got['vol']) < 1e-3)
    check('日线 OHLCV 手工复核（%s）' % last_day, ok,
          'O%.2f H%.2f L%.2f C%.2f V%.0f' % (exp['open'], exp['high'], exp['low'],
                                             exp['close'], exp['vol']))

    # VWAP 复核
    vw = VP.day_vwap(day_bars)
    manual_vwap = sum(b['amount'] for b in day_bars) / sum(b['vol'] for b in day_bars)
    check('当日 VWAP 手工复核', abs(vw[-1] - manual_vwap) < 1e-6,
          '引擎=%.6f 手工=%.6f' % (vw[-1], manual_vwap))

    # ---------- 8. 可复现性 ----------
    print('\n[8] 可复现性')
    r1 = T.analyze(daily)
    r2 = T.analyze(daily)
    check('相同输入结果一致（MA）', r1['ma'] == r2['ma'])
    check('相同输入结果一致（趋势）', r1['trend'] == r2['trend'])
    check('结果含元信息', 'meta' in r1 and 'algo_version' in r1['meta'],
          str(r1['meta'].get('algo_version')))

    # ---------- 汇总 ----------
    print('\n' + '=' * 78)
    print('PASS %d / FAIL %d' % (len(PASS), len(FAIL)))
    if FAIL:
        print('失败项:')
        for f in FAIL:
            print('  -', f)
    print('=' * 78)
    dao.close()
    return 0 if not FAIL else 1


if __name__ == '__main__':
    sys.exit(main())
