# -*- coding: utf-8 -*-
r"""任务5：GUI 数据管理页分别展示日线/分钟/竞价覆盖率

替换 refresh_data() 为覆盖率看板：
  * 每类：覆盖股票数 / 宇宙 / 覆盖率 / 日期范围 / 行数
  * 缺口提示
"""
import os

ROOT = r'D:\DeepseekHarness\股票分析投资'
p = os.path.join(ROOT, 'wechat_gui_v2.py')
s = open(p, encoding='utf-8').read()

old_start = s.index('    def refresh_data(self):')
old_end = s.index('    # ==================== 录入推荐 ====================')

new = '''    def refresh_data(self):
        """数据管理：分别展示日线/分钟/竞价覆盖率"""
        try:
            import sqlite3 as _sq
            from advisor_decision import app_services as _AS
            c = _sq.connect(_AS.DB, timeout=30)
            c.row_factory = _sq.Row

            # 股票宇宙：1min 文件 + 竞价 + 日线 + 分钟 并集
            universe = set()
            d1 = r'E:\\A股数据\\1min_全市场'
            try:
                if os.path.isdir(d1):
                    universe |= set(f.replace('.parquet', '')
                                    for f in os.listdir(d1)
                                    if f.endswith('.parquet'))
            except Exception:
                pass
            for t in ('auction_data', 'daily_bars', 'minute_bars'):
                try:
                    universe |= set(r[0] for r in c.execute(
                        'SELECT DISTINCT ts_code FROM %s' % t))
                except Exception:
                    pass
            U = max(1, len(universe))

            lines = []
            lines.append('=' * 66)
            lines.append('数据覆盖率看板   %s'
                         % datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
            lines.append('股票宇宙: %d 只（1min文件 ∪ 竞价 ∪ 日线 ∪ 分钟）' % U)
            lines.append('=' * 66)
            lines.append('')
            lines.append('%-10s %8s %8s %9s  %-23s %s'
                         % ('数据类型', '覆盖股票', '宇宙', '覆盖率',
                            '日期范围', '行数'))
            lines.append('-' * 66)

            def stat(table, where='1=1'):
                try:
                    r = c.execute(
                        'SELECT COUNT(DISTINCT ts_code),'
                        'MIN(trade_date),MAX(trade_date),COUNT(*) '
                        'FROM %s WHERE %s' % (table, where)).fetchone()
                    return dict(stocks=r[0] or 0, min=r[1], max=r[2],
                                rows=r[3] or 0)
                except Exception as e:
                    return dict(error=str(e)[:60])

            specs = [
                ('日线', 'daily_bars'),
                ('分钟', 'minute_bars'),
                ('竞价', 'auction_data'),
            ]
            cov = {}
            for label, table in specs:
                d = stat(table)
                cov[label] = d
                if 'error' in d:
                    lines.append('%-10s %s' % (label, d['error']))
                    continue
                rate = 100.0 * d['stocks'] / U
                lines.append('%-10s %8d %8d %8.2f%%  %-23s %d'
                             % (label, d['stocks'], U, rate,
                                '%s ~ %s' % (d['min'] or '-', d['max'] or '-'),
                                d['rows']))
            lines.append('-' * 66)
            lines.append('')

            # 缺口提示
            lines.append('缺口提示:')
            for label, d in cov.items():
                if 'error' in d:
                    continue
                miss = U - d['stocks']
                if miss > 0:
                    lines.append('  %s: 缺 %d 只股票未覆盖' % (label, miss))
                else:
                    lines.append('  %s: 全覆盖 ✅' % label)

            # 按来源细分
            lines.append('')
            lines.append('日线来源细分:')
            try:
                for r in c.execute("""SELECT source, COUNT(*) n,
                    COUNT(DISTINCT ts_code) s FROM daily_bars
                    GROUP BY source ORDER BY n DESC"""):
                    lines.append('  %-28s %7d 行  %4d 股'
                                 % (r['source'], r['n'], r['s']))
            except Exception:
                pass

            lines.append('')
            lines.append('分钟/竞价来源细分:')
            try:
                for r in c.execute("""SELECT source, COUNT(*) n,
                    COUNT(DISTINCT ts_code) s FROM minute_bars
                    GROUP BY source"""):
                    lines.append('  minute %-22s %7d 行  %4d 股'
                                 % (r['source'], r['n'], r['s']))
                for r in c.execute("""SELECT auction_type, source, COUNT(*) n,
                    COUNT(DISTINCT ts_code) s FROM auction_data
                    GROUP BY auction_type, source"""):
                    lines.append('  auction[%s] %-14s %7d 行  %4d 股'
                                 % (r['auction_type'], r['source'] or '-',
                                    r['n'], r['s']))
            except Exception:
                pass

            # 补数队列
            lines.append('')
            lines.append('补数队列:')
            try:
                for r in c.execute("""SELECT priority, data_type, status,
                    COUNT(*) n FROM backfill_queue
                    GROUP BY priority, data_type, status
                    ORDER BY priority, data_type"""):
                    lines.append('  %-3s %-8s %-20s %d'
                                 % (r['priority'], r['data_type'],
                                    r['status'], r['n']))
            except Exception:
                pass

            lines.append('')
            lines.append('最近一次数据更新:')
            try:
                from daily_data_updater import core as _U
                st = _U.load_state()
                lines.append('  上次运行: %s' % st.get('last_run'))
                lines.append('  上次成功: %s' % st.get('last_success'))
            except Exception as e:
                lines.append('  读取失败: %s' % str(e)[:50])

            c.close()
            self.data_txt.delete('1.0', 'end')
            self.data_txt.insert('end', '\\n'.join(lines))
            # 同步更新总览卡
            try:
                if hasattr(self, 'ov_labels') and 'update' in self.ov_labels:
                    self.ov_labels['update'].set(
                        '日%d/分%d/竞%d'
                        % (cov['日线']['stocks'], cov['分钟']['stocks'],
                           cov['竞价']['stocks']))
            except Exception:
                pass
        except Exception as e:
            self.data_txt.delete('1.0', 'end')
            self.data_txt.insert('end', '数据状态读取失败: %s' % str(e))

'''

s = s[:old_start] + new + s[old_end:]
open(p, 'w', encoding='utf-8').write(s)
print('✅ refresh_data 已替换为覆盖率看板')

# 验证语法
import py_compile
py_compile.compile(p, doraise=True)
print('✅ 语法编译通过')
