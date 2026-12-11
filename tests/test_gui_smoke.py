# -*- coding: utf-8 -*-
r"""GUI 冒烟测试：实例化全部 10 个 Tab 并调用刷新，然后销毁"""
import os
import sys
import traceback

ROOT = r'D:\DeepseekHarness\股票分析投资'
os.chdir(ROOT)
sys.path.insert(0, ROOT)

PASS, FAIL = [], []


def chk(name, ok, det=''):
    ok = bool(ok)
    (PASS if ok else FAIL).append((name, det))
    print('  [%s] %-44s %s' % ('PASS' if ok else 'FAIL', name, det))


def main():
    print('=' * 78)
    print('GUI 冒烟测试')
    print('=' * 78)
    try:
        import tkinter as tk
    except Exception as e:
        print('  ❌ tkinter 不可用: %s' % e)
        return 1

    # 先修 tk.font 引用
    import wechat_gui_v2 as G

    try:
        app = G.App()
    except Exception as e:
        print('  ❌ 实例化失败: %s' % e)
        traceback.print_exc()
        return 1

    app.withdraw()   # 隐藏窗口，避免干扰
    app.update_idletasks()

    chk('App 实例化', True, '窗口已创建')
    chk('10 个 Tab', len(app.nb.tabs()) == 10, '%d 个' % len(app.nb.tabs()))

    tabs = [app.nb.tab(t, 'text') for t in app.nb.tabs()]
    print('  Tab: %s' % ', '.join(tabs))
    chk('Tab 名称正确', tabs == ['总览', '今日推荐', '免费推荐', '量化推荐',
                                 '指导推荐', '新闻与评分', '买卖参考',
                                 '模拟账户', '历史表现', '数据管理'],
        'ok')

    # 各刷新函数
    for name, fn in [
        ('refresh_overview', app.refresh_overview),
        ('refresh_today', app.refresh_today),
        ('refresh_type(free)', lambda: app.refresh_type('free')),
        ('refresh_type(quantitative)', lambda: app.refresh_type('quantitative')),
        ('refresh_type(guidance)', lambda: app.refresh_type('guidance')),
        ('refresh_ref', app.refresh_ref),
        ('refresh_sim', app.refresh_sim),
        ('refresh_hist', app.refresh_hist),
        ('refresh_data', app.refresh_data),
    ]:
        try:
            fn()
            app.update_idletasks()
            chk(name, True, app.status.get()[:50])
        except Exception as e:
            chk(name, False, str(e)[:60])

    # 录入窗口
    try:
        app.open_entry()
        app.update_idletasks()
        tops = [w for w in app.winfo_children() if isinstance(w, tk.Toplevel)]
        chk('录入推荐窗口可打开', len(tops) >= 1, '%d 个' % len(tops))
        for w in tops:
            w.destroy()
    except Exception as e:
        chk('录入推荐窗口可打开', False, str(e)[:60])

    # 分类统计
    try:
        from advisor_decision import recs_service as RS
        s = RS.stats_by_type()
        chk('按类别统计可用', True,
            'unknown批次=%d' % s['unknown']['recommendations'])
    except Exception as e:
        chk('按类别统计可用', False, str(e)[:60])

    # 行情
    try:
        from advisor_decision import app_services as AS
        q = AS.get_quotes(['000001.SZ']).get('000001.SZ')
        chk('实时行情可取', bool(q and q.get('available')),
            'px=%s' % (q.get('price') if q else None))
    except Exception as e:
        chk('实时行情可取', False, str(e)[:60])

    # 数据管理
    try:
        from daily_data_updater import core as upd
        cov = upd.db_coverage()
        chk('数据覆盖检查可用', 'daily_bars' in cov, 'ok')
    except Exception as e:
        chk('数据覆盖检查可用', False, str(e)[:60])

    try:
        app.destroy()
        chk('App 正常销毁', True, 'ok')
    except Exception as e:
        chk('App 正常销毁', False, str(e)[:60])

    nf = len(FAIL)
    print('\n  GUI 冒烟: PASS %d / FAIL %d' % (len(PASS), nf))
    return 0 if nf == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
