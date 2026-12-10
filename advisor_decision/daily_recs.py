# -*- coding: utf-8 -*-
"""每日推荐聚合（阶段1 核心）

替代原来"只取 recs[-1]"的逻辑：
  1. 读取当天全部消息
  2. 逐条分类
  3. 只把 recommendation 类型视为可交易
  4. 聚合去重所有可交易推荐股票
  5. 无法确定的标记待人工确认
  6. 全部过程落库，失败不静默

对外接口：
    get_today(date=None) -> dict
"""
import os
import sys
import datetime

_HERE = os.path.dirname(os.path.abspath(__file__))
if os.path.dirname(_HERE) not in sys.path:
    sys.path.insert(0, os.path.dirname(_HERE))

from advisor_decision import message_classifier as MC
from advisor_decision.recorder import Recorder
from advisor_decision.db import Db


def _norm_code(cd):
    """6位代码 -> 带交易所后缀"""
    if cd.startswith('6'):
        return cd + '.SH'
    if cd.startswith(('0', '3')):
        return cd + '.SZ'
    if cd.startswith(('4', '8')):
        return cd + '.BJ'
    return cd


def get_today(date=None, db=None, days=1, save=True):
    """获取指定日期（默认今天）的全部投顾推荐

    返回 dict:
      date, total_messages, classification: {type: n},
      tradable_stocks: [{code, name, full_code, msg_time, adviser, message_id}],
      needs_review: [{msg_time, msg_type, codes, reasons}],
      failed: [{stage, error}]
    """
    date = date or datetime.date.today()
    date_str = date.strftime('%Y-%m-%d') if isinstance(date, datetime.date) else str(date)

    result = dict(date=date_str, total_messages=0, classification={},
                  tradable_stocks=[], needs_review=[], failed=[],
                  errors=[], generated_at=datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'))

    # 1. 读消息（只读微信库）
    try:
        import wechat_pick as W
        recs = W.read_recent(days=days)
    except Exception as e:
        result['failed'].append(dict(stage='read_wechat', error=repr(e)))
        if save:
            try:
                Recorder(db).log_error('daily_recs', 'read_wechat', None, 'wechat_error', str(e))
            except Exception:
                pass
        return result

    # 2. 过滤到目标日期
    day_recs = [r for r in recs if r[0].strftime('%Y-%m-%d') == date_str]
    result['total_messages'] = len(day_recs)

    prev_date = (date - datetime.timedelta(days=1)) if isinstance(date, datetime.date) else None

    owned_conn = False
    rec = None
    if save:
        try:
            if db is None:
                db = Db()
                owned_conn = True
            rec = Recorder(db)
        except Exception as e:
            result['failed'].append(dict(stage='init_db', error=repr(e)))

    seen_codes = {}
    for ts, codes, raw in sorted(day_recs, key=lambda x: x[0]):
        cls = MC.classify(raw, codes, ts)
        t = cls['type']
        result['classification'][t] = result['classification'].get(t, 0) + 1

        # 落库
        if rec:
            try:
                r = rec.save_message(ts, codes, raw)
                result.setdefault('saved', []).append(
                    dict(msg_time=ts.strftime('%H:%M:%S'), type=r['msg_type'],
                         inserted=r['inserted'], stocks=r['stocks_saved']))
            except Exception as e:
                result['failed'].append(dict(stage='save_message',
                                             msg_time=ts.strftime('%H:%M:%S'), error=repr(e)))
                if rec:
                    rec.log_error('daily_recs', 'save_message', None, 'db_error', str(e))

        if cls['needs_review']:
            result['needs_review'].append(dict(
                msg_time=ts.strftime('%H:%M:%S'), msg_type=t,
                codes=[c for _, c in codes], reasons=cls['reasons']))
            continue

        if not MC.is_tradable(t):
            continue

        # 可交易推荐：聚合去重
        for nm, cd in codes:
            if cd in seen_codes:
                continue
            seen_codes[cd] = dict(
                code=cd, name=nm, full_code=_norm_code(cd),
                msg_time=ts.strftime('%H:%M:%S'),
                adviser=None, message_id=None, seq=len(seen_codes) + 1)

    result['tradable_stocks'] = list(seen_codes.values())

    # 交叉验证：对比数据库
    if rec:
        try:
            db_stocks = rec.today_recommendations(date_str)
            result['db_tradable_count'] = len(db_stocks)
            if len(db_stocks) != len(result['tradable_stocks']):
                result['failed'].append(dict(
                    stage='consistency_check',
                    error='内存 %d 只 vs 数据库 %d 只不一致' %
                          (len(result['tradable_stocks']), len(db_stocks))))
        except Exception as e:
            result['failed'].append(dict(stage='db_query', error=repr(e)))

    if owned_conn and db:
        db.close()
    return result


def format_summary(r):
    """人类可读摘要"""
    lines = ['投顾推荐汇总 %s' % r['date']]
    lines.append('消息 %d 条，分类: %s' % (r['total_messages'], r['classification']))
    stocks = r['tradable_stocks']
    if stocks:
        lines.append('可交易推荐 %d 只:' % len(stocks))
        for s in stocks:
            lines.append('  %d. %s %s（%s）' % (s['seq'], s['full_code'], s['name'], s['msg_time']))
    else:
        lines.append('今日无可交易推荐')
    if r['needs_review']:
        lines.append('待人工确认 %d 条:' % len(r['needs_review']))
        for n in r['needs_review']:
            lines.append('  %s %s -> %s' % (n['msg_time'], n['msg_type'], ','.join(n['codes'])))
    if r['failed']:
        lines.append('失败 %d 项:' % len(r['failed']))
        for f in r['failed']:
            lines.append('  [%s] %s' % (f['stage'], f['error'][:80]))
    return '\n'.join(lines)
