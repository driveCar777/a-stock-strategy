# -*- coding: utf-8 -*-
r"""应用服务层：行情 / 新闻 / DeepSeek / 交易参考 / 模拟账户

统一所有模块的规则入口：
  * 行情：带时间戳、来源、有效性、过期判定
  * 新闻：真实接口优先，失败明确返回失败（不编造）
  * DeepSeek：key 复用 advisor_decision.config
  * 交易参考：含生成时间，只用生成时可得的数据
  * 模拟账户：5,000元，每日≤2笔，真实交易规则
"""
import os
import re
import sys
import json
import math
import time
import sqlite3
import datetime
import urllib.request
import urllib.parse

ROOT = r'D:\DeepseekHarness\股票分析投资'
DB = os.path.join(ROOT, 'stock_strategy', 'data', 'stock.db')
sys.path.insert(0, ROOT)

STALE_SECONDS = 300          # 行情超过5分钟视为过期
INIT_CASH = 5000.0
MAX_BUY_PER_DAY = 2


def now():
    return datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')


def today():
    return datetime.date.today().strftime('%Y-%m-%d')


def db():
    c = sqlite3.connect(DB, timeout=30)
    c.row_factory = sqlite3.Row
    return c


def _num(x):
    try:
        v = float(x)
        return v if math.isfinite(v) else None
    except Exception:
        return None


# ============================================================
# 行情
# ============================================================
class Quote(dict):
    """行情对象：含时间/来源/有效性/过期标记"""
    pass


def _tencent_quote(codes):
    """腾讯行情（免费、无需key）"""
    if not codes:
        return {}
    q = ','.join(('sh' if c.endswith('.SH') else
                  'bj' if c.endswith('.BJ') else 'sz') + c[:6]
                 for c in codes)
    url = 'http://qt.gtimg.cn/q=%s' % q
    out = {}
    try:
        req = urllib.request.Request(url, headers={
            'User-Agent': 'Mozilla/5.0'})
        raw = urllib.request.urlopen(req, timeout=6).read()
        for enc in ('gbk', 'utf-8'):
            try:
                txt = raw.decode(enc)
                break
            except Exception:
                continue
        for line in txt.split(';'):
            if '="' not in line:
                continue
            body = line.split('="', 1)[1].rstrip('"\n')
            f = body.split('~')
            if len(f) < 40:
                continue
            code6 = f[2] if len(f) > 2 else ''
            suffix = ('.SH' if code6.startswith('6') else
                      '.BJ' if code6.startswith(('4', '8')) else '.SZ')
            out[code6 + suffix] = dict(
                name=f[1],
                price=_num(f[3]),
                pre_close=_num(f[4]),
                open=_num(f[5]),
                high=_num(f[33]) if len(f) > 33 else None,
                low=_num(f[34]) if len(f) > 34 else None,
                volume=_num(f[6]),
                amount=_num(f[37]) if len(f) > 37 else None,
                quote_time=f[30] if len(f) > 30 else None,
                source='tencent',
            )
    except Exception as e:
        return {'__error__': str(e)[:100]}
    return out


def get_quotes(codes):
    """批量行情，返回 {code: Quote}；失败时明确标注不可用"""
    ts = now()
    raw = _tencent_quote(codes)
    if '__error__' in raw:
        return {c: Quote(code=c, available=False, error=raw['__error__'],
                         fetched_at=ts, source='tencent') for c in codes}
    out = {}
    for c in codes:
        d = raw.get(c)
        if not d:
            out[c] = Quote(code=c, available=False, error='no_data',
                           fetched_at=ts, source='tencent')
            continue
        # 过期判定
        stale = False
        age = None
        if d.get('quote_time'):
            try:
                qt = datetime.datetime.strptime(d['quote_time'],
                                                '%Y%m%d%H%M%S')
                age = (datetime.datetime.now() - qt).total_seconds()
                stale = age > STALE_SECONDS * 12  # 交易时段外放宽
            except Exception:
                pass
        d.update(code=c, available=True, fetched_at=ts, age_sec=age,
                 stale=stale, valid=bool(d.get('price')))
        out[c] = Quote(d)
    return out


def quote_or_none(code):
    q = get_quotes([code]).get(code)
    return q if q and q.get('available') and q.get('price') else None


# ============================================================
# 新闻
# ============================================================
NEWS_SOURCES = []


