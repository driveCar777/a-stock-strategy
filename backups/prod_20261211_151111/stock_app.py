# -*- coding: utf-8 -*-
r"""A股数据与选股助手（桌面版）

- Token 管理（存在 E:\A股数据\20261206\卡号.txt）
- 历史数据增量更新（查漏补缺，不覆写已有数据）
- 实时行情 + 策略选股
- 全部已知策略回测
存储位置固定为 E:\A股数据，不可更改。
"""
import sys, os, re, json, time, threading, warnings
warnings.filterwarnings('ignore')
WS = r'D:\DeepseekHarness\股票分析投资'
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, '.pylibs'))

import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext
import pandas as pd

# ===== 存储位置：固定，不可更改 =====
DATA_ROOT = r'E:\A股数据'
MIN_DIR = os.path.join(DATA_ROOT, '1min_全市场')
POOL_DIR = os.path.join(DATA_ROOT, '1min_推荐票')
AUC_DIR = os.path.join(DATA_ROOT, 'auction_open')
TOKEN_FILE = os.path.join(DATA_ROOT, '20261206', '卡号.txt')

FONT = ('Microsoft YaHei', 10)
FONT_S = ('Microsoft YaHei', 9)


# ---------------- Token ----------------
def load_token():
    if not os.path.exists(TOKEN_FILE):
        return ''
    raw = open(TOKEN_FILE, 'rb').read()
    for enc in ('utf-8-sig', 'utf-8', 'gbk'):
        try:
            return raw.decode(enc).strip().splitlines()[0].strip().strip('"\'')
        except Exception:
            continue
    return ''


def save_token(tok):
    os.makedirs(os.path.dirname(TOKEN_FILE), exist_ok=True)
    with open(TOKEN_FILE, 'w', encoding='utf-8') as f:
        f.write(tok.strip())


def mask(tok):
    return (tok[:8] + '••••' + tok[-4:]) if len(tok) > 14 else ('••••' if tok else '(未设置)')


# ---------------- 数据工具 ----------------
def latest_day():
    d = pd.read_parquet(os.path.join(AUC_DIR, '2026.parquet'), columns=['trade_date'])
    return sorted(d.trade_date.unique())[-1]


def all_codes():
    d = pd.read_parquet(os.path.join(AUC_DIR, '2026.parquet'), columns=['ts_code'])
    codes = sorted(d.ts_code.unique())

    def pri(c):
        p = c[:3]
        if p in ('600', '601', '603', '605'): return 0
        if p in ('000', '001', '002', '003'): return 1
        if p in ('300', '301'): return 2
        if p == '688': return 3
        return 4
    return sorted(codes, key=lambda c: (pri(c), c))


def fmt(d):
    return '%s-%s-%s' % (d[:4], d[4:6], d[6:])


def fetch_range(code, s, e, retries=3):
    import apiclient as ac
    for a in range(retries):
        try:
            r = ac.call('stk_mins', {'ts_code': code, 'freq': '1min',
                                     'start_date': fmt(s) + ' 09:00:00',
                                     'end_date': fmt(e) + ' 15:30:00'})
            df = ac.to_df(r)
            if len(df) == 0:
                return pd.DataFrame()
            df['trade_time'] = pd.to_datetime(df['trade_time'])
            for c in ['open', 'high', 'low', 'close', 'vol', 'amount']:
                df[c] = pd.to_numeric(df[c], errors='coerce')
            df['ts_code'] = code
            return df[['ts_code', 'trade_time', 'open', 'high', 'low', 'close', 'vol', 'amount']]
        except Exception:
            time.sleep(2 + a * 2)
    return None


def data_status():
    def cnt(d):
        return len([f for f in os.listdir(d) if f.endswith('.parquet')]) if os.path.isdir(d) else 0

    def size(d):
        if not os.path.isdir(d):
            return 0
        return sum(os.path.getsize(os.path.join(d, f)) for f in os.listdir(d) if f.endswith('.parquet')) / 1e9
    return dict(full=cnt(MIN_DIR), full_gb=size(MIN_DIR), pool=cnt(POOL_DIR), auc=cnt(AUC_DIR),
                last=latest_day())


