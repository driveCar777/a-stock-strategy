# -*- coding: utf-8 -*-
"""核实腾讯行情原始字段，找到真实时间戳位置"""
import urllib.request

url = 'https://qt.gtimg.cn/q=sh601398,sz000001,sz300750'
req = urllib.request.Request(url, headers={
    'User-Agent': 'Mozilla/5.0',
    'Referer': 'https://qt.gtimg.cn/',
})
txt = urllib.request.urlopen(req, timeout=8).read().decode('gbk', 'ignore')

for line in txt.strip().split(';'):
    line = line.strip()
    if not line or '~' not in line:
        continue
    f = line.split('~')
    print('=' * 78)
    print('股票: %s %s  字段数: %d' % (f[0], f[1] if len(f) > 1 else '?', len(f)))
    print('  f[3]  最新价   : %s' % f[3])
    print('  f[4]  昨收     : %s' % f[4])
    print('  f[5]  今开     : %s' % f[5])
    print('  f[6]  成交量   : %s' % f[6])
    print('  f[30] 时间戳?  : %r' % (f[30] if len(f) > 30 else 'N/A'))
    print('  f[31] 涨跌     : %s' % (f[31] if len(f) > 31 else ''))
    print('  f[32] 涨跌幅%  : %s' % (f[32] if len(f) > 32 else ''))
    print('  f[33] 最高     : %s' % (f[33] if len(f) > 33 else ''))
    print('  f[34] 最低     : %s' % (f[34] if len(f) > 34 else ''))
    print('  f[37] 成交额   : %s' % (f[37] if len(f) > 37 else ''))
    # 打印疑似时间戳的字段
    print('  疑似时间字段:')
    for i, v in enumerate(f):
        if len(v) == 14 and v.isdigit():
            print('    f[%d] = %s  (YYYYMMDDHHMMSS)' % (i, v))
        elif len(v) == 8 and v.isdigit() and v[:2] in ('20',):
            print('    f[%d] = %s  (YYYYMMDD)' % (i, v))