def fetch_news(code, limit=10):
    """获取新闻。当前无可用免费新闻接口时，明确返回失败（不编造）"""
    # 尝试东方财富公告接口（公开、无需 key）
    results = []
    err = None
    try:
        url = ('http://np-anotice-stock.eastmoney.com/api/security/ann?'
               'sr=-1&page_size=%d&page_index=1&ann_type=A&client_source='
               'web&stock_list=%s' % (limit, code[:6]))
        req = urllib.request.Request(url, headers={
            'User-Agent': 'Mozilla/5.0', 'Referer': 'https://data.eastmoney.com/'})
        raw = urllib.request.urlopen(req, timeout=8).read()
        j = json.loads(raw.decode('utf-8', errors='replace'))
        for it in (j.get('data', {}).get('list') or [])[:limit]:
            results.append(dict(
                title=it.get('title'),
                source='东方财富公告',
                publish_time=(it.get('notice_date') or '')[:19].replace('T', ' '),
                event_time=None,
                url=('https://data.eastmoney.com/notices/detail/%s/%s.html'
                     % (code[:6], it.get('art_code', ''))),
                summary=None,
                raw=it))
    except Exception as e:
        err = str(e)[:120]
    return dict(code=code, fetched_at=now(), source='eastmoney_ann',
                articles=results, count=len(results),
                available=bool(results), error=err,
                note=('无新闻接口返回数据' if not results else ''))


def save_news(code, articles):
    """落库 + 去重（content_hash）"""
    import hashlib
    c = db()
    cur = c.cursor()
    saved = 0
    dup = 0
    for a in articles:
        h = hashlib.sha256(
            (str(a.get('title')) + '|' + str(a.get('publish_time'))).encode(
                'utf-8')).hexdigest()[:32]
        cur.execute("SELECT news_id FROM news_articles WHERE content_hash=?", (h,))
        r = cur.fetchone()
        if r:
            dup += 1
            continue
        cur.execute("""INSERT INTO news_articles(
            stock_code, title, source, publish_time, event_time, url,
            summary, fetched_at, content_hash) VALUES (?,?,?,?,?,?,?,?,?)""",
            (code, a.get('title'), a.get('source'), a.get('publish_time'),
             a.get('event_time'), a.get('url'), a.get('summary'), now(), h))
        saved += 1
    c.commit()
    c.close()
    return dict(saved=saved, duplicate=dup)


# ============================================================
# DeepSeek
# ============================================================
def deepseek_available():
    try:
        from advisor_decision import config as cfg
        return bool(cfg.get_deepseek_key())
    except Exception:
        return False


def deepseek_score(code, name, rec_type, news):
    """结构化评分。失败返回明确错误，不伪造"""
    try:
        from advisor_decision import config as cfg
        key = cfg.get_deepseek_key()
    except Exception as e:
        return dict(ok=False, error='config_unavailable: %s' % str(e)[:60])
    if not key:
        return dict(ok=False, error='deepseek_key_missing')
    if not news or not news.get('articles'):
        return dict(ok=False, error='no_news_available',
                    note='无新闻时不调用模型，避免编造')
    lines = []
    for i, a in enumerate(news['articles'][:8], 1):
        lines.append('%d. [%s] %s (%s) %s' % (
            i, a.get('source'), a.get('title'), a.get('publish_time'),
            a.get('url') or ''))
    prompt = (
        '你是A股研究助理。基于以下真实新闻，对股票 %s(%s) 做结构化评估。'
        '不得编造新闻，不得预测收益率。只输出JSON。\n'
        '推荐类型:%s\n新闻列表:\n%s\n\n'
        '输出JSON字段: relevance(0-1), direction(bullish/bearish/neutral/'
        'unclear), direction_strength(0-1), credibility(0-1), '
        'timeliness(0-1), overall_score(-1到1), verdict, reasoning, '
        'uncertainties, risk_note' % (name or '', code, rec_type,
                                      '\n'.join(lines)))
    try:
        body = json.dumps({
            'model': 'deepseek-chat',
            'messages': [{'role': 'user', 'content': prompt}],
            'temperature': 0.2,
            'response_format': {'type': 'json_object'},
        }).encode('utf-8')
        req = urllib.request.Request(
            'https://api.deepseek.com/chat/completions', data=body,
            headers={'Content-Type': 'application/json',
                     'Authorization': 'Bearer %s' % key})
        raw = urllib.request.urlopen(req, timeout=45).read()
        j = json.loads(raw.decode('utf-8'))
        txt = j['choices'][0]['message']['content']
        m = re.search(r'\{.*\}', txt, re.S)
        data = json.loads(m.group(0) if m else txt)
        return dict(ok=True, data=data, model='deepseek-chat',
                    prompt_version='v1', scored_at=now(),
                    news_ids=[a.get('title') for a in news['articles'][:8]])
    except Exception as e:
        return dict(ok=False, error='deepseek_call_failed: %s' % str(e)[:100])


