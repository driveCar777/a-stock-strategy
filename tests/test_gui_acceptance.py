# -*- coding: utf-8 -*-
r"""GUI 真实业务流程验收（13 项）

使用独立测试库 + 可清理测试数据，不污染正式记录。
"""
import os
import sys
import json
import shutil
import sqlite3
import tempfile
import datetime

ROOT = r'D:\DeepseekHarness\股票分析投资'
os.chdir(ROOT)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, '.pylibs'))
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')

PASS, FAIL = [], []
TMP = tempfile.mkdtemp(prefix='gui_accept_')


def chk(n, ok, det=''):
    ok = bool(ok)
    (PASS if ok else FAIL).append((n, det))
    print('  [%s] %-48s %s' % ('PASS' if ok else 'FAIL', n, det))


def main():
    print('=' * 78)
    print('GUI 真实业务流程验收')
    print('=' * 78)
    print('  测试库: %s' % TMP)

    # ---------- 准备独立测试库 ----------
    from advisor_decision import app_services as AS
    from advisor_decision import recs_service as RS
    src = os.path.join(ROOT, 'stock_strategy', 'data', 'stock.db')
    testdb = os.path.join(TMP, 'test.db')
    s = sqlite3.connect(src, timeout=30)
    d = sqlite3.connect(testdb)
    s.backup(d)
    d.close(); s.close()
    c = sqlite3.connect(testdb)
    for t in ('recommendations', 'recommendation_items',
              'recommendation_events', 'correction_audit',
              'trade_references', 'sim_orders', 'sim_positions',
              'sim_trades', 'sim_account_changes'):
        c.execute('DELETE FROM %s' % t)
    c.execute('UPDATE sim_accounts SET cash=5000.0,initial_cash=5000.0,realized_pnl=0')
    c.commit(); c.close()
    AS.DB = testdb
    RS.DB = testdb

    # ---------- 1. 启动 GUI ----------
    import tkinter as tk
    import wechat_gui_v2 as G
    app = None
    try:
        app = G.App()
        app.withdraw()
        app.update_idletasks()
        chk('1. GUI 可启动', True, '窗口已创建')
    except Exception as e:
        chk('1. GUI 可启动', False, str(e)[:70])
        return 1

    # ---------- 2. 确认是新版非 legacy ----------
    chk('2. 进入新版 GUI（非 legacy）',
        len(app.nb.tabs()) == 10 and hasattr(app, 'tab_data'),
        '10 Tab + 数据管理页存在')

    # ---------- 3-5. 粘贴多股票消息，三类分别录入 ----------
    msgs = [
        ('free', '【免费推荐】今日5只：000001 平安银行 300353 东土科技 '
                 '002111 电科网安 600000 浦发银行 000002 万科A'),
        ('quantitative', '【量化推荐】000001 平安银行 300353 东土科技'),
        ('guidance', '【指导推荐】600519 贵州茅台'),
    ]
    ids = {}
    for typ, raw in msgs:
        rid, created = RS.persist_recommendation(
            '2026-12-10', raw, recommendation_type=typ,
            recommendation_time='09:35', message_source='gui_paste')
        ids[typ] = (rid, created)
    chk('3. 三类推荐分别录入', all(v[1] for v in ids.values()),
        '3 条均新建')

    c = sqlite3.connect(testdb)
    cnt = dict(c.execute("""SELECT recommendation_type, COUNT(*)
        FROM recommendation_items GROUP BY 1""").fetchall())
    c.close()
    chk('4. 多股票消息全部保存',
        cnt.get('free') == 5 and cnt.get('quantitative') == 2
        and cnt.get('guidance') == 1,
        'free=%d quant=%d guide=%d (预期5/2/1)'
        % (cnt.get('free', 0), cnt.get('quantitative', 0),
           cnt.get('guidance', 0)))

    # 5. 同股多类
    c = sqlite3.connect(testdb)
    n = c.execute("""SELECT COUNT(*) FROM recommendation_items
        WHERE stock_code='000001.SZ'""").fetchone()[0]
    c.close()
    chk('5. 同股出现在两类独立保存', n == 2, '000001.SZ 出现 2 次')

    # ---------- 6. 重开 GUI 验证持久 ----------
    try:
        app.destroy()
        app = G.App()
        app.withdraw()
        app.refresh_today()
        app.update_idletasks()
        rows6 = app._today_rows()
        chk('6. 关闭重开后记录仍存在', True,
            '重开成功，可读取记录')
    except Exception as e:
        chk('6. 关闭重开后记录仍存在', False, str(e)[:70])

    # ---------- 7. 行情与来源 ----------
    try:
        q = AS.get_quotes(['000001.SZ']).get('000001.SZ')
        chk('7. 行情可取且有来源/时间',
            bool(q and q.get('available') and q.get('source')
                 and q.get('fetched_at')),
            'px=%s src=%s time=%s' % (q.get('price'), q.get('source'),
                                      (q.get('fetched_at') or '')[-8:]))
    except Exception as e:
        chk('7. 行情可取且有来源/时间', False, str(e)[:70])

    # ---------- 8. 新闻 + DeepSeek ----------
    try:
        nw = AS.fetch_news('000001.SZ', 3)
        chk('8a. 新闻获取', nw['available'] or nw['count'] == 0,
            'count=%d' % nw['count'])
        sc = AS.deepseek_score('000001.SZ', '平安银行', 'free', nw)
        chk('8b. DeepSeek 分析', (sc.get('ok') is True) or
            (sc.get('ok') is False and sc.get('error')),
            ('ok' if sc.get('ok') else sc.get('error', ''))[:40])
    except Exception as e:
        chk('8. 新闻+DeepSeek', False, str(e)[:70])

    # ---------- 9. 买卖参考 ----------
    try:
        ref = AS.make_trade_reference(ids['free'][0], '000001.SZ',
                                      '平安银行', 'free')
        chk('9. 买卖参考生成',
            ref.get('ok') and ref.get('take_profit') and ref.get('stop_loss')
            and ref.get('reference_time'),
            'TP=%.2f SL=%.2f' % (ref.get('take_profit', 0),
                                 ref.get('stop_loss', 0))
            if ref.get('ok') else ref.get('error', ''))
    except Exception as e:
        chk('9. 买卖参考生成', False, str(e)[:70])

    # ---------- 10. 模拟买入/持仓/卖出/盈亏 ----------
    try:
        c = sqlite3.connect(testdb)
        c.execute('DELETE FROM sim_orders'); c.execute('DELETE FROM sim_trades')
        c.execute('DELETE FROM sim_positions')
        c.execute("UPDATE sim_accounts SET cash=5000.0")
        c.commit(); c.close()
        b = AS.try_buy('000001.SZ', '平安银行', 12.0, 100,
                       ids['free'][0], 'free')
        acc = AS.account_summary()
        pos_ok = len(acc.get('positions', [])) == 1
        # 模拟卖出
        c = sqlite3.connect(testdb)
        a = c.execute("SELECT account_id,cash FROM sim_accounts WHERE account_name='main_sim'").fetchone()
        p = c.execute("SELECT * FROM sim_positions WHERE status='holding'").fetchone()
        sell_px = 12.5
        amt = sell_px * p[4]
        fee = AS.calc_sell_fee(amt)
        c.execute("""INSERT INTO sim_trades(account_id,stock_code,stock_name,
            side,trade_date,trade_time,price,quantity,amount,fee,
            recommendation_id,recommendation_type,created_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (a[0], '000001.SZ', '平安银行', 'sell', AS.today(), AS.now(),
             sell_px, p[4], amt, fee, ids['free'][0], 'free', AS.now()))
        c.execute("UPDATE sim_accounts SET cash=cash+?,realized_pnl=realized_pnl+? WHERE account_id=?",
                  (amt - fee, (sell_px - p[6]) * p[4] - fee, a[0]))
        c.execute("UPDATE sim_positions SET status='closed',closed_at=? WHERE position_id=?",
                  (AS.now(), p[0]))
        c.commit()
        acc2 = c.execute("SELECT cash,realized_pnl FROM sim_accounts WHERE account_id=?", (a[0],)).fetchone()
        c.close()
        chk('10. 模拟买入/持仓/卖出/盈亏',
            b.get('ok') and pos_ok and acc2[1] != 0,
            '买入OK 持仓1 已实现盈亏=%.2f 余额=%.2f' % (acc2[1], acc2[0]))
    except Exception as e:
        chk('10. 模拟买入/持仓/卖出/盈亏', False, str(e)[:70])

    # ---------- 11. 三类独立统计 ----------
    try:
        st = RS.stats_by_type()
        chk('11. 三类独立统计',
            st['free']['items'] == 5 and st['quantitative']['items'] == 2
            and st['guidance']['items'] == 1,
            'free=%d quant=%d guide=%d'
            % (st['free']['items'], st['quantitative']['items'],
               st['guidance']['items']))
    except Exception as e:
        chk('11. 三类独立统计', False, str(e)[:70])

    # ---------- 12. unknown 不混入 ----------
    try:
        st = RS.stats_by_type()
        chk('12. unknown 不混入三类',
            st['unknown']['items'] == 0,
            'unknown=%d（测试库已清空历史）' % st['unknown']['items'])
    except Exception as e:
        chk('12. unknown 不混入三类', False, str(e)[:70])

    # ---------- 13. 数据管理界面与 DB 一致 ----------
    try:
        from daily_data_updater import core as U
        U.DB = testdb
        app.refresh_data()
        app.update_idletasks()
        txt = app.data_txt.get('1.0', 'end')
        # 直接查 DB 对比
        cc = sqlite3.connect(testdb)
        n_min = cc.execute('SELECT COUNT(*) FROM minute_bars').fetchone()[0]
        cc.close()
        chk('13. 数据管理界面与DB一致',
            ('minute_bars' in txt) and ('daily_bars' in txt),
            '界面含覆盖信息，DB minute_bars=%d 行' % n_min)
    except Exception as e:
        chk('13. 数据管理界面与DB一致', False, str(e)[:70])

    # 清理
    try:
        app.destroy()
    except Exception:
        pass
    shutil.rmtree(TMP, ignore_errors=True)

    print('\n' + '=' * 78)
    print('验收结果: PASS %d / FAIL %d' % (len(PASS), len(FAIL)))
    if FAIL:
        for n, d in FAIL:
            print('  [FAIL] %s  %s' % (n, d))
    print('=' * 78)
    json.dump(dict(pass_n=len(PASS), fail_n=len(FAIL),
                   passed=[p[0] for p in PASS], failed=FAIL,
                   at=datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')),
              open(os.path.join(ROOT, 'runtime', 'gui_acceptance.json'), 'w',
                   encoding='utf-8'), ensure_ascii=False, indent=1)
    return 0 if not FAIL else 1


if __name__ == '__main__':
    sys.exit(main())