# ---------------- 增量更新 ----------------
def incremental_update(progress_cb, log_cb, stop_flag, threads=12):
    import apiclient as ac
    from concurrent.futures import ThreadPoolExecutor, as_completed
    import pyarrow as pa
    import pyarrow.parquet as pq

    SCHEMA = pa.schema([('ts_code', pa.string()), ('trade_time', pa.timestamp('ns')),
                        ('open', pa.float64()), ('high', pa.float64()), ('low', pa.float64()),
                        ('close', pa.float64()), ('vol', pa.float64()), ('amount', pa.float64())])
    os.makedirs(MIN_DIR, exist_ok=True)
    last = latest_day()
    codes = all_codes()
    log_cb('目标数据截止日: %s，股票 %d 只' % (fmt(last), len(codes)))

    tasks = []
    for c in codes:
        if stop_flag.is_set():
            break
        f = os.path.join(MIN_DIR, c + '.parquet')
        if not os.path.exists(f):
            tasks.append((c, None, last))
            continue
        try:
            d = pq.read_table(f, columns=['trade_time']).to_pandas()
            mx = d.trade_time.max().strftime('%Y%m%d')
            if mx < last:
                tasks.append((c, mx, last))
        except Exception:
            tasks.append((c, None, last))

    log_cb('需要更新 %d 只（其余已是最新）' % len(tasks))
    if not tasks:
        progress_cb(1, 1)
        return

    cal = sorted(pd.read_parquet(os.path.join(AUC_DIR, '2026.parquet'),
                                 columns=['trade_date']).trade_date.unique())
    def next_day(s):
        for d in cal:
            if d > s:
                return d
        return last

    done = [0]; added = [0]

    def chunk_list(start, end):
        """把 [start, end] 按每 32 个交易日切段，避开 8000 行上限"""
        i0 = cal.index(start) if start in cal else 0
        i1 = cal.index(end)
        out = []
        i = i0
        while i <= i1:
            j = min(i + 31, i1)
            out.append((cal[i], cal[j]))
            i = j + 1
        return out

    def work(code, start, end):
        s = next_day(start) if start else cal[0]
        if s > end:
            return code, pd.DataFrame()
        parts = []
        for a, b in chunk_list(s, end):
            df = fetch_range(code, a, b)
            if df is None:
                return code, None
            if len(df):
                parts.append(df)
        if not parts:
            return code, pd.DataFrame()
        return code, pd.concat(parts).drop_duplicates(subset=['trade_time']).sort_values('trade_time')

    with ThreadPoolExecutor(max_workers=threads) as ex:
        futs = {ex.submit(work, c, s, e): c for c, s, e in tasks}
        for i, fu in enumerate(as_completed(futs), 1):
            if stop_flag.is_set():
                break
            code, df = fu.result()
            if df is not None and len(df):
                f = os.path.join(MIN_DIR, code + '.parquet')
                old_n = 0
                if os.path.exists(f):
                    old = pq.read_table(f).to_pandas()
                    old_n = len(old)
                    df = pd.concat([old, df]).drop_duplicates(subset=['trade_time']).sort_values('trade_time')
                pq.write_table(pa.Table.from_pandas(df, schema=SCHEMA, preserve_index=False), f)
                added[0] += len(df) - old_n
            done[0] = i
            if i % 10 == 0 or i == len(tasks):
                progress_cb(i, len(tasks))
    log_cb('更新完成：处理 %d 只，新增 %d 行' % (done[0], added[0]))


# ---------------- 仓位方案 ----------------
def capital_plan(cap):
    """按资金给仓位方案：单笔金额太小会被 5 元最低佣金吃掉"""
    if cap < 3000:
        return 1, '资金 < 3,000，只能全仓 1 只（成本偏高）'
    if cap < 8000:
        return 1, '资金 < 8,000，建议全仓 1 只（拆 2 只单笔不足 4,000，成本太高）'
    if cap < 40000:
        return 2, '资金 8,000~40,000，建议 2 只各半（单笔 ≥ 4,000，成本降到约 0.25%）'
    return 3, '资金 ≥ 40,000，可分散 3 只（单笔 ≥ 13,000，成本降到约 0.2%）'