def save_news_score(code, trade_date, score):
    if not score.get('ok'):
        return None
    d = score['data']
    c = db()
    try:
        c.execute("UPDATE news_scores SET is_latest=0 WHERE stock_code=? AND trade_date=?",
                  (code, trade_date))
        c.execute("""INSERT INTO news_scores(
            stock_code, trade_date, news_ids, relevance, direction,
            direction_strength, credibility, timeliness, overall_score,
            verdict, reasoning, uncertainties, risk_note, model_name,
            prompt_version, scoring_time, created_at, is_latest)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1)""", (
            code, trade_date, json.dumps(score.get('news_ids'),
                                         ensure_ascii=False),
            _num(d.get('relevance')), d.get('direction'),
            _num(d.get('direction_strength')), _num(d.get('credibility')),
            _num(d.get('timeliness')), _num(d.get('overall_score')),
            d.get('verdict'), d.get('reasoning'), d.get('uncertainties'),
            d.get('risk_note'), score.get('model'),
            score.get('prompt_version'), score.get('scored_at'), now()))
        c.commit()
        return c.execute('SELECT last_insert_rowid()').fetchone()[0]
    finally:
        c.close()


def latest_score(code, trade_date):
    c = db()
    try:
        r = c.execute("""SELECT * FROM news_scores
            WHERE stock_code=? AND trade_date=? AND is_latest=1
            ORDER BY score_id DESC LIMIT 1""", (code, trade_date)).fetchone()
        return dict(r) if r else None
    finally:
        c.close()


# ============================================================
# 交易规则配置
# ============================================================
FEES = dict(
    commission_rate=0.0001,     # 万1
    commission_min=5.0,
    stamp_tax_rate=0.001,       # 卖出
    transfer_fee_rate=0.00001,
)


def lot_size(code):
    """不同市场最小买入单位"""
    if code.endswith('.BJ'):
        return 100
    return 100


def calc_buy_fee(amount):
    return max(amount * FEES['commission_rate'], FEES['commission_min']) + \
        amount * FEES['transfer_fee_rate']


def calc_sell_fee(amount):
    return max(amount * FEES['commission_rate'], FEES['commission_min']) + \
        amount * FEES['transfer_fee_rate'] + amount * FEES['stamp_tax_rate']


