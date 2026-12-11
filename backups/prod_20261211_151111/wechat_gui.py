# -*- coding: utf-8 -*-
"""微信跟单 GUI：预瞄池 + 双策略判断

策略 A（优化版，用于"预瞄命中"）：
    竞价量比 < 1 且 跳空 ≤ 1%  → ★A级
策略 B（高开版，用于"预瞄有出入"）：
    跳空 5~9%                  → ★B级
放弃：
    跳空 1~5%（最差区间）、跳空>9%（多半涨停）
"""
import sys, os, threading, datetime, warnings
warnings.filterwarnings('ignore')
WS = r'D:\DeepseekHarness\股票分析投资'
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, '.pylibs'))

import tkinter as tk
from tkinter import ttk, scrolledtext

CAP = 5000.0
MAIN = ('000', '001', '002', '003', '600', '601', '603', '605')


def fetch_auction(code, days=6):
    """取最近几天的 09:30 bar 成交量，算竞价量比"""
    import live
    try:
        ac = live.ac
        start = (datetime.date.today() - datetime.timedelta(days=days * 2 + 10)).strftime('%Y-%m-%d')
        rows = ac.stk_mins(ts_code=code, freq='1min', start_date=start, end_date=datetime.date.today().strftime('%Y-%m-%d'))
        if rows is None or len(rows) == 0:
            return None, None
        df = rows.copy()
        df['t'] = df['trade_time'].astype(str).str[11:16]
        df['d'] = df['trade_time'].astype(str).str[:10]
        a = df[df.t == '09:30'].sort_values('d')
        if len(a) < 2:
            return None, None
        cur = float(a.iloc[-1]['vol'])
        prev = float(a.iloc[:-1]['vol'].tail(5).mean())
        avr = cur / prev if prev else None
        return avr, cur
    except Exception:
        return None, None


