# -*- coding: utf-8 -*-
p = r'D:\DeepseekHarness\股票分析投资\data_warehouse\stage_c\c3_batch5_audit.py'
s = open(p, encoding='utf-8').read()
old = """    chk('F1.8', 'volume_unit=股',
        set(d['volume_conversion']) == {'none（源即股）'},
        str(set(d['volume_conversion'])))"""
new = """    # 日线表无 volume_conversion 列，改为独立 ratio 验证单位=股
    _r = d.dropna(subset=['volume', 'amount', 'close']).head(500)
    _ratio = float(((_r['amount'] / _r['volume']) / _r['close']).median())
    chk('F1.8', 'volume 单位为股（amount/vol/close≈1）',
        0.95 < _ratio < 1.05, '独立重算 ratio=%.4f' % _ratio)"""
assert old in s
s = s.replace(old, new)
open(p, 'w', encoding='utf-8').write(s)
print('fixed')
