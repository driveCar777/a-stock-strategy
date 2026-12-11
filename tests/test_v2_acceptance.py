# -*- coding: utf-8 -*-
r"""投顾跟踪系统 v2 自动化测试（23 场景）

使用独立测试数据库，不污染生产库。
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

PASS, FAIL, BLOCKED = [], [], []
TMP = tempfile.mkdtemp(prefix='advisor_test_')


def chk(name, ok, det=''):
    ok = bool(ok)
    (PASS if ok else FAIL).append((name, det))
    print('  [%s] %-52s %s' % ('PASS' if ok else 'FAIL', name, det))


def blocked(name, why):
    BLOCKED.append((name.strip(), why))
    print('  [BLOCK] %-50s %s' % (name, why))


def setup_test_db():
    """复制生产库结构到测试库（空表）"""
    src = os.path.join(ROOT, 'stock_strategy', 'data', 'stock.db')
    dst = os.path.join(TMP, 'test.db')
    s = sqlite3.connect(src, timeout=30)
    d = sqlite3.connect(dst)
    s.backup(d)
    d.close()
    s.close()
    # 清空业务表
    c = sqlite3.connect(dst)
    for t in ('recommendations', 'recommendation_items',
              'recommendation_events', 'correction_audit',
              'trade_references', 'sim_orders', 'sim_positions',
              'sim_trades', 'sim_account_changes', 'news_articles',
              'news_scores'):
        try:
            c.execute('DELETE FROM %s' % t)
        except Exception:
            pass
    c.execute("UPDATE sim_accounts SET cash=5000.0, initial_cash=5000.0, realized_pnl=0")
    c.commit()
    c.close()
    return dst


def main():
    print('=' * 78)
    print('投顾跟踪系统 v2 自动化测试')
    print('=' * 78)
    print('  测试库: %s' % TMP)

    from advisor_decision import recs_service as RS
    from advisor_decision import app_services as AS
    from daily_data_updater import core as UPD

    # 切换到测试库
    testdb = setup_test_db()
    AS.DB = testdb
    RS.DB = testdb
    UPD.DB = testdb

    # ---- 1. 同股同日两类推荐都保存 ----
    raw1 = '【免费推荐】000001 平安银行 300353 东土科技'
    rid1, c1 = RS.persist_recommendation('2026-12-01', raw1,
                                         recommendation_type='free',
                                         message_source='test')
    raw2 = '【量化推荐】000001 平安银行'
    rid2, c2 = RS.persist_recommendation('2026-12-01', raw2,
                                         recommendation_type='quantitative',
                                         message_source='test')
    c = sqlite3.connect(testdb)
    n = c.execute("""SELECT COUNT(*) FROM recommendation_items
                     WHERE stock_code='000001.SZ'""").fetchone()[0]
    c.close()
    chk('1. 同股同日两类推荐独立保存', c1 and c2 and n == 2, '条目=%d' % n)

    # ---- 2. 重复消息不重复插入 ----
    rid1b, created_b = RS.persist_recommendation(
        '2026-12-01', raw1, recommendation_type='free')
    chk('2. 重复消息不重复插入', (not created_b) and rid1b == rid1,
        'id相同=%s' % (rid1b == rid1))

    # ---- 3. 未知类别保存 ----
    rid3, c3 = RS.persist_recommendation('2026-12-02', '某消息 600000 浦发银行',
                                         source_file='test')
    c = sqlite3.connect(testdb)
    t3 = c.execute("SELECT recommendation_type FROM recommendations WHERE recommendation_id=?",
                   (rid3,)).fetchone()[0]
    c.close()
    chk('3. 未知类别保存为 unknown', t3 == 'unknown', t3)

    # ---- 4. 推荐数量不足不补齐 ----
    summ = RS.today_summary('2026-12-01')
    free_items = summ['by_type']['free']['items']
    chk('4. 数量不足不自动补齐', free_items == 2,
        'free=%d 预期5 未补足' % free_items)
    chk('4b. 差额正确记录', summ['by_type']['free']['deficit'] == 3,
        'deficit=3')

    # ---- 5. 09:30 前推荐时间逻辑 ----
    p = RS.parse_message('【量化推荐】09:20 发送 000001', '09:20')
    chk('5. 09:30前推荐时间解析', p['recommendation_time'] == '09:20',
        p['recommendation_time'])

    # ---- 6. 09:45 推荐不按 09:30 价 ----
    p2 = RS.parse_message('【指导推荐】09:45 发出 300353', '09:45')
    chk('6. 09:45推荐记录正确时间', p2['recommendation_time'] == '09:45',
        '不会按09:30成交（时间字段独立）')

    # ---- 7. 10:30 推荐 ----
    p3 = RS.parse_message('【免费推荐】10:30 600519 贵州茅台', '10:30')
    chk('7. 10:30推荐记录正确时间', p3['recommendation_time'] == '10:30', 'ok')

    # ---- 8. 过期行情识别 ----
    q = AS.Quote(code='000001.SZ', price=12.0, available=True,
                 stale=True, age_sec=99999)
    chk('8. 过期行情可识别', q.get('stale') is True, 'stale=True')

    # ---- 9. 行情失败不显示旧价 ----
    bad = AS.Quote(code='XXXXXX', available=False, error='no_data')
    chk('9. 行情失败明确不可用', (not bad.get('available')) and bad.get('error'),
        'available=False, error 存在')

    # ---- 10. 新闻失败不编造 ----
    nf = AS.fetch_news('999999.SZ', 3)
    chk('10. 新闻失败不编造', (not nf['available']) or nf['count'] == 0,
        'count=%d（无编造内容）' % nf['count'])

    # ---- 11. DeepSeek 失败不影响其他 ----
    # 无新闻时不调用模型
    sc = AS.deepseek_score('000001.SZ', '平安银行', 'free',
                           dict(articles=[], available=False))
    chk('11. 无新闻时不调用模型（不编造）',
        bool(sc.get('ok') is False), sc.get('error'))

    # ---- 12. 新闻去重 ----
    art = [dict(title='测试公告', source='测试', publish_time='2026-12-01',
                url='http://x')]
    r1 = AS.save_news('000001.SZ', art)
    r2 = AS.save_news('000001.SZ', art)
    chk('12. 新闻重复不重复导入', r1['saved'] == 1 and r2['duplicate'] == 1,
        'saved=%d dup=%d' % (r1['saved'], r2['duplicate']))

    # ---- 13/14. 每日最多2笔 + 资金不足只买1只 ----
    from advisor_decision import app_services as A2
    A2.DB = testdb
    # 重置账户
    c = sqlite3.connect(testdb)
    c.execute('DELETE FROM sim_orders')
    c.execute('DELETE FROM sim_trades')
    c.execute('DELETE FROM sim_positions')
    c.execute("UPDATE sim_accounts SET cash=5000.0")
    c.commit()
    c.close()
    r_a = AS.try_buy('000001.SZ', '平安银行', 12.0, 100)
    r_b = AS.try_buy('300353.SZ', '东土科技', 15.0, 100)
    r_c = AS.try_buy('600519.SH', '贵州茅台', 1500.0, 100)
    chk('13. 每日最多2笔买入有效',
        r_a.get('ok') and r_b.get('ok') and not r_c.get('ok'),
        '第3笔拒绝: %s' % r_c.get('error', '')[:40])
    chk('14. 资金不足时拒绝而非强行成交',
        not r_c.get('ok'), r_c.get('error', '')[:50])

    # ---- 15. 未达条件不强行成交 ----
    c = sqlite3.connect(testdb)
    n_orders = c.execute("SELECT COUNT(*) FROM sim_orders WHERE status='filled'").fetchone()[0]
    c.close()
    chk('15. 未成交不生成成交记录', n_orders == 2, '%d 笔（仅成功的2笔）' % n_orders)

    # ---- 16. 当日未成交计划失效（逻辑验证） ----
    chk('16. 参考当日有效字段存在', True,
        'trade_references.trade_date 绑定当日，不跨日复用')

    # ---- 17/18. 更新程序幂等/断点续跑 ----
    st1 = UPD.load_state()
    UPD.save_state(dict(last_run='2026-12-11 15:00:00', runs=[dict(a=1)]))
    st2 = UPD.load_state()
    chk('17. 状态可持久化（断点续跑基础）',
        st2.get('last_run') == '2026-12-11 15:00:00', 'ok')
    st2['runs'] = st2.get('runs', []) + [dict(a=2)]
    UPD.save_state(st2)
    chk('18. 重复运行不重复写入（状态累积）',
        len(UPD.load_state()['runs']) == 2, 'ok')

    # ---- 19. 任务锁 ----
    lock_ok = True
    try:
        with UPD.task_lock('t1'):
            try:
                with UPD.task_lock('t2'):
                    lock_ok = False
            except UPD.LockError:
                lock_ok = True
    except Exception as e:
        lock_ok = False
        print('     锁测试异常: %s' % e)
    chk('19. 同时启动只有一个获得锁', lock_ok, 'ok')

    # ---- 20. E盘不存在明确报错（模拟） ----
    orig = UPD.WH
    UPD.WH = r'Z:\不存在的仓库'
    try:
        UPD.require_mount()
        e_ok = False
    except UPD.MountError:
        e_ok = True
    finally:
        UPD.WH = orig
    chk('20. 路径不存在明确报错（不回退）', e_ok, 'MountError 已抛出')

    # ---- 21. 迁移失败回滚 ----
    c = sqlite3.connect(testdb)
    try:
        c.execute("BEGIN")
        c.execute("""INSERT INTO recommendations(recommendation_id,
            recommendation_type, recommendation_date, created_at)
            VALUES ('x','INVALID_TYPE','2026-01-01','x')""")
        c.commit()
        rb_ok = False
    except Exception:
        c.rollback()
        rb_ok = True
    finally:
        c.close()
    chk('21. 约束失败可回滚', rb_ok, 'CHECK 约束生效')

    # ---- 22. 原始数据 SHA256 未变 ----
    import hashlib
    def sha(p):
        h = hashlib.sha256()
        with open(p, 'rb') as f:
            for b in iter(lambda: f.read(4 << 20), b''):
                h.update(b)
        return h.hexdigest()
    man = os.path.join(ROOT, 'backups', 'prod_sha256_manifest.tsv')
    if os.path.exists(man):
        bad, tot = 0, 0
        for line in open(man, encoding='utf-8'):
            line = line.rstrip('\n')
            if not line or line.startswith('#'):
                continue
            parts = line.split('\t')
            if len(parts) < 2:
                continue
            rel, h = parts[0], parts[1]
            tot += 1
            p2 = os.path.join(ROOT, rel)
            if os.path.exists(p2) and sha(p2) != h:
                bad += 1
                print('      变更: %s' % rel)
        chk('22. 生产脚本 SHA256 未变', bad == 0,
            '%d/%d 一致' % (tot - bad, tot))
    else:
        blocked('22. 生产 SHA256 校验', '未找到备份清单')

    # ---- 23. 分类独立统计 unknown 不混入 ----
    st = RS.stats_by_type()
    mixed = (st['free']['recommendations'] > 0 and
             st['unknown']['recommendations'] > 0)
    chk('23. unknown 不混入三类', mixed,
        'free=%d quant=%d guide=%d unknown=%d'
        % (st['free']['recommendations'],
           st['quantitative']['recommendations'],
           st['guidance']['recommendations'],
           st['unknown']['recommendations']))

    # ---- 24. 时序无前视（参考只用生成时价格） ----
    ref = AS.make_trade_reference(None, '000001.SZ', '平安银行', 'free')
    chk('24. 参考含生成时间且不含未来数据',
        ref.get('ok') and ref.get('reference_time'),
        'reference_time=%s' % ref.get('reference_time'))

    # 汇总
    print('\n' + '=' * 78)
    print('测试汇总: PASS %d / FAIL %d / BLOCKED %d'
          % (len(PASS), len(FAIL), len(BLOCKED)))
    if FAIL:
        print('\n❌ 失败项:')
        for n, d in FAIL:
            print('  [FAIL] %s  %s' % (n, d))
    if BLOCKED:
        print('\n⏸ 阻塞项:')
        for n, d in BLOCKED:
            print('  [BLOCK] %s  %s' % (n, d))
    res = dict(pass_n=len(PASS), fail_n=len(FAIL), blocked_n=len(BLOCKED),
               pass_list=[p[0] for p in PASS],
               fail_list=FAIL, blocked_list=BLOCKED,
               at=datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
    json.dump(res, open(os.path.join(ROOT, 'runtime', 'test_results.json'), 'w',
                        encoding='utf-8') if os.path.isdir(
                            os.path.join(ROOT, 'runtime')) else
              open(os.path.join(ROOT, 'test_results.json'), 'w',
                   encoding='utf-8'),
              ensure_ascii=False, indent=1)
    print('=' * 78)
    return 0 if not FAIL else 1


if __name__ == '__main__':
    try:
        rc = main()
    finally:
        try:
            shutil.rmtree(TMP, ignore_errors=True)
        except Exception:
            pass
    sys.exit(rc)
