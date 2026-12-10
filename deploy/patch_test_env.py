# -*- coding: utf-8 -*-
"""给测试环境接入新消息逻辑（ADVISOR_MODE 切换）

只修改测试目录的副本，不动生产文件。
修改内容：
  wechat_gui.py  : _run() 增加新逻辑分支 + 失败可见
  wechat_auto.py : scan_once() 增加新逻辑分支
"""
import os
import sys
import shutil

TEST = r'D:\DeepseekHarness\股票分析投资_test\v20261210_phase1b'

# ---------- 1. wechat_gui.py 新逻辑 ----------
GUI_PATCH = '''

# ================= 阶段1 新逻辑（ADVISOR_MODE=test 时启用）=================
def _new_mode_enabled():
    return os.environ.get('ADVISOR_MODE', 'prod').lower() == 'test'


def _scan_new_mode(self):
    """新逻辑：多消息聚合 + 分类 + 落库 + 失败可见"""
    self.st.set('读取微信（新逻辑）…')
    threading.Thread(target=self._run_new, daemon=True).start()


def _run_new(self):
    try:
        from advisor_decision import daily_recs as D
        from advisor_decision.db import Db
        from advisor_decision import config as C

        db = Db()
        r = D.get_today(db=db)
        db.close()

        rows = []
        for s in r['tradable_stocks']:
            rows.append(dict(code=s['code'], name=s['name'], px=None, o=None,
                             pc=None, gap=None, avr=None,
                             verdict='待行情', why='消息 %s' % s['msg_time']))

        # 行情（失败可见）
        import live
        for row in rows:
            full = row['code'] + ('.SH' if row['code'].startswith('6') else '.SZ')
            try:
                q = live.latest(full)
                if not q:
                    row['verdict'] = '行情不可用'
                    row['why'] = 'live.latest 返回空'
                    continue
                row['px'] = q.get('price')
                row['o'] = q.get('open')
                row['pc'] = q.get('pre_close')
                if row['o'] and row['pc']:
                    row['gap'] = row['o'] / row['pc'] - 1
                    row['verdict'], row['why'] = judge(row['gap'], None,
                                                       (row['px'] / row['o'] - 1) if row['px'] and row['o'] else None)
            except Exception as e:
                row['verdict'] = '行情异常'
                row['why'] = repr(e)[:50]

        self.after(0, lambda: self._fill_new(rows, r))
    except Exception as e:
        import traceback
        msg = '新逻辑异常: %r' % (e,)
        self.after(0, lambda: self.st.set(msg))
        try:
            from advisor_decision.recorder import Recorder
            Recorder().log_error('gui', 'scan_new', None, 'exception', str(e), traceback.format_exc())
        except Exception:
            pass


def _fill_new(self, rows, r):
    self.rows = rows
    for i in self.tree.get_children():
        self.tree.delete(i)
    for x in rows:
        self.tree.insert('', 'end', values=(
            x['code'], (x['name'] or '')[:6],
            '%.2f' % x['px'] if x['px'] else '-',
            '%.2f' % x['o'] if x['o'] else '-',
            '%+.2f%%' % (100 * x['gap']) if x['gap'] is not None else '-',
            '%.2f' % x['avr'] if x['avr'] else '-',
            x['verdict'], x['why']))

    lines = ['== 投顾推荐汇总 %s ==' % r['date']]
    lines.append('消息 %d 条 分类 %s' % (r['total_messages'], r['classification']))
    lines.append('可交易推荐 %d 只' % len(r['tradable_stocks']))
    if r['needs_review']:
        lines.append('待人工确认 %d 条:' % len(r['needs_review']))
        for x in r['needs_review']:
            lines.append('  %s %s %s' % (x['msg_time'], x['msg_type'], ','.join(x['codes'])))
    if r['failed']:
        lines.append('失败 %d 项（非静默）:' % len(r['failed']))
        for f in r['failed']:
            lines.append('  [%s] %s' % (f['stage'], f['error'][:100]))
    self.txt.delete('1.0', 'end')
    self.txt.insert('end', '\\n'.join(lines))
    self.st.set('新逻辑完成：%d 消息 / %d 可交易' % (r['total_messages'], len(r['tradable_stocks'])))


def _install_new_mode():
    App._scan_new_mode = _scan_new_mode
    App._run_new = _run_new
    App._fill_new = _fill_new
    _orig_do_scan = App.do_scan

    def do_scan(self):
        if _new_mode_enabled():
            _scan_new_mode(self)
        else:
            _orig_do_scan(self)
    App.do_scan = do_scan
'''

# ---------- 2. wechat_auto.py 新逻辑 ----------
AUTO_PATCH = '''

# ================= 阶段1 新逻辑（ADVISOR_MODE=test 时启用）=================
def _new_mode_enabled():
    return os.environ.get('ADVISOR_MODE', 'prod').lower() == 'test'


def scan_once_new():
    """新逻辑：多消息聚合 + 分类，返回 (picks, ts, summary)"""
    from advisor_decision import daily_recs as D
    from advisor_decision.db import Db
    import live

    db = Db()
    r = D.get_today(db=db)
    db.close()

    if not r['tradable_stocks']:
        return None, None, r

    picks = []
    for s in r['tradable_stocks']:
        try:
            q = live.latest(s['full_code'])
            if not q:
                continue
            px, pc, o = q.get('price'), q.get('pre_close'), q.get('open')
            if not o or not pc:
                continue
            gap = o / pc - 1
            pos = px / o - 1
            verdict, why = judge(gap, None, pos)
            picks.append(dict(code=s['code'], name=s['name'], px=px, open=o, pc=pc,
                              gap=gap, pos=pos, verdict=verdict, why=why))
        except Exception:
            continue
    return picks, None, r
'''

# ---------- 应用 ----------
def patch_gui():
    p = os.path.join(TEST, 'wechat_gui.py')
    src = open(p, encoding='utf-8').read()
    if '_install_new_mode' in src:
        print('  GUI 已打过补丁，跳过')
        return
    # 在 if __name__ 之前插入
    marker = "\nif __name__ == '__main__':"
    if marker not in src:
        print('  ❌ GUI 结构异常，找不到入口')
        return
    src = src.replace(marker, GUI_PATCH + '\n\n_install_new_mode()\n' + marker)
    open(p, 'w', encoding='utf-8').write(src)
    print('  ✓ wechat_gui.py 已接入新逻辑')


def patch_auto():
    p = os.path.join(TEST, 'wechat_auto.py')
    src = open(p, encoding='utf-8').read()
    if 'scan_once_new' in src:
        print('  守护 已打过补丁，跳过')
        return
    marker = "\nif __name__ == '__main__':"
    if marker not in src:
        print('  ❌ 守护结构异常')
        return
    src = src.replace(marker, AUTO_PATCH + '\n' + marker)
    # 修改 run() 中的调用
    src = src.replace(
        'picks, ts = scan_once()\n            if picks:',
        'if _new_mode_enabled():\n                picks, ts, _r = scan_once_new()\n                if not picks and _r and _r.get("tradable_stocks") is not None:\n                    log("新逻辑：可交易推荐 0 只")\n            else:\n                picks, ts = scan_once()\n            if picks:')
    open(p, 'w', encoding='utf-8').write(src)
    print('  ✓ wechat_auto.py 已接入新逻辑')


if __name__ == '__main__':
    print('=' * 60)
    print('给测试环境接入新逻辑: %s' % TEST)
    print('=' * 60)
    if not os.path.isdir(TEST):
        print('❌ 测试环境不存在')
        sys.exit(1)
    patch_gui()
    patch_auto()
    print('\n完成')
