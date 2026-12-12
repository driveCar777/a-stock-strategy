# -*- coding: utf-8 -*-
r"""修正 GUI 覆盖率分母（三种口径）+ 记录失败项明细

口径：
  A 全市场A股（最新交易日A股数）
  B 推荐股票（432只）
  C 推荐股票-日期组合（推荐日期 × 股票）
"""
import os

ROOT = r'D:\DeepseekHarness\股票分析投资'
p = os.path.join(ROOT, 'wechat_gui_v2.py')
s = open(p, encoding='utf-8').read()

start = s.index('    def refresh_data(self):')
end = s.index('    # ==================== 录入推荐 ====================')

new = r'''    def refresh_data(self):
        """数据管理：按三种口径分别展示覆盖率（A股口径，排除债券/指数）"""
        try:
            import sqlite3 as _sq
            import re as _re
            from advisor_decision import app_services as _AS
            c = _sq.connect(_AS.DB, timeout=30)
            c.row_factory = _sq.Row

            A_PREFIX = {
                'SH': ('600', '601', '603', '605', '688', '689'),
                'SZ': ('000', '001', '002', '003', '300', '301'),
                'BJ': ('430', '830', '831', '832', '833', '834', '835',
                       '836', '837', '838', '839', '870', '871', '872',
                       '873', '874', '875', '876', '877', '878', '879',
                       '920'),
            }

            def is_a(code):
                m = _re.match(r'^(\d{6})\.(SH|SZ|BJ)$', str(code))
                return bool(m) and any(
                    m.group(1).startswith(x) for x in A_PREFIX[m.group(2)])

            def codes_of(table):
                try:
                    return set(x[0] for x in c.execute(
                        'SELECT DISTINCT ts_code FROM %s' % table))
                except Exception:
                    return set()

            def pairs_of(table):
                try:
                    return set((x[0], x[1]) for x in c.execute(
                        'SELECT DISTINCT ts_code, trade_date FROM %s' % table))
                except Exception:
                    return set()

            # ---- 口径A：全市场 A 股（最新交易日）----
            last_day = None
            try:
                last_day = c.execute(
                    "SELECT MAX(trade_date) FROM auction_data").fetchone()[0]
            except Exception:
                pass
            univ = set()
            if last_day:
                univ = set(x[0] for x in c.execute(
                    "SELECT DISTINCT ts_code FROM auction_data "
                    "WHERE trade_date=?", (last_day,)))
                univ = set(x for x in univ if is_a(x))
            if not univ:
                # 兜底：各表 A股并集
                for t in ('auction_data', 'daily_bars', 'minute_bars'):
                    univ |= set(x for x in codes_of(t) if is_a(x))
            U = max(1, len(univ))

            # ---- 口径B：推荐股票 ----
            rec_codes = set(x[0] for x in c.execute(
                'SELECT DISTINCT stock_code FROM recommendation_items'))
            rec_codes = set(x for x in rec_codes if is_a(x))
            RB = max(1, len(rec_codes))

            # ---- 口径C：推荐股票-日期组合 ----
            rec_pairs = set((x[0], x[1]) for x in c.execute(
                """SELECT DISTINCT i.stock_code, r.recommendation_date
                   FROM recommendation_items i
                   JOIN recommendations r
                     ON r.recommendation_id=i.recommendation_id"""))
            rec_pairs = set((a, b) for (a, b) in rec_pairs if is_a(a))
            RC = max(1, len(rec_pairs))

            L = []
            L.append('=' * 70)
            L.append('数据覆盖率看板（A股口径，已排除债券/指数/ETF）  %s'
                     % datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
            L.append('=' * 70)

            tables = [('日线', 'daily_bars'), ('分钟', 'minute_bars'),
                      ('竞价', 'auction_data')]

            # ---- 口径A ----
            L.append('')
            L.append('【口径A】全市场A股  分母=%d（%s 交易日A股数）'
                     % (U, last_day or '最新'))
            L.append('%-8s %8s %8s %9s  %-23s %10s'
                     % ('类型', '覆盖', '分母', '覆盖率', '日期范围', '行数'))
            L.append('-' * 70)
            for label, t in tables:
                cs = set(x for x in codes_of(t) if is_a(x))
                try:
                    r = c.execute('SELECT MIN(trade_date),MAX(trade_date),'
                                  'COUNT(*) FROM %s' % t).fetchone()
                    mn, mx, nrow = r[0], r[1], r[2]
                except Exception:
                    mn = mx = '-'
                    nrow = 0
                L.append('%-8s %8d %8d %8.2f%%  %-23s %10d'
                         % (label, len(cs), U, 100.0 * len(cs) / U,
                            '%s ~ %s' % (mn, mx), nrow))

            # ---- 口径B ----
            L.append('')
            L.append('【口径B】推荐股票  分母=%d' % RB)
            L.append('%-8s %8s %8s %9s  %s'
                     % ('类型', '覆盖', '分母', '覆盖率', '缺失股票示例'))
            L.append('-' * 70)
            for label, t in tables:
                cs = set(x for x in codes_of(t) if is_a(x))
                cov = rec_codes & cs
                miss = sorted(rec_codes - cs)
                L.append('%-8s %8d %8d %8.2f%%  %s'
                         % (label, len(cov), RB,
                            100.0 * len(cov) / RB,
                            ', '.join(miss[:4]) if miss else '无缺失'))

            # ---- 口径C ----
            L.append('')
            L.append('【口径C】推荐股票-日期组合  分母=%d' % RC)
            L.append('%-8s %8s %8s %9s  %s'
                     % ('类型', '覆盖', '分母', '覆盖率', '说明'))
            L.append('-' * 70)
            for label, t in tables:
                pv = pairs_of(t)
                cov = rec_pairs & pv
                L.append('%-8s %8d %8d %8.2f%%  %s'
                         % (label, len(cov), RC,
                            100.0 * len(cov) / RC,
                            '推荐当日该股该类型数据是否齐全'))

            # ---- 失败项明细 ----
            L.append('')
            L.append('失败项明细（不统计为成功）:')
            try:
                rows = c.execute("""SELECT ts_code, data_type, status,
                    last_error FROM backfill_queue
                    WHERE status IN ('source_unavailable','failed','source_empty')
                      AND priority='P0'
                    ORDER BY ts_code""").fetchall()
                if rows:
                    for r in rows:
                        L.append('  %-12s %-8s %-20s %s'
                                 % (r['ts_code'], r['data_type'], r['status'],
                                    (r['last_error'] or '')[:40]))
                else:
                    L.append('  无')
            except Exception as e:
                L.append('  读取失败: %s' % str(e)[:50])

            # ---- 数据质量告警 ----
            L.append('')
            L.append('数据质量:')
            try:
                rows = c.execute("""SELECT trade_date,
                    COUNT(DISTINCT ts_code) n FROM auction_data
                    GROUP BY trade_date HAVING n < 5000""").fetchall()
                L.append('  竞价截断日(A股<5000): %d 天 %s'
                         % (len(rows),
                            [r['trade_date'] for r in rows][:5]))
            except Exception:
                pass
            L.append('  非A股证券已从覆盖率分母排除')

            # ---- 来源细分 ----
            L.append('')
            L.append('数据来源细分:')
            try:
                for r in c.execute("""SELECT source, COUNT(*) n,
                    COUNT(DISTINCT ts_code) s FROM daily_bars
                    GROUP BY source ORDER BY n DESC"""):
                    L.append('  daily  %-26s %7d 行 %4d 股'
                             % (r['source'], r['n'], r['s']))
                for r in c.execute("""SELECT auction_type, source,
                    COUNT(*) n, COUNT(DISTINCT trade_date) d
                    FROM auction_data GROUP BY auction_type, source"""):
                    L.append('  auction[%-12s] %-16s %8d 行 %3d 日'
                             % (r['auction_type'], r['source'] or '-',
                                r['n'], r['d']))
            except Exception:
                pass

            # ---- 最近更新 ----
            L.append('')
            try:
                from daily_data_updater import core as _U
                st = _U.load_state()
                L.append('最近更新: 上次运行 %s / 上次成功 %s'
                         % (st.get('last_run'), st.get('last_success')))
            except Exception:
                pass

            c.close()
            self.data_txt.delete('1.0', 'end')
            self.data_txt.insert('end', '\n'.join(L))
            try:
                if hasattr(self, 'ov_labels') and 'update' in self.ov_labels:
                    self.ov_labels['update'].set(
                        '日%d%%/分%d%%/竞%d%%'
                        % (round(100.0 * len(
                            set(x for x in codes_of('daily_bars') if is_a(x)))
                            / U),
                           round(100.0 * len(
                               set(x for x in codes_of('minute_bars')
                                   if is_a(x))) / U),
                           round(100.0 * len(
                               set(x for x in codes_of('auction_data')
                                   if is_a(x))) / U)))
            except Exception:
                pass
        except Exception as e:
            self.data_txt.delete('1.0', 'end')
            self.data_txt.insert('end', '数据状态读取失败: %s' % str(e))

'''
s = s[:start] + new + s[end:]
open(p, 'w', encoding='utf-8').write(s)
import py_compile
py_compile.compile(p, doraise=True)
print('✅ GUI refresh_data 已改为三口径覆盖率 + 失败项明细')
print('✅ 语法编译通过')
