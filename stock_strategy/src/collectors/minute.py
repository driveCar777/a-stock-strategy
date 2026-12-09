# -*- coding: utf-8 -*-
"""分钟数据采集：处理 8000 行上限 + limit/offset 分页"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(os.path.dirname(_HERE))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from config import settings as C
from src.processors import pipeline as P


def fetch_minute_paged(client, ts_code, freq, start, end, page_size=None):
    """分页拉取，返回 (rows, pages, total_items)"""
    page_size = page_size or C.MINUTE_PAGE_SIZE
    acc = {}
    pages = 0
    total_items = 0
    offset = 0
    for _ in range(C.MAX_PAGES):
        code, msg, data = client.minute(ts_code, freq, start, end,
                                        limit=page_size, offset=offset)
        items = data.get('items') or []
        total_items += len(items)
        pages += 1
        rows = P.minute_rows_from_api(data, ts_code, freq)
        for r in rows:
            acc[r['trade_time']] = r
        if len(items) < page_size:
            break
        offset += page_size
    return sorted(acc.values(), key=lambda x: x['trade_time']), pages, total_items


def fetch_realtime_rtk(client, codes):
    """批量实时快照，返回 list[dict]"""
    code, msg, data = client.rt_k(codes)
    flds = data.get('fields') or []
    items = data.get('items') or []
    idx = {f: i for i, f in enumerate(flds)}
    out = []
    for it in items:
        out.append(dict(ts_code=P.normalize_code(it[idx['ts_code']]),
                        name=it[idx.get('name', 1)],
                        pre_close=P._f(it, idx, 'pre_close'),
                        open=P._f(it, idx, 'open'),
                        high=P._f(it, idx, 'high'),
                        low=P._f(it, idx, 'low'),
                        close=P._f(it, idx, 'close'),
                        vol=P._f(it, idx, 'vol'),
                        amount=P._f(it, idx, 'amount')))
    return out


def fetch_realtime_rtmin(client, ts_code, freq='1MIN'):
    try:
        code, msg, data = client.rt_min(ts_code, freq)
        return P.minute_rows_from_api(data, ts_code, '1min', source='rt_min')
    except Exception:
        return []


def fetch_auction(client, trade_date, ts_code=None, kind='stk_auction'):
    """返回规范化的竞价行"""
    fn = {'stk_auction': client.auction,
          'stk_auction_o': client.auction_open,
          'stk_auction_c': client.auction_close}[kind]
    code, msg, data = fn(trade_date, ts_code)
    flds = data.get('fields') or []
    items = data.get('items') or []
    idx = {f: i for i, f in enumerate(flds)}
    now = __import__('datetime').datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    out = []
    for it in items:
        out.append(dict(
            ts_code=P.normalize_code(it[idx['ts_code']]),
            trade_date=str(it[idx['trade_date']]),
            auction_type=kind,
            open=P._f(it, idx, 'open'), high=P._f(it, idx, 'high'),
            low=P._f(it, idx, 'low'), close=P._f(it, idx, 'close'),
            vol=P._f(it, idx, 'vol'), amount=P._f(it, idx, 'amount'),
            vwap=P._f(it, idx, 'vwap'),
            pre_close=P._f(it, idx, 'pre_close'),
            turnover_rate=P._f(it, idx, 'turnover_rate'),
            volume_ratio=P._f(it, idx, 'volume_ratio'),
            float_share=P._f(it, idx, 'float_share'),
            source=kind, fetched_at=now))
    return out
