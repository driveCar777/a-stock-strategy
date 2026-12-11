# -*- coding: utf-8 -*-
r"""修正：codes/names 为空格分隔；重做历史迁移（幂等清理 + 重导）"""
import os
import re
import csv
import sys
import json
import sqlite3
import hashlib
import datetime

ROOT = r'D:\DeepseekHarness\股票分析投资'
DB = os.path.join(ROOT, 'stock_strategy', 'data', 'stock.db')
sys.path.insert(0, ROOT)
from advisor_decision.recs_service import msg_hash, norm_code, now

SPLIT_RE = re.compile(r'[,\s;，、]+')


def split_multi(s):
    if not s:
        return []
    return [x.strip() for x in SPLIT_RE.split(s) if x.strip()]


def main():
    print('=' * 78)
    print('修正历史迁移：支持空格分隔')
    print('=' * 78)
    c = sqlite3.connect(DB, timeout=30)
    c.row_factory = sqlite3.Row
    cur = c.cursor()

    # 1. 清理旧的 legacy 导入（只删 source_file='wechat_recs.csv' 的）
    cur.execute("""SELECT COUNT(*) FROM recommendations
                   WHERE source_file='wechat_recs.csv'""")
    old = cur.fetchone()[0]
    print('  旧 legacy 导入: %d 条，先删除重导' % old)
    cur.execute("""DELETE FROM recommendation_items
                   WHERE recommendation_id IN (
                     SELECT recommendation_id FROM recommendations
                     WHERE source_file='wechat_recs.csv')""")
    cur.execute("""DELETE FROM recommendation_events
                   WHERE recommendation_id IN (
                     SELECT recommendation_id FROM recommendations
                     WHERE source_file='wechat_recs.csv')""")
    cur.execute("""DELETE FROM recommendations
                   WHERE source_file='wechat_recs.csv'""")
    c.commit()

    # 2. 重新导入
    p = os.path.join(ROOT, 'wechat_recs.csv')
    stats = dict(total=0, created=0, existed=0, failed=0,
                 items=0, codes_by_row={})
    with open(p, encoding='utf-8-sig', errors='replace') as f:
        rd = csv.DictReader(f)
        for i, row in enumerate(rd, start=2):
            stats['total'] += 1
            date = (row.get('date') or '').strip()
            if not date:
                stats['failed'] += 1
                continue
            if len(date) == 8 and date.isdigit():
                date = '%s-%s-%s' % (date[:4], date[4:6], date[6:])
            codes = split_multi(row.get('codes'))
            names = split_multi(row.get('names'))
            title = (row.get('title') or '').strip()
            raw = title if title else None
            send_time = (row.get('send_time') or '').strip()
            rec_time = None
            m = re.search(r'(\d{2}:\d{2})', send_time)
            if m:
                rec_time = m.group(1)
            # hash 必须含 date+send_time+codes+title，确保每行唯一
            content = '|'.join([date, send_time,
                                ' '.join(codes), title or ''])
            h = hashlib.sha256(content.encode('utf-8')).hexdigest()[:32]
            rid = 'rec_%s_unk_%s' % (date.replace('-', ''), h[:10])
            cur.execute("SELECT 1 FROM recommendations WHERE recommendation_id=?",
                        (rid,))
            if cur.fetchone():
                stats['existed'] += 1
                continue
            try:
                cur.execute("""INSERT INTO recommendations(
                    recommendation_id, recommendation_type, recommendation_date,
                    raw_message, message_source, message_hash, advisor_name,
                    recommendation_time, capture_time, created_at,
                    parse_status, parse_confidence, correction_status,
                    source_file, source_row, status, note)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", (
                    rid, 'unknown', date, raw, 'wechat_recs.csv', h,
                    row.get('advisor') or row.get('sender'),
                    rec_time, None, now(), 'legacy_import', 0.0, 'none',
                    'wechat_recs.csv', i, 'active',
                    '历史导入：raw_message=title（无原始消息正文）；'
                    'sentence_advisor=%s' % (row.get('advisor') or '')))
                n_item = 0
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
                    n_item += 1
                stats['created'] += 1
                stats['items'] += n_item
                stats['codes_by_row'][str(n_item)] = \
                    stats['codes_by_row'].get(str(n_item), 0) + 1
            except Exception as e:
                stats['failed'] += 1
                print('    行%d 失败: %s' % (i, str(e)[:70]))
    c.commit()

    # 3. 核对
    print('\n  迁移结果:')
    print('    原始行数: %d' % stats['total'])
    print('    成功创建: %d' % stats['created'])
    print('    重复跳过: %d' % stats['existed'])
    print('    失败:     %d' % stats['failed'])
    print('    股票条目: %d' % stats['items'])
    print('    每行股票数分布: %s' % stats['codes_by_row'])

    cur.execute("""SELECT COUNT(*) FROM recommendation_items
                   WHERE recommendation_type='unknown'""")
    print('    DB中unknown条目: %d' % cur.fetchone()[0])

    # 4. 交叉核对原始 CSV 总股票数
    with open(p, encoding='utf-8-sig', errors='replace') as f:
        tot_codes = sum(len(split_multi(r.get('codes')))
                        for r in csv.DictReader(f))
    print('\n  原始CSV总股票条目: %d' % tot_codes)
    print('  迁移后条目:        %d' % stats['items'])
    print('  一致性: %s' % ('✅' if tot_codes == stats['items'] else '❌'))

    c.close()
    json.dump(stats, open(
        os.path.join(ROOT, 'backups',
                     'migration_wechat_recs_fixed.json'), 'w',
        encoding='utf-8'), ensure_ascii=False, indent=1)
    return 0 if tot_codes == stats['items'] else 1


if __name__ == '__main__':
    sys.exit(main())
