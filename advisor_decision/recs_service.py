# -*- coding: utf-8 -*-
r"""三类投顾推荐统一服务层

职责：
  * 消息解析（代码/名称/类别/时间）
  * 去重（message_hash）
  * 三类推荐持久化（recommendations + recommendation_items）
  * 历史 CSV 迁移（幂等，保留来源行号）
  * 统计（按类别独立）
  * 时序事件记录

严格：
  * 历史无类别 -> unknown，不猜测
  * 历史无原文 -> raw_message NULL，不补造
  * 历史无时间 -> NULL，不猜测
"""
import os
import re
import sys
import csv
import json
import hashlib
import sqlite3
import datetime

ROOT = r'D:\DeepseekHarness\股票分析投资'
DB = os.path.join(ROOT, 'stock_strategy', 'data', 'stock.db')

TYPES = ('free', 'quantitative', 'guidance', 'unknown')
TYPE_LABEL = {'free': '免费推荐', 'quantitative': '量化推荐',
              'guidance': '指导推荐', 'unknown': '未知类别'}
EXPECTED_DAILY = {'free': 5, 'quantitative': 2, 'guidance': 1}

# 微信消息中常见的类目标记（有证据才归类，不按数量猜）
TYPE_MARKERS = [
    ('quantitative', [r'量化推荐', r'【量化】', r'\[量化\]', r'量化票']),
    ('guidance', [r'指导推荐', r'【指导】', r'\[指导\]', r'指导票']),
    ('free', [r'免费推荐', r'【免费】', r'\[免费\]', r'免费票']),
]

CODE_RE = re.compile(r'(?<!\d)([036]\d{5})(?!\d)')
TIME_RE = re.compile(r'(\d{1,2})[:：](\d{2})')


def now():
    return datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')


def conn():
    c = sqlite3.connect(DB, timeout=30)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    return c


def norm_code(code):
    """6位代码 -> 标准代码"""
    code = str(code).strip()
    m = re.search(r'(\d{6})', code)
    if not m:
        return None
    c6 = m.group(1)
    if c6.startswith('6'):
        return c6 + '.SH'
    if c6.startswith(('0', '3')):
        return c6 + '.SZ'
    if c6.startswith(('4', '8')):
        return c6 + '.BJ'
    return c6


def msg_hash(raw_message, recommendation_date, recommendation_type):
    h = hashlib.sha256(
        ('%s|%s|%s' % (recommendation_date, recommendation_type,
                       (raw_message or '').strip())).encode('utf-8'))
    return h.hexdigest()[:32]


def detect_type(raw_message, explicit_type=None):
    """类别识别：显式 > 文本标记 > unknown。不按股票数量猜。"""
    if explicit_type in TYPES:
        return explicit_type, 1.0, 'explicit'
    if not raw_message:
        return 'unknown', 0.0, 'no_message'
    for t, pats in TYPE_MARKERS:
        for p in pats:
            if re.search(p, raw_message):
                return t, 0.9, 'marker:%s' % p
    return 'unknown', 0.0, 'no_marker'


def parse_message(raw_message, msg_time=None):
    """解析消息：返回 dict(codes, names, type, confidence, time, evidence)"""
    r = dict(codes=[], names=[], type='unknown', confidence=0.0,
             evidence='', recommendation_time=None)
    if not raw_message:
        r['evidence'] = 'empty_message'
        return r
    t, conf, ev = detect_type(raw_message)
    r['type'], r['confidence'], r['evidence'] = t, conf, ev
    # 代码
    codes = []
    for m in CODE_RE.finditer(raw_message):
        c = norm_code(m.group(1))
        if c and c not in codes:
            codes.append(c)
    r['codes'] = codes
    # 时间
    if msg_time:
        r['recommendation_time'] = msg_time
    else:
        m = TIME_RE.search(raw_message)
        if m:
            hh, mm = int(m.group(1)), int(m.group(2))
            if 0 <= hh < 24 and 0 <= mm < 60:
                r['recommendation_time'] = '%02d:%02d' % (hh, mm)
    return r