def cost_table(cap, n):
    """返回 (单票金额, 一轮交易成本率)"""
    per = cap / n
    fee_b = max(5.0, per * 1e-4) + per * 1e-5
    fee_s = max(5.0, per * 1e-4) + per * 1e-5 + per * 5e-4
    return per, (fee_b + fee_s) / per


# ---------------- GUI ----------------
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title('A股数据与选股助手')
        self.geometry('980x680')
        self.minsize(900, 620)
        try:
            self.iconbitmap(default='')
        except Exception:
            pass
        self.stop_flag = threading.Event()
        nb = ttk.Notebook(self)
        nb.pack(fill='both', expand=True, padx=8, pady=8)
        self.tab_data = tk.Frame(nb)
        self.tab_pick = tk.Frame(nb)
        self.tab_bt = tk.Frame(nb)
        nb.add(self.tab_data, text='  数据与 Token  ')
        nb.add(self.tab_pick, text='  实时选股  ')
        nb.add(self.tab_bt, text='  回测  ')
        self._build_data()
        self._build_pick()
        self._build_bt()
        self.refresh_status()

    # ---------- 数据页 ----------
    def _build_data(self):
        f = self.tab_data
        box = tk.LabelFrame(f, text='Token', font=FONT, padx=10, pady=8)
        box.pack(fill='x', padx=10, pady=(10, 6))
        self.tok_var = tk.StringVar(value=mask(load_token()))
        tk.Label(box, text='当前:', font=FONT).grid(row=0, column=0, sticky='w')
        tk.Entry(box, textvariable=self.tok_var, font=FONT, width=42,
                 state='readonly').grid(row=0, column=1, padx=6)
        tk.Button(box, text='更换 Token', font=FONT, width=12,
                  command=self.change_token).grid(row=0, column=2, padx=4)
        tk.Button(box, text='测试连接', font=FONT, width=10,
                  command=self.test_token).grid(row=0, column=3, padx=4)
        self.tok_msg = tk.StringVar(value='')
        tk.Label(box, textvariable=self.tok_msg, font=FONT_S, fg='#666').grid(
            row=1, column=0, columnspan=4, sticky='w', pady=(6, 0))

        box2 = tk.LabelFrame(f, text='数据位置（固定）', font=FONT, padx=10, pady=8)
        box2.pack(fill='x', padx=10, pady=6)
        self.path_var = tk.StringVar(value='')
        tk.Label(box2, textvariable=self.path_var, font=FONT_S, justify='left').pack(anchor='w')

        box3 = tk.LabelFrame(f, text='更新', font=FONT, padx=10, pady=8)
        box3.pack(fill='both', expand=True, padx=10, pady=6)
        row = tk.Frame(box3)
        row.pack(fill='x')
        self.btn_check = tk.Button(row, text='检查状态', font=FONT, width=12, command=self.refresh_status)
        self.btn_check.pack(side='left', padx=3)
        self.btn_upd = tk.Button(row, text='增量更新历史数据', font=FONT, width=18, command=self.start_update)
        self.btn_upd.pack(side='left', padx=3)
        self.btn_stop = tk.Button(row, text='停止', font=FONT, width=8, state='disabled', command=self.stop_update)
        self.btn_stop.pack(side='left', padx=3)
        self.pb = ttk.Progressbar(box3, mode='determinate')
        self.pb.pack(fill='x', pady=8)
        self.log = scrolledtext.ScrolledText(box3, height=12, font=FONT_S, state='disabled')
        self.log.pack(fill='both', expand=True)

    def logw(self, s):
        self.log.configure(state='normal')
        self.log.insert('end', time.strftime('[%H:%M:%S] ') + str(s) + '\n')
        self.log.see('end')
        self.log.configure(state='disabled')

    def refresh_status(self):
        try:
            st = data_status()
            self.path_var.set(
                '分钟线(全市场): %s\n   %d 个文件, %.2f GB' % (MIN_DIR, st['full'], st['full_gb']) +
                '\n推荐池分钟线:\n   %s  (%d 个)' % (POOL_DIR, st['pool']) +
                '\n集合竞价:\n   %s  (%d 个年份文件)' % (AUC_DIR, st['auc']) +
                '\n数据截止日: %s' % fmt(st['last']))
        except Exception as e:
            self.path_var.set('读取状态失败: %r' % (e,))

    def change_token(self):
        dlg = tk.Toplevel(self)
        dlg.title('更换 Token')
        dlg.geometry('520x180')
        dlg.transient(self); dlg.grab_set()
        tk.Label(dlg, text='粘贴完整 Token：', font=FONT).pack(anchor='w', padx=12, pady=(12, 4))
        var = tk.StringVar()
        e = tk.Entry(dlg, textvariable=var, font=FONT, width=60)
        e.pack(padx=12)
        e.focus_set()

        def ok():
            t = var.get().strip()
            if len(t) < 20:
                messagebox.showwarning('提示', 'Token 太短，请检查', parent=dlg); return
            save_token(t)
            self.tok_var.set(mask(t))
            dlg.destroy()
            self.tok_msg.set('已保存，点「测试连接」验证')
        tk.Button(dlg, text='保存', font=FONT, width=10, command=ok).pack(pady=12)

    def test_token(self):
        self.tok_msg.set('测试中…')
        def run():
            try:
                import apiclient as ac
                d = ac.call('token_status')
                r = dict(zip(d['fields'], d['items'][0]))
                msg = '状态 %s | 到期 %s | 剩余 %s' % (r.get('status'), r.get('expires_at'), r.get('remaining_text'))
            except Exception as e:
                msg = '连接失败: %s' % str(e)[:80]
            self.after(0, lambda: self.tok_msg.set(msg))
        threading.Thread(target=run, daemon=True).start()

    def start_update(self):
        if not load_token():
            messagebox.showwarning('提示', '请先设置 Token'); return
        self.btn_upd.configure(state='disabled')
        self.btn_stop.configure(state='normal')
        self.stop_flag.clear()
        self.pb['value'] = 0

        def prog(i, n):
            self.after(0, lambda: self.pb.configure(maximum=n, value=i))

        def run():
            try:
                incremental_update(prog, lambda s: self.after(0, self.logw, s), self.stop_flag)
            except Exception as e:
                self.after(0, self.logw, '出错: %r' % (e,))
            finally:
                self.after(0, self.refresh_status)
                self.after(0, lambda: self.btn_upd.configure(state='normal'))
                self.after(0, lambda: self.btn_stop.configure(state='disabled'))
        threading.Thread(target=run, daemon=True).start()

    def stop_update(self):
        self.stop_flag.set()
        self.logw('已请求停止，等待当前请求结束…')

    # ---------- 选股页 ----------
    def _build_pick(self):
        f = self.tab_pick
        top = tk.Frame(f); top.pack(fill='x', padx=10, pady=(10, 4))
        tk.Label(top, text='模式:', font=FONT).pack(side='left')
        self.mode = ttk.Combobox(top, font=FONT, width=12, state='readonly',
                                  values=['投顾推荐', '自动扫描'])
        self.mode.current(0); self.mode.pack(side='left', padx=6)
        self.mode.bind('<<ComboboxSelected>>', self._on_mode)
        tk.Label(top, text='策略:', font=FONT).pack(side='left', padx=(8, 0))
        self.strat = ttk.Combobox(top, font=FONT, width=14, state='readonly',
                                  values=['A 合理', 'D 高效率', 'B 合规满仓', 'C 最高收益'])
        self.strat.current(1); self.strat.pack(side='left', padx=6)
        tk.Label(top, text='资金:', font=FONT).pack(side='left', padx=(12, 2))
        self.cap_var = tk.StringVar(value='20000')
        tk.Entry(top, textvariable=self.cap_var, font=FONT, width=10).pack(side='left')
        tk.Button(top, text='开始扫描 / 分析', font=FONT, width=16, command=self.do_pick).pack(side='left', padx=12)

        tk.Label(f, text='粘贴投顾消息（或直接输入代码）：', font=FONT).pack(anchor='w', padx=10)
        self.txt = scrolledtext.ScrolledText(f, height=8, font=FONT)
        self.txt.pack(fill='x', padx=10, pady=4)

        cols = ('代码', '名称', '现价', '涨跌', '量比', '距20日高', '5日涨幅', '昨涨评分', '结论')
        self.tree = ttk.Treeview(f, columns=cols, show='headings', height=8)
        for c, w in zip(cols, (90, 90, 70, 70, 60, 80, 80, 60, 200)):
            self.tree.heading(c, text=c); self.tree.column(c, width=w, anchor='center')
        self.tree.pack(fill='both', expand=True, padx=10, pady=4)

        self.result = tk.StringVar(value='')
        tk.Label(f, textvariable=self.result, font=('Microsoft YaHei', 10, 'bold'),
                 fg='#0a6', justify='left').pack(anchor='w', padx=12, pady=(2, 8))

    def _on_mode(self, *_):
        auto = self.mode.get() == '自动扫描'
        self.txt.configure(state='disabled' if auto else 'normal')
        self.result.set('自动扫描模式：按「量比/距20日高/5日涨幅」三因子打分，' + chr(10) + '不需要粘贴任何内容，直接点「开始扫描」' if auto else '')

    def do_pick(self):
        if self.mode.get() == '自动扫描':
            return self.do_auto()

        text = self.txt.get('1.0', 'end')
        codes = [m.group(1) for m in re.finditer(r'(?<!\d)(\d{6})(?!\d)', text)
                 if m.group(1)[:2] in ('00', '30', '60', '68', '83', '87', '43')]
        codes = list(dict.fromkeys(codes))
        if not codes:
            messagebox.showinfo('提示', '没解析到股票代码'); return
        strat = self.strat.get(); cap0 = float(self.cap_var.get() or 20000)
        self.result.set('分析中…（首次加载约 10 秒）')

        def run():
            try:
                import live, engine as E, strategies
                key = {'A 合理': 'reasonable', 'D 高效率': 'efficient',
                       'B 合规满仓': 'compliant', 'C 最高收益': 'maxret'}[strat]
                prm = strategies.ALL[key]
                cap = cap0
                p = E.load_panel(); feat = E.build_features(p); feat = E.add_score(feat, live.W)
                ref = live.ref_stats(feat)
                rows = []
                for c6 in codes:
                    code = c6 + ('.SH' if c6.startswith('6') else ('.BJ' if c6[:2] in ('83', '87', '43') else '.SZ'))
                    try:
                        snap = live.latest(code); hist = live.recent_daily(code)
                        f = live.features(code, snap, hist)
                        if f: rows.append(f)
                    except Exception:
                        pass
                rows = live.score_rows(rows, ref)
                for r in rows:
                    if r['code'].endswith('.BJ') or r['code'][:3] in ('300', '301', '688'):
                        r['ok'], r['why'] = False, '非主板'
                    elif r['at_limit_up']:
                        r['ok'], r['why'] = False, '已涨停'
                    elif r['price']*100 > cap*0.20+1e-9:
                        r['ok'], r['why'] = False, '一手超 20%'
                    else:
                        r['ok'], r['why'] = True, ''
                rows.sort(key=lambda x: -x['score'])
                thr = prm.get('min_score', 0.0)
                buys = [r for r in rows if r['ok'] and r['score'] >= thr][:prm['max_stocks']]
                self.after(0, lambda: self._fill_pick(rows, buys, prm, cap, thr))
            except Exception as e:
                self.after(0, lambda: self.result.set('出错: %r' % (e,)))
        threading.Thread(target=run, daemon=True).start()

    def do_auto(self):
        """自动扫描：按三因子打分从全市场筛，仓位按资金自动配置"""
        cap = float(self.cap_var.get() or 20000)
        npos, note = capital_plan(cap)
        self.result.set('扫描中…（读取全市场日线）')

        def run():
            try:
                import scan
                cand, src, last = scan.scan(top=15)
                if len(cand) == 0:
                    self.after(0, lambda: self._fill_auto([], [], src, last, cap, npos, note))
                    return
                live_rows = scan.check_live(list(cand.code), cap=cap, per_cap=1.0/npos)
                by_code = {r['code']: r for r in live_rows}
                rows = []
                for _, c in cand.iterrows():
                    r = by_code.get(c['code'])
                    if not r:
                        continue
                    r['score'] = float(c['score'])
                    r['vr'] = c.get('vr')
                    r['dd20'] = c.get('dd20')
                    r['mom5'] = c.get('mom5')
                    rows.append(r)
                rows.sort(key=lambda x: -x['score'])
                buys = [r for r in rows if r['ok']][:npos]
                self.after(0, lambda: self._fill_auto(rows, buys, src, last, cap, npos, note))
            except Exception as e:
                self.after(0, lambda: self.result.set('出错: %r' % (e,)))
        threading.Thread(target=run, daemon=True).start()

    def _fill_auto(self, rows, buys, src, last, cap, npos=2, note=''):
        for i in self.tree.get_children():
            self.tree.delete(i)
        buyset = {r['code'] for r in buys}
        for r in rows:
            self.tree.insert('', 'end', values=(
                r['code'], (r['name'] or '')[:6], '%.2f' % r['price'],
                '%+.2f%%' % (100*r['chg']) if r['chg'] == r['chg'] else '-',
                '%.2f' % r['vr'] if r.get('vr') == r.get('vr') else '-',
                '%+.1f%%' % (100*r['dd20']) if r.get('dd20') == r.get('dd20') else '-',
                '%+.1f%%' % (100*r['mom5']) if r.get('mom5') == r.get('mom5') else '-',
                '%.2f' % r['score'],
                '✔ 建议买入' if r['code'] in buyset else ('✗ ' + r['why'] if not r['ok'] else '观察')))

        per, rate = cost_table(cap, npos)
        if not buys:
            self.result.set('== 今日不推荐买入 ==\n数据源 %s，基准日 %s，候选 %d 只，均已涨停或买不起'
                            % (src, last, len(rows)))
            return
        lines = ['== 仓位方案 ==']
        lines.append('资金 %.0f 元 → %s' % (cap, note))
        lines.append('单票约 %.0f 元，占 %.0f%%，一轮交易成本约 %.2f%%'
                     % (per, 100/npos, 100*rate))
        lines.append('')
        lines.append('== 建议买入 ==')
        cash = cap
        for i, r in enumerate(buys, 1):
            sh = int((per // (r['price']*100)))*100
            if sh == 0:
                sh = int((cash // (r['price']*100)))*100
            while sh > 0 and sh*r['price'] > cash:
                sh -= 100
            if sh <= 0:
                lines.append('%d. %s %s 放弃：一手 %.0f 元超过可分配资金'
                             % (i, r['code'], r['name'], r['price']*100))
                continue
            amt = sh*r['price']; cash -= amt
            lines.append('%d. %s %s 买 %d 股 @%.2f = %.0f 元 (%.1f%%) 评分 %.2f'
                         % (i, r['code'], r['name'], sh, r['price'], amt, 100*amt/cap, r['score']))
        lines.append('')
        lines.append('数据源 %s，基准日 %s；次一交易日 10:30 前后卖出' % (src, last))
        lines.append('⚠ 该三因子在全市场 2020-2026 回测为负（约 -0.4%/笔），仅供观察。')
        self.result.set('\n'.join(lines))

    def _fill_pick(self, rows, buys, prm, cap, thr=0.0):
        import live
        for i in self.tree.get_children():
            self.tree.delete(i)
        buyset = {r['code'] for r in buys}
        for r in rows:
            self.tree.insert('', 'end', values=(
                r['code'], (r['name'] or '')[:6], '%.2f' % r['price'],
                '%+.2f%%' % (100*r['price_vs_pc']),
                '%.2f' % r['vr'] if r['vr'] == r['vr'] else '-',
                '%+.1f%%' % (100*r['dd20']) if r['dd20'] == r['dd20'] else '-',
                '%+.1f%%' % (100*r['mom5']) if r['mom5'] == r['mom5'] else '-',
                '%.2f' % r['score'],
                ('✔ 建议买入' if r['code'] in buyset else ('✗ ' + r['why'] if not r['ok'] else '观察'))))
        if not buys:
            self.result.set('== 今日不推荐买入 ==')
        else:
            lines = []
            cash = cap; dep = 0
            for i, r in enumerate(buys, 1):
                sh, why = live.plan(r['price'], cap, per_cap=prm['per_stock'],
                                    allow_overflow=prm['allow_overflow'],
                                    total_deployed=dep, total_cap=prm['total_pos'], cash=cash)
                if sh <= 0:
                    lines.append('%d. %s %s 放弃：%s' % (i, r['code'], r['name'], why)); continue
                amt = sh*r['price']; cash -= amt; dep += amt
                lines.append('%d. %s %s 买 %d 股 @%.2f = %.0f 元 (%.1f%%)' %
                             (i, r['code'], r['name'], sh, r['price'], amt, 100*amt/cap))
            lines.append('次日 10:30 前后卖出；涨停买不进、跌停卖不出；')
            self.result.set('== 建议买入 ==\n' + '\n'.join(lines))

    # ---------- 回测页 ----------
    def _build_bt(self):
        f = self.tab_bt
        top = tk.Frame(f); top.pack(fill='x', padx=10, pady=(10, 4))
        tk.Button(top, text='运行全部已知策略回测', font=FONT, width=22,
                  command=self.do_bt).pack(side='left')
        self.bt_msg = tk.StringVar(value='基于 109 只推荐池（全市场回测待数据下载完成后启用）')
        tk.Label(top, textvariable=self.bt_msg, font=FONT_S, fg='#666').pack(side='left', padx=12)

        cols = ('类别', '策略', '笔数', '总收益', '胜率', '回撤', '平均每笔', '期末')
        self.btree = ttk.Treeview(f, columns=cols, show='headings', height=16)
        for c, w in zip(cols, (90, 220, 60, 90, 65, 80, 85, 85)):
            self.btree.heading(c, text=c); self.btree.column(c, width=w, anchor='center')
        self.btree.pack(fill='both', expand=True, padx=10, pady=8)
        self.btree.tag_configure('pos', foreground='#0a6')
        self.btree.tag_configure('neg', foreground='#c33')

    def do_bt(self):
        self.bt_msg.set('回测中…')
        def run():
            try:
                import backtest_lib as B
                df = B.run_all()
                self.after(0, lambda: self._fill_bt(df))
            except Exception as e:
                self.after(0, lambda: self.bt_msg.set('出错: %r' % (e,)))
        threading.Thread(target=run, daemon=True).start()

    def _fill_bt(self, df):
        for i in self.btree.get_children():
            self.btree.delete(i)
        for _, r in df.iterrows():
            tag = 'pos' if r['总收益'] > 0 else 'neg'
            self.btree.insert('', 'end', tags=(tag,), values=(
                r['类别'], r['策略'], int(r['笔数']), '%+.2f%%' % r['总收益'], '%.1f%%' % r['胜率'],
                '%.2f%%' % r['回撤'], '%+.2f%%' % r['平均每笔'], '%.0f' % r['期末']))
        self.bt_msg.set('完成：投顾推荐日 4 个 + 全池扫描 7 个（收益均含池子偏差，仅供参考）')


if __name__ == '__main__':
    import tkinter.messagebox as mb
    if not os.path.isdir(DATA_ROOT):
        root = tk.Tk(); root.withdraw()
        mb.showerror('找不到数据盘',
                     '数据存放在移动硬盘的固定位置：\n\n%s\n\n请插上移动硬盘（E 盘）后重试。\n'
                     '存储位置不可更改。' % DATA_ROOT)
        sys.exit(1)
    App().mainloop()
