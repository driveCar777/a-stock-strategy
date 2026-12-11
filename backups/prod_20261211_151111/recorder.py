# -*- coding: utf-8 -*-
"""记录器：把消息、推荐股票、处理状态、错误写入数据库

设计原则：
  * 所有失败都必须记录，不允许静默
  * 同一消息重复写入自动去重
"""
import os
import sys
import json
import hashlib
import datetime
import traceback

_HERE = os.path.dirname(os.path.abspath(__file__))
if os.path.dirname(_HERE) not in sys.path:
    sys.path.insert(0, os.path.dirname(_HERE))

from advisor_decision.db import Db
from advisor_decision import message_classifier as MC


def _now():
    return datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')


def _hash(text):
    return hashlib.md5((text or '').encode('utf-8', 'ignore')).hexdigest()


class Recorder:
    def __init__(self, db=None):
        self.db = db or Db()

    # ---------- 消息 ----------
    def save_message(self, msg_time, codes, raw_text, adviser_name=None,
                     adviser_license=None, captured_at=None):
        """保存一条消息 + 其股票明细 + 分类结果

        返回 dict(message_id, msg_type, tradable, inserted, stocks_saved, reason)
        """
        cls = MC.classify(raw_text, codes, msg_time)
        ts = msg_time.strftime('%Y-%m-%d %H:%M:%S') if hasattr(msg_time, 'strftime') else str(msg_time)
        h = _hash(raw_text)
        tradable = 1 if MC.is_tradable(cls['type']) else 0

        # 去重：同一 msg_time + raw_hash 只存一次
        exist = self.db.query('SELECT id FROM messages WHERE msg_time=? AND raw_hash=?',
                              (ts, h))
        if exist:
            mid = exist[0]['id']
            inserted = False
        else:
            cur = self.db.execute(
                'INSERT INTO messages(msg_time, captured_at, adviser_name, adviser_license, '
                'msg_type, type_confidence, needs_review, classify_reason, raw_text, raw_hash, source) '
                'VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                (ts, captured_at or _now(), adviser_name, adviser_license,
                 cls['type'], cls['confidence'], 1 if cls['needs_review'] else 0,
                 '; '.join(cls['reasons']), (raw_text or '')[:4000], h, 'wechat'))
            mid = cur.lastrowid
            inserted = True

        saved = 0
        for seq, (nm, cd) in enumerate(codes or [], 1):
            try:
                self.db.execute(
                    'INSERT OR IGNORE INTO recommendation_stocks'
                    '(message_id, stock_code, stock_name, seq, trade_eligible) '
                    'VALUES (?,?,?,?,?)',
                    (mid, cd, nm, seq, tradable))
                saved += 1
            except Exception as e:
                self.log_error('recorder', 'save_stock', cd, 'db_error', str(e))

        return dict(message_id=mid, msg_type=cls['type'], tradable=bool(tradable),
                    inserted=inserted, stocks_saved=saved,
                    needs_review=cls['needs_review'], reasons=cls['reasons'])

    # ---------- 处理状态 ----------
    def set_status(self, trade_date, stock_code, stage, status, reason=None, detail=None):
        self.db.execute(
            'INSERT INTO processing_status(trade_date, stock_code, stage, status, reason, detail, updated_at) '
            'VALUES (?,?,?,?,?,?,?) '
            'ON CONFLICT(trade_date, stock_code, stage) DO UPDATE SET '
            'status=excluded.status, reason=excluded.reason, detail=excluded.detail, '
            'updated_at=excluded.updated_at',
            (trade_date, stock_code, stage, status, reason, detail, _now()))

    # ---------- 错误 ----------
    def log_error(self, module, stage, stock_code, error_type, message, tb=None):
        self.db.execute(
            'INSERT INTO error_log(created_at, module, stage, stock_code, error_type, message, traceback) '
            'VALUES (?,?,?,?,?,?,?)',
            (_now(), module, stage, stock_code, error_type, str(message)[:2000],
             (tb or traceback.format_exc())[:4000]))

    # ---------- 分析记录 ----------
    def save_analysis(self, trade_date, stock_code, analysis_type, payload):
        self.db.execute(
            'INSERT INTO analysis_records(trade_date, stock_code, analysis_type, payload, created_at) '
            'VALUES (?,?,?,?,?)',
            (trade_date, stock_code, analysis_type,
             json.dumps(payload, ensure_ascii=False), _now()))

    # ---------- 查询 ----------
    def today_recommendations(self, trade_date):
        """返回当天全部可交易推荐股票（去重）"""
        rows = self.db.query(
            'SELECT m.msg_time, m.adviser_name, s.stock_code, s.stock_name '
            'FROM messages m JOIN recommendation_stocks s ON s.message_id=m.id '
            'WHERE substr(m.msg_time,1,10)=? AND s.trade_eligible=1 '
            'ORDER BY m.msg_time, s.seq',
            (trade_date,))
        seen = {}
        for r in rows:
            if r['stock_code'] not in seen:
                seen[r['stock_code']] = r
        return list(seen.values())

    def message_summary(self, trade_date):
        return self.db.query(
            'SELECT msg_time, msg_type, type_confidence, needs_review, adviser_name, '
            'classify_reason, id FROM messages WHERE substr(msg_time,1,10)=? ORDER BY msg_time',
            (trade_date,))

    def close(self):
        self.db.close()