def persist_recommendation(recommendation_date, raw_message,
                           recommendation_type=None, advisor_name=None,
                           recommendation_time=None, message_source='paste',
                           parse_confidence=None, source_file=None,
                           source_row=None, stock_items=None):
    """写入一条推荐（幂等：message_hash 唯一）。

    stock_items: [{'stock_code','stock_name','parsed_text','original_order'}]
    返回 (recommendation_id, created: bool)
    """
    parsed = parse_message(raw_message, recommendation_time)
    rtype = recommendation_type if recommendation_type in TYPES else parsed['type']
    if rtype not in TYPES:
        rtype = 'unknown'
    h = msg_hash(raw_message, recommendation_date, rtype)
    rid = 'rec_%s_%s_%s' % (recommendation_date.replace('-', ''),
                            rtype[:4], h[:10])
    c = conn()
    cur = c.cursor()
    # 幂等
    cur.execute("SELECT recommendation_id FROM recommendations WHERE message_hash=?",
                (h,))
    row = cur.fetchone()
    if row:
        c.close()
        return row['recommendation_id'], False
    try:
        cur.execute("""
            INSERT INTO recommendations(
                recommendation_id, recommendation_type, recommendation_date,
                raw_message, message_source, message_hash, advisor_name,
                recommendation_time, capture_time, created_at,
                parse_status, parse_confidence, correction_status,
                source_file, source_row, status)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", (
            rid, rtype, recommendation_date, raw_message, message_source, h,
            advisor_name, parsed['recommendation_time'], now(), now(),
            'parsed', (parse_confidence if parse_confidence is not None
                       else parsed['confidence']),
            'none', source_file, source_row, 'active'))
        # items
        items = stock_items
        if items is None:
            items = [dict(stock_code=x, stock_name=None, parsed_text=None,
                          original_order=i)
                     for i, x in enumerate(parsed['codes'])]
        for i, it in enumerate(items):
            code = norm_code(it.get('stock_code'))
            if not code:
                continue
            cur.execute("""
                INSERT OR IGNORE INTO recommendation_items(
                    recommendation_id, stock_code, stock_name,
                    recommendation_type, original_order, parsed_text,
                    parse_status, created_at)
                VALUES (?,?,?,?,?,?,?,?)""", (
                rid, code, it.get('stock_name'), rtype,
                it.get('original_order', i), it.get('parsed_text'),
                'parsed', now()))
        # event
        cur.execute("""
            INSERT INTO recommendation_events(
                recommendation_id, stock_code, event_type, event_time,
                event_source, payload_json, created_at)
            VALUES (?,?,?,?,?,?,?)""", (
            rid, None, 'message_captured', now(), message_source,
            json.dumps(parsed, ensure_ascii=False), now()))
        c.commit()
        auto_enqueue_backfill([norm_code(it.get('stock_code'))
                               for it in (items or [])
                               if it.get('stock_code')])
        return rid, True
    except Exception as e:
        c.rollback()
        raise
    finally:
        c.close()


def auto_enqueue_backfill(codes, priority='P0'):
    """新推荐股票自动进入补数优先队列（缺什么补什么）

    只入队，不阻塞录入；失败不影响推荐保存。
    """
    try:
        import sys as _sys, os as _os
        _root = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
        if _root not in _sys.path:
            _sys.path.insert(0, _root)
        from daily_data_updater import priority as PQ
        n = 0
        for code in codes:
            if not code:
                continue
            for dt in ('daily', 'minute', 'auction'):
                PQ.enqueue(code, dt, priority, 'new_recommendation')
                n += 1
        return n
    except Exception:
        return 0


def add_event(recommendation_id, event_type, stock_code=None,
              event_source='gui', payload=None):
    c = conn()
    try:
        c.execute("""INSERT INTO recommendation_events(
            recommendation_id, stock_code, event_type, event_time,
            event_source, payload_json, created_at) VALUES (?,?,?,?,?,?,?)""",
            (recommendation_id, stock_code, event_type, now(), event_source,
             json.dumps(payload, ensure_ascii=False) if payload else None,
             now()))
        c.commit()
    finally:
        c.close()


def record_correction(target_table, target_key, field_name,
                      old_value, new_value, reason, operator_source='gui'):
    c = conn()
    try:
        c.execute("""INSERT INTO correction_audit(
            target_table, target_key, field_name, old_value, new_value,
            reason, operator_source, corrected_at)
            VALUES (?,?,?,?,?,?,?,?)""",
            (target_table, str(target_key), field_name, str(old_value),
             str(new_value), reason, operator_source, now()))
        c.commit()
    finally:
        c.close()


# ============================================================
# 历史 CSV 迁移
# ============================================================
def migrate_wechat_recs(verbose=True):
    """迁移 wechat_recs.csv（121 行）。

    表头: send_time,date,sender,advisor,title,n,codes,names
    无 raw_message -> NULL（不补造，用 title 作为可得的最接近原文）
    无类别 -> unknown
    """
    p = os.path.join(ROOT, 'wechat_recs.csv')
    if not os.path.exists(p):
        return dict(skipped='file_not_found')
    stats = dict(file='wechat_recs.csv', total=0, created=0, existed=0,
                 failed=0, types={})
    c = conn()
    cur = c.cursor()
    with open(p, encoding='utf-8-sig', errors='replace') as f:
        rd = csv.DictReader(f)
        for i, row in enumerate(rd, start=2):
            stats['total'] += 1
            send_time = (row.get('send_time') or '').strip()
            date = (row.get('date') or '').strip()
            if not date:
                stats['failed'] += 1
                continue
            if len(date) == 8 and date.isdigit():
                date = '%s-%s-%s' % (date[:4], date[4:6], date[6:])
            codes = [x.strip() for x in (row.get('codes') or '').split(',')
                     if x.strip()]
            names = [x.strip() for x in (row.get('names') or '').split(',')
                     if x.strip()]
            title = (row.get('title') or '').strip()
            # 历史无原文：仅保留可得文本，明确标记
            raw = title if title else None
            rec_time = None
            if send_time and len(send_time) >= 5:
                rec_time = send_time[:5] if ':' in send_time[:6] else None
            h = msg_hash(raw or ('%s|%s' % (date, ','.join(codes))), date,
                         'unknown')
            rid = 'rec_%s_unk_%s' % (date.replace('-', ''), h[:10])
            cur.execute("SELECT 1 FROM recommendations WHERE message_hash=?",
                        (h,))
            if cur.fetchone():
                stats['existed'] += 1
                stats['types']['unknown'] = stats['types'].get('unknown', 0) + 1
                continue
            try:
                cur.execute("""INSERT INTO recommendations(
                    recommendation_id, recommendation_type,
                    recommendation_date, raw_message, message_source,
                    message_hash, advisor_name, recommendation_time,
                    capture_time, created_at, parse_status,
                    parse_confidence, correction_status, source_file,
                    source_row, status, note)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", (
                    rid, 'unknown', date, raw, 'wechat_recs.csv', h,
                    row.get('advisor') or row.get('sender'),
                    rec_time, None, now(), 'legacy_import', 0.0, 'none',
                    'wechat_recs.csv', i, 'active',
                    '历史导入：无原始消息正文，raw_message 为 title 或 NULL；'
                    '类别未知标记 unknown，未猜测'))
                for j, cd in enumerate(codes):
                    nc = norm_code(cd)
                    if not nc:
                        continue
                    cur.execute("""INSERT OR IGNORE INTO recommendation_items(
                        recommendation_id, stock_code, stock_name,
                        recommendation_type, original_order, parsed_text,
                        parse_status, created_at)
                        VALUES (?,?,?,?,?,?,?,?)""", (
                        rid, nc, names[j] if j < len(names) else None,
                        'unknown', j, cd, 'legacy_import', now()))
                stats['created'] += 1
                stats['types']['unknown'] = stats['types'].get('unknown', 0) + 1
            except Exception as e:
                stats['failed'] += 1
                if verbose:
                    print('    行%d 失败: %s' % (i, str(e)[:60]))
    c.commit()
    c.close()
    return stats


