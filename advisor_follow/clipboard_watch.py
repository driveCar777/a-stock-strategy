# -*- coding: utf-8 -*-
"""剪贴板监听：在微信里复制投顾消息，自动分析

用法：python clipboard_watch.py
      双击桌面的「盯盘助手」也可以
工作方式：
  1. 每 0.6 秒读一次剪贴板
  2. 内容变化且包含 2 个以上 6 位股票代码 → 判定为投顾消息
  3. 自动调用 pick_today 的分析逻辑，弹窗显示结果
不读取微信的任何数据，只用你主动复制的那段文字。
"""
import sys, os, re, time, threading, warnings
warnings.filterwarnings('ignore')
WS = r'D:\DeepseekHarness\股票分析投资'
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, '.pylibs'))

import tkinter as tk
from tkinter import scrolledtext, messagebox

CAP = 20000.0
CODES_RE = re.compile(r'(?<!\d)(\d{6})(?!\d)')
VALID = ('00', '30', '60', '68', '83', '87', '43')
MAIN = ('000', '001', '002', '003', '600', '601', '603', '605')


def get_clip():
    try:
        r = tk.Tk()
        r.withdraw()
        s = r.clipboard_get()
        r.destroy()
        return s
    except Exception:
        return ''


def parse(text):
    out = []
    for m in CODES_RE.finditer(text or ''):
        c = m.group(1)
        if c[:2] in VALID and c not in out:
            out.append(c)
    return out


def analyze(codes, cap):
    import live, engine as E, strategies
    prm = strategies.ALL['efficient']
    p = E.load_panel(); feat = E.build_features(p); feat = E.add_score(feat, live.W)
    ref = live.ref_stats(feat)
    rows = []
    for c6 in codes:
        code = c6 + ('.SH' if c6.startswith('6') else ('.BJ' if c6[:2] in ('83', '87', '43') else '.SZ'))
        try:
            s = live.latest(code); h = live.recent_daily(code)
            f = live.features(code, s, h)
            if f: rows.append(f)
        except Exception:
            pass
    rows = live.score_rows(rows, ref)
    for r in rows:
        if r['code'][:3] not in MAIN:
            r['ok'], r['why'] = False, '非主板'
        elif r['at_limit_up']:
            r['ok'], r['why'] = False, '已涨停'
        elif r['price'] * 100 > cap * 0.20 + 1e-9:
            r['ok'], r['why'] = False, '一手超20%'
        else:
            r['ok'], r['why'] = True, ''
    rows.sort(key=lambda x: -x['score'])
    thr = prm.get('min_score', 0.0)
    buys = [r for r in rows if r['ok'] and r['score'] >= thr][:prm['max_stocks']]
    return rows, buys


class Watch(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title('盯盘助手 · 复制即分析')
        self.geometry('720x520')
        self.last = ''
        self.cap = CAP
        tk.Label(self, text='在微信里选中投顾消息 → Ctrl+C → 自动分析', font=('Microsoft YaHei', 11, 'bold')).pack(pady=8)
        row = tk.Frame(self); row.pack()
        tk.Label(row, text='资金:', font=('Microsoft YaHei', 10)).pack(side='left')
        self.cap_var = tk.StringVar(value='20000')
        tk.Entry(row, textvariable=self.cap_var, width=10, font=('Microsoft YaHei', 10)).pack(side='left', padx=6)
        self.st = tk.StringVar(value='监听中…')
        tk.Label(self, textvariable=self.st, fg='#0a6', font=('Microsoft YaHei', 10)).pack(pady=4)
        self.txt = scrolledtext.ScrolledText(self, font=('Microsoft YaHei', 10))
        self.txt.pack(fill='both', expand=True, padx=10, pady=6)
        self.after(800, self.tick)

    def tick(self):
        try:
            s = get_clip()
            if s and s != self.last:
                codes = parse(s)
                if len(codes) >= 2:
                    self.last = s
                    self.st.set('检测到 %d 只股票，分析中…' % len(codes))
                    threading.Thread(target=self.run, args=(codes,), daemon=True).start()
        except Exception:
            pass
        self.after(700, self.tick)

    def run(self, codes):
        try:
            cap = float(self.cap_var.get() or 20000)
            rows, buys = analyze(codes, cap)
            lines = ['%-10s %-6s %8s %8s %7s %7s %8s %s' % ('代码', '名称', '现价', '涨跌', '量比', '距20日高', '评分', '结论')]
            bset = {r['code'] for r in buys}
            for r in rows:
                lines.append('%-10s %-6s %8.2f %+7.2f%% %7.2f %+6.1f%% %8.2f %s' % (
                    r['code'], (r['name'] or '')[:5], r['price'], 100*r['price_vs_pc'],
                    r['vr'] if r['vr'] == r['vr'] else float('nan'),
                    100*r['dd20'] if r['dd20'] == r['dd20'] else 0,
                    r['score'], '✔ 买入' if r['code'] in bset else ('✗ ' + r['why'] if not r['ok'] else '观察')))
            lines.append('')
            if not buys:
                lines.append('== 今日不推荐买入 ==')
            else:
                lines.append('== 建议买入 ==')
                cash = cap
                for i, r in enumerate(buys, 1):
                    sh = int(min(cap*0.5, cash) // (r['price']*100))*100
                    if sh <= 0:
                        lines.append('%d. %s %s 一手 %.0f 元超预算' % (i, r['code'], r['name'], r['price']*100))
                        continue
                    amt = sh*r['price']; cash -= amt
                    lines.append('%d. %s %s 买 %d 股 @%.2f = %.0f 元 (%.1f%%)'
                                 % (i, r['code'], r['name'], sh, r['price'], amt, 100*amt/cap))
            lines.append('')
            lines.append('次一交易日 10:30 前后卖出；涨停买不进、跌停卖不出')
            txt = '\n'.join(lines)
            self.after(0, lambda: (self.txt.delete('1.0', 'end'), self.txt.insert('end', txt),
                                   self.st.set('分析完成，等待下一条消息')))
        except Exception as e:
            self.after(0, lambda: self.st.set('出错: %r' % (e,)))


if __name__ == '__main__':
    Watch().mainloop()