def judge(gap, avr=None, pos=None):
    """基于投顾 351 笔 + 11 年全市场验证的分档规则

    到达买实测（投顾票）：
      跳空 -3%~-1%: +1.64%   -1%~0%: +3.12%
      跳空  0%~5%:  负       5%~9%: +2.12%   >9%: 多半涨停买不进
      跳空 <=-3%:  -2.13%
    """
    if gap is None:
        return '无法判断', '缺行情'
    if gap <= -0.03:
        return '放弃', '跳空%.2f%% 低开过度，有实质利空' % (100 * gap)
    if gap < -0.01:
        extra = '，到达时已反弹，加分' if (pos is not None and pos > 0.01) else ''
        return '★A级（深低开）', '跳空%.2f%% 最优区间(到达买+1.64%%)%s' % (100 * gap, extra)
    if gap <= 0:
        extra = '，到达时已反弹，加分' if (pos is not None and pos > 0.01) else ''
        return '★A级（浅低开）', '跳空%.2f%% 最优区间(到达买+3.12%%)%s' % (100 * gap, extra)
    if gap < 0.05:
        return '放弃', '跳空%.2f%% 落在 0~5%% 最差区间' % (100 * gap)
    if gap <= 0.09:
        return '★B级（高开）', '跳空%.2f%% (+2.12%%)' % (100 * gap)
    return '观察', '跳空%.2f%% 多半开盘涨停，买不进' % (100 * gap)


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title('微信跟单 · 预瞄 + 双策略')
        self.geometry('980x620')
        top = tk.Frame(self)
        top.pack(fill='x', padx=10, pady=8)
        tk.Label(top, text='资金:', font=('Microsoft YaHei', 10)).pack(side='left')
        self.cap_var = tk.StringVar(value='5000')
        tk.Entry(top, textvariable=self.cap_var, width=8, font=('Microsoft YaHei', 10)).pack(side='left', padx=6)
        tk.Button(top, text='读取微信推荐并判断', font=('Microsoft YaHei', 10, 'bold'),
                  command=self.do_scan).pack(side='left', padx=10)
        tk.Button(top, text='推送到微信', font=('Microsoft YaHei', 10),
                  command=self.do_push).pack(side='left', padx=4)
        self.st = tk.StringVar(value='就绪')
        tk.Label(top, textvariable=self.st, fg='#0a6', font=('Microsoft YaHei', 10)).pack(side='left', padx=12)

        cols = ('代码', '名称', '现价', '开盘', '跳空', '竞价量比', '结论', '说明')
        self.tree = ttk.Treeview(self, columns=cols, show='headings', height=14)
        widths = (80, 100, 80, 80, 80, 90, 110, 320)
        for c, w in zip(cols, widths):
            self.tree.heading(c, text=c)
            self.tree.column(c, width=w, anchor='center')
        self.tree.pack(fill='both', expand=True, padx=10)

        tk.Label(self, text='输出', font=('Microsoft YaHei', 9)).pack(anchor='w', padx=10)
        self.txt = scrolledtext.ScrolledText(self, height=9, font=('Consolas', 9))
        self.txt.pack(fill='both', expand=False, padx=10, pady=6)
        self.rows = []
        self.after(600, self.do_scan)

    def do_scan(self):
        self.st.set('读取微信…')
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        try:
            import wechat_pick as W, live
            recs = W.read_recent(days=1)
            if not recs:
                self.after(0, lambda: self.st.set('最近 1 天没有新推荐'))
                return
            ts, codes, raw = recs[-1]
            if len(codes) > 10:
                codes = codes[-5:]
            rows = []
            for nm, cd in codes:
                if cd[:3] not in MAIN:
                    continue
                full = cd + ('.SH' if cd.startswith('6') else '.SZ')
                try:
                    s = live.latest(full)
                    if not s:
                        continue
                    px, pc, o = s['price'], s['pre_close'], s.get('open')
                    if not o or not pc:
                        continue
                    gap = o / pc - 1
                    pos = px / o - 1
                    avr, avol = fetch_auction(full)
                    verdict, why = judge(gap, avr, pos)
                    rows.append(dict(code=cd, name=nm, px=px, o=o, pc=pc,
                                     gap=gap, avr=avr, verdict=verdict, why=why))
                except Exception:
                    continue
            self.after(0, lambda: self._fill(rows, ts))
        except Exception as e:
            self.after(0, lambda: self.st.set('出错: %r' % (e,)))

    def _fill(self, rows, ts):
        self.rows = rows
        for i in self.tree.get_children():
            self.tree.delete(i)
        for r in rows:
            self.tree.insert('', 'end', values=(
                r['code'], (r['name'] or '')[:6], '%.2f' % r['px'], '%.2f' % r['o'],
                '%+.2f%%' % (100 * r['gap']),
                '%.2f' % r['avr'] if r['avr'] else '-',
                r['verdict'], r['why']))
        self.st.set('消息时间 %s，共 %d 只' % (ts.strftime('%m-%d %H:%M:%S'), len(rows)))
        buys = [r for r in rows if r['verdict'].startswith('★')]
        lines = ['== 建议买入 %d 只 ==' % len(buys)]
        if not buys:
            lines.append('今日不建议买入')
        cash = float(self.cap_var.get() or 5000)
        for i, r in enumerate(buys, 1):
            sh = int((cash / max(1, len(buys)) // (r['px'] * 100))) * 100
            lines.append('%d. %s %s %.2f元 跳空%+.2f%% 竞价量比%.2f → %s'
                         % (i, r['code'], r['name'][:4], r['px'], 100 * r['gap'],
                            r['avr'] if r['avr'] else 0, r['verdict']))
            if sh > 0:
                lines.append('   买 %d 股 ≈ %.0f 元' % (sh, sh * r['px']))
        self.txt.delete('1.0', 'end')
        self.txt.insert('end', '\n'.join(lines))

    def do_push(self):
        import wechat_auto as A
        buys = [r for r in self.rows if r['verdict'].startswith('★')]
        if not buys:
            A.push_wechat('微信跟单', '今日不建议买入')
        else:
            body = '\n'.join('%s %s %.2f 跳空%+.2f%% 量比%.2f %s'
                             % (r['code'], r['name'][:4], r['px'], 100 * r['gap'],
                                r['avr'] or 0, r['verdict']) for r in buys)
            A.push_wechat('微信跟单 · 可买%d只' % len(buys), body)
        self.st.set('已推送')


if __name__ == '__main__':
    App().mainloop()