def stats_by_type(start_date=None, end_date=None):
    """按类别独立统计（unknown 不混入三类）"""
    c = conn()
    cur = c.cursor()
    out = {}
    for t in TYPES:
        q = """SELECT COUNT(DISTINCT r.recommendation_id) n_rec,
                      COUNT(i.item_id) n_item
               FROM recommendations r
               LEFT JOIN recommendation_items i
                 ON i.recommendation_id=r.recommendation_id
               WHERE r.recommendation_type=?"""
        params = [t]
        if start_date:
            q += " AND r.recommendation_date>=?"
            params.append(start_date)
        if end_date:
            q += " AND r.recommendation_date<=?"
            params.append(end_date)
        cur.execute(q, params)
        r = cur.fetchone()
        out[t] = dict(label=TYPE_LABEL[t], recommendations=r['n_rec'],
                      items=r['n_item'])
    c.close()
    return out


def today_summary(date=None):
    date = date or datetime.date.today().strftime('%Y-%m-%d')
    s = stats_by_type(date, date)
    for t in ('free', 'quantitative', 'guidance'):
        s[t]['expected'] = EXPECTED_DAILY[t]
        s[t]['deficit'] = max(0, EXPECTED_DAILY[t] - s[t]['items'])
    return dict(date=date, by_type=s)


def main():
    print('=' * 78)
    print('三类推荐服务层：历史 CSV 迁移 + 统计')
    print('=' * 78)
    print('\n[1] 迁移 wechat_recs.csv')
    s = migrate_wechat_recs()
    print('  %s' % json.dumps(s, ensure_ascii=False))
    print('\n[2] 按类别统计')
    st = stats_by_type()
    for t, v in st.items():
        print('  %-14s %-8s 推荐批次=%3d  股票条目=%3d'
              % (t, v['label'], v['recommendations'], v['items']))
    print('\n[3] 今日汇总')
    print('  %s' % json.dumps(today_summary(), ensure_ascii=False, indent=1))
    return 0


if __name__ == '__main__':
    sys.exit(main())
