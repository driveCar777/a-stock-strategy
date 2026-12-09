# -*- coding: utf-8 -*-
"""推荐档案：把微信读到的每一条推荐永久追加保存

每天跑一次，形成累积样本。3 个月后才有足够数据回测。
输出：wechat_archive.csv（累积，永不覆盖）
"""
import sys, os, datetime, warnings
warnings.filterwarnings('ignore')
WS = r'D:\DeepseekHarness\股票分析投资'
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, '.pylibs'))

ARCHIVE = os.path.join(WS, 'wechat_archive.csv')
COLS = ['msg_time', 'sender', 'code', 'name', 'gap', 'open_px', 'prev_close',
        'price_at_scan', 'verdict', 'scan_time']


def archive_today():
    import wechat_pick as W
    import live
    import csv
    recs = W.read_recent(days=1)
    if not recs:
        print('今天没有新推荐')
        return 0
    exist = set()
    if os.path.exists(ARCHIVE):
        try:
            with open(ARCHIVE, encoding='utf-8-sig') as f:
                for row in csv.DictReader(f):
                    exist.add((row['msg_time'], row['code']))
        except Exception:
            pass
    new = 0
    first = not os.path.exists(ARCHIVE)
    with open(ARCHIVE, 'a', newline='', encoding='utf-8-sig') as f:
        w = csv.DictWriter(f, fieldnames=COLS)
        if first:
            w.writeheader()
        for ts, codes, raw in recs:
            ts_s = ts.strftime('%Y-%m-%d %H:%M:%S')
            if len(codes) > 10:
                codes = codes[-5:]
            for nm, cd in codes:
                if (ts_s, cd) in exist:
                    continue
                full = cd + ('.SH' if cd.startswith('6') else '.SZ')
                try:
                    s = live.latest(full)
                except Exception:
                    s = None
                if not s:
                    continue
                px, pc, o = s.get('price'), s.get('pre_close'), s.get('open')
                gap = (o / pc - 1) if (o and pc) else None
                pos = (px / o - 1) if (o and px) else None
                verdict, _ = W.judge(gap, pos)
                w.writerow(dict(msg_time=ts_s, sender='', code=cd, name=nm,
                                gap='%.6f' % gap if gap is not None else '',
                                open_px=o, prev_close=pc, price_at_scan=px,
                                verdict=verdict,
                                scan_time=datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')))
                exist.add((ts_s, cd))
                new += 1
    print('新增 %d 条，档案共 %d 条' % (new, len(exist) + new))
    return new


if __name__ == '__main__':
    archive_today()