# ============================================================
# 交易参考
# ============================================================
def make_trade_reference(recommendation_id, code, name, rec_type,
                         recommendation_time=None):
    """生成当日有效参考；只用生成时刻可得数据"""
    q = quote_or_none(code)
    if not q:
        return dict(ok=False, error='行情不可用，暂不提供参考',
                    recommendation_id=recommendation_id, code=code)
    px = q['price']
    if not px or px <= 0:
        return dict(ok=False, error='价格无效', recommendation_id=recommendation_id,
                    code=code)
    pre = q.get('pre_close') or px
    pct = (px / pre - 1) * 100 if pre else 0
    sc = latest_score(code, today())
    news_score = sc.get('overall_score') if sc else None
    # 保守规则：观察区间 ±1.5%，止损 -4%，止盈 +6%（按评分微调）
    adj = 0.0
    if news_score is not None:
        adj = max(-0.02, min(0.02, news_score * 0.02))
    watch_low = round(px * (1 - 0.015), 2)
    watch_high = round(px * (1 + 0.01), 2)
    tp = round(px * (1 + 0.06 + adj), 2)
    sl = round(px * (1 - 0.04 + adj), 2)
    basis = dict(
        quote_time=q.get('quote_time'), quote_source=q.get('source'),
        quote_age_sec=q.get('age_sec'), stale=q.get('stale'),
        pre_close=pre, day_pct=round(pct, 3),
        news_score=news_score,
        rule_version='ref_v1',
        note='基于生成时刻可得行情；不含生成后数据',
    )
    c = db()
    try:
        c.execute("""INSERT INTO trade_references(
            recommendation_id, stock_code, trade_date, reference_time,
            quote_time, quote_source, current_price, watch_low, watch_high,
            buy_trigger, take_profit, stop_loss, invalid_condition,
            expected_hold_days, risk_note, basis_json, news_score,
            data_sufficient, status, created_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", (
            recommendation_id, code, today(), now(), q.get('quote_time'),
            q.get('source'), px, watch_low, watch_high,
            '回踩观察区间下沿且不破止损时买入',
            tp, sl,
            '收盘仍未进入观察区间则当日失效；跌破止损立即失效',
            3, '模拟研究用途，非投资建议', json.dumps(basis, ensure_ascii=False),
            news_score, 1, 'active', now()))
        c.commit()
        rid = c.execute('SELECT last_insert_rowid()').fetchone()[0]
    finally:
        c.close()
    return dict(ok=True, reference_id=rid, code=code, current_price=px,
                watch_low=watch_low, watch_high=watch_high, take_profit=tp,
                stop_loss=sl, reference_time=now(),
                quote_time=q.get('quote_time'), basis=basis)


# ============================================================
# 模拟账户
# ============================================================
def get_account(name='main_sim'):
    c = db()
    try:
        r = c.execute('SELECT * FROM sim_accounts WHERE account_name=?',
                      (name,)).fetchone()
        return dict(r) if r else None
    finally:
        c.close()


def set_cash(new_cash, reason='manual', source='gui'):
    c = db()
    try:
        r = c.execute("SELECT account_id,cash FROM sim_accounts WHERE account_name='main_sim'").fetchone()
        old = r['cash']
        c.execute('UPDATE sim_accounts SET cash=?,updated_at=? WHERE account_id=?',
                  (new_cash, now(), r['account_id']))
        c.execute("""INSERT INTO sim_account_changes(
            account_id, field_name, old_value, new_value, reason,
            operator_source, changed_at) VALUES (?,?,?,?,?,?,?)""",
            (r['account_id'], 'cash', old, new_cash, reason, source, now()))
        c.commit()
        return dict(ok=True, old=old, new=new_cash)
    finally:
        c.close()


def buys_today(account_id=None):
    c = db()
    try:
        q = """SELECT COUNT(*) FROM sim_orders WHERE side='buy'
               AND trade_date=? AND status IN ('filled','pending')
               AND (? IS NULL OR account_id=?)"""
        return c.execute(q, (today(), account_id, account_id)).fetchone()[0]
    finally:
        c.close()


def get_positions(name='main_sim'):
    c = db()
    try:
        a = c.execute('SELECT account_id FROM sim_accounts WHERE account_name=?', (name,)).fetchone()
        if not a:
            return []
        rows = c.execute("""SELECT * FROM sim_positions
            WHERE account_id=? AND status='holding'""",
                         (a['account_id'],)).fetchall()
        return [dict(r) for r in rows]
    finally:
        c.close()


def try_buy(code, name, price, quantity, recommendation_id=None,
            rec_type=None, fill_reason='manual'):
    """模拟买入：校验资金/每日笔数/手数"""
    code6 = code[:6]
    lot = lot_size(code)
    if quantity % lot != 0:
        return dict(ok=False, error='数量必须是%d的整数倍' % lot)
    c = db()
    try:
        a = c.execute("SELECT * FROM sim_accounts WHERE account_name='main_sim'").fetchone()
        acct = a['account_id']
        n = c.execute("""SELECT COUNT(*) FROM sim_orders WHERE side='buy'
            AND trade_date=? AND account_id=? AND status IN ('filled','pending')""",
                      (today(), acct)).fetchone()[0]
        if n >= MAX_BUY_PER_DAY:
            return dict(ok=False, error='今日买入已达%d笔上限' % MAX_BUY_PER_DAY)
        amount = price * quantity
        fee = calc_buy_fee(amount)
        total = amount + fee
        if total > a['cash'] + 1e-9:
            return dict(ok=False, error='资金不足：需%.2f 可用%.2f' % (total, a['cash']))
        c.execute("""INSERT INTO sim_orders(account_id, recommendation_id,
            stock_code, side, trade_date, order_time, price, quantity,
            amount, fee, status, fill_time, fill_price, fill_reason, created_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", (
            acct, recommendation_id, code, 'buy', today(), now(), price,
            quantity, amount, fee, 'filled', now(), price, fill_reason, now()))
        oid = c.execute('SELECT last_insert_rowid()').fetchone()[0]
        c.execute("""INSERT INTO sim_trades(account_id, order_id, stock_code,
            stock_name, side, trade_date, trade_time, price, quantity,
            amount, fee, recommendation_id, recommendation_type, created_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", (
            acct, oid, code, name, 'buy', today(), now(), price, quantity,
            amount, fee, recommendation_id, rec_type, now()))
        c.execute("UPDATE sim_accounts SET cash=cash-?,updated_at=? WHERE account_id=?",
                  (total, now(), acct))
        c.execute("""INSERT INTO sim_positions(account_id, stock_code,
            stock_name, quantity, avail_quantity, cost_price, open_date,
            open_time, recommendation_id, recommendation_type, updated_at,
            status) VALUES (?,?,?,?,?,?,?,?,?,?,?,'holding')
            ON CONFLICT(account_id, stock_code, status) DO UPDATE SET
              quantity=quantity+excluded.quantity,
              avail_quantity=avail_quantity+excluded.avail_quantity,
              updated_at=excluded.updated_at""", (
            acct, code, name, quantity, 0, price, today(), now(),
            recommendation_id, rec_type, now()))
        c.commit()
        return dict(ok=True, order_id=oid, amount=amount, fee=fee,
                    total=total, cash_after=round(a['cash'] - total, 2))
    except Exception as e:
        c.rollback()
        return dict(ok=False, error=str(e)[:120])
    finally:
        c.close()


def account_summary(name='main_sim'):
    c = db()
    try:
        a = c.execute('SELECT * FROM sim_accounts WHERE account_name=?', (name,)).fetchone()
        if not a:
            return dict(ok=False, error='no_account')
        pos = [dict(r) for r in c.execute(
            "SELECT * FROM sim_positions WHERE account_id=? AND status='holding'",
            (a['account_id'],)).fetchall()]
        codes = [p['stock_code'] for p in pos]
        qs = get_quotes(codes) if codes else {}
        mkt = 0.0
        for p in pos:
            q = qs.get(p['stock_code'])
            px = q.get('price') if q and q.get('available') else None
            p['current_price'] = px
            p['market_value'] = round(px * p['quantity'], 2) if px else None
            p['pnl'] = (round((px - p['cost_price']) * p['quantity'], 2)
                        if px and p['cost_price'] else None)
            if p['market_value']:
                mkt += p['market_value']
        return dict(ok=True, account_id=a['account_id'],
                    initial_cash=a['initial_cash'], cash=round(a['cash'], 2),
                    market_value=round(mkt, 2),
                    total_asset=round(a['cash'] + mkt, 2),
                    realized_pnl=a['realized_pnl'], positions=pos,
                    quote_time=now())
    finally:
        c.close()


def type_performance(rec_type, start=None, end=None):
    """按类别统计（未成交不计入已实现收益）"""
    c = db()
    try:
        q = """SELECT COUNT(DISTINCT r.recommendation_id) n_rec,
                      COUNT(i.item_id) n_items
               FROM recommendations r
               LEFT JOIN recommendation_items i
                 ON i.recommendation_id=r.recommendation_id
               WHERE r.recommendation_type=?"""
        p = [rec_type]
        if start:
            q += ' AND r.recommendation_date>=?'
            p.append(start)
        if end:
            q += ' AND r.recommendation_date<=?'
            p.append(end)
        r1 = c.execute(q, p).fetchone()
        q2 = """SELECT COUNT(*) n_trades,
                       SUM(CASE WHEN (t.price*1.0)>0 THEN 1 ELSE 0 END) n
                FROM sim_trades t
                WHERE t.side='buy' AND t.recommendation_type=?"""
        r2 = c.execute(q2, [rec_type]).fetchone()
        return dict(type=rec_type, recommendations=r1['n_rec'],
                    items=r1['n_items'], simulated_buys=r2['n_trades'] or 0)
    finally:
        c.close()


if __name__ == '__main__':
    print('=== 行情测试 ===')
    q = get_quotes(['000001.SZ', '300353.SZ'])
    for k, v in q.items():
        print('  %s %s px=%s avail=%s stale=%s' % (
            k, v.get('name'), v.get('price'), v.get('available'),
            v.get('stale')))
    print('\n=== 新闻测试 ===')
    n = fetch_news('000001.SZ', 3)
    print('  available=%s count=%d error=%s' % (
        n['available'], n['count'], n['error']))
    print('\n=== DeepSeek 可用性 ===')
    print('  %s' % deepseek_available())
    print('\n=== 模拟账户 ===')
    print('  %s' % json.dumps(account_summary(), ensure_ascii=False,
                              indent=1, default=str))
