# -*- coding: utf-8 -*-
"""第一阶段：交易日历建设（候选，非官方）

来源：
  1. D:\A股历史日线\*.parquet        2000-2025 日线
  2. D:\A股历史日线2\*.parquet       2020-2025 分钟衍生日线
  3. E:\A股数据\1min_全市场\*.parquet 2026 分钟
  4. D:\BaiduNetdiskDownload\...\1分钟_按月归档  目录名（2000-06 ~ 2026-01）

产出：
  reports/audit/trading_calendar.csv
  reports/audit/calendar_conflicts.csv
  reports/audit/calendar_audit.md

重要：本日历为**候选数据**，非交易所官方发布，标记 confidence 字段。
"""
import os
import sys
import glob
import csv
import datetime
from collections import defaultdict

ROOT = r'D:\DeepseekHarness\股票分析投资'
OUT = os.path.join(ROOT, 'reports', 'audit')
os.makedirs(OUT, exist_ok=True)
sys.path.insert(0, r'C:/Users/<USER>\.pylibs')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\.pylibs')
import pandas as pd

HOLIDAY_HINT = {
    # 仅用于交叉核对，不作为最终判定
}


def dates_from_daily(pattern, label, tcol='date'):
    """从日线/分钟 parquet 提取唯一交易日"""
    out = {}
    files = sorted(glob.glob(pattern))
    print('  %-22s %d 个文件' % (label, len(files)))
    for i, f in enumerate(files):
        try:
            df = pd.read_parquet(f, columns=[tcol])
            s = df[tcol].astype(str).str.replace('-', '', regex=False).str[:8]
            for d in s.unique():
                if len(d) == 8 and d.isdigit():
                    out.setdefault(d, set()).add(label)
        except Exception as e:
            print('    跳过 %s: %s' % (os.path.basename(f), str(e)[:50]))
    print('    提取到 %d 个交易日' % len(out))
    return out


def dates_from_minute_dir():
    """从按月归档目录名提取交易日"""
    base = (r'D:\BaiduNetdiskDownload\【8】A股分钟+日频量价数据历史数据2000-26.4月'
            r'【日更至今的店铺内也有】\A股_分时数据_沪深\1分钟_按月归档')
    out = {}
    if not os.path.isdir(base):
        print('  按月归档目录不存在')
        return out
    months = sorted(os.listdir(base))
    print('  按月归档 %d 个月目录' % len(months))
    for m in months:
        md = os.path.join(base, m)
        if not os.path.isdir(md):
            continue
        for fn in os.listdir(md):
            if fn.endswith('_1min.zip'):
                d = fn.split('_')[0]
                if len(d) == 8 and d.isdigit():
                    out.setdefault(d, set()).add('monthly_zip')
    return out


def main():
    print('=' * 78)
    print('交易日历建设')
    print('=' * 78)

    sources = {}
    print('\n[1] 从各数据源提取交易日')
    sources['daily'] = dates_from_daily(
        os.path.join(r'D:\A股历史日线', '*.parquet'), 'daily')
    sources['daily2'] = dates_from_daily(
        os.path.join(r'D:\A股历史日线2', '*.parquet'), 'daily2')
    sources['minute2026'] = dates_from_daily(
        os.path.join(r'E:\A股数据\1min_全市场', '*.parquet'), 'minute2026',
        tcol='trade_time')
    sources['monthly_zip'] = dates_from_minute_dir()

    # 合并
    all_dates = set()
    for s in sources.values():
        all_dates |= set(s.keys())
    print('\n  各源交易日数量:')
    for k, v in sources.items():
        print('    %-14s %5d 天' % (k, len(v)))

    # 投票
    rows = []
    confirmed = 0
    candidate = 0
    for d in sorted(all_dates):
        votes = {}
        for k, v in sources.items():
            if d in v:
                votes[k] = 1
        n = len(votes)
        try:
            dt = datetime.datetime.strptime(d, '%Y%m%d').date()
            wd = dt.weekday()
        except ValueError:
            wd = -1
        # 置信度
        if n >= 2:
            conf = 'high'
            confirmed += 1
        else:
            conf = 'candidate'
            candidate += 1
        # 是否周末（周末一定是异常）
        weekend = wd >= 5
        rows.append(dict(trade_date=d, year=d[:4], weekday=wd,
                         n_sources=n, sources='|'.join(sorted(votes)),
                         confidence=conf + ('_WEEKEND' if weekend else '')))
    print('\n  合并后交易日: %d 天（高置信 %d，单源候选 %d）' % (len(rows), confirmed, candidate))

    # 冲突：某源有、另一源没有（在重叠年份内）
    print('\n[2] 交叉核对冲突')
    conflicts = []
    # 只在同一时间范围内比较
    ranges = {}
    for k, v in sources.items():
        if v:
            ds = sorted(v.keys())
            ranges[k] = (ds[0], ds[-1])
            print('    %-14s %s ~ %s' % (k, ds[0], ds[-1]))
    names = list(sources.keys())
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            a, b = names[i], names[j]
            if not sources[a] or not sources[b]:
                continue
            lo = max(ranges[a][0], ranges[b][0])
            hi = min(ranges[a][1], ranges[b][1])
            only_a = sorted(d for d in sources[a] if lo <= d <= hi and d not in sources[b])
            only_b = sorted(d for d in sources[b] if lo <= d <= hi and d not in sources[a])
            if only_a or only_b:
                conflicts.append(dict(pair='%s vs %s' % (a, b), range='%s~%s' % (lo, hi),
                                      only_a=len(only_a), only_b=len(only_b),
                                      sample_a=','.join(only_a[:5]),
                                      sample_b=','.join(only_b[:5])))
                print('    %s vs %s: 仅前者 %d，仅后者 %d' % (a, b, len(only_a), len(only_b)))

    # 输出日历
    p1 = os.path.join(OUT, 'trading_calendar.csv')
    with open(p1, 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print('\n已生成: %s（%d 行）' % (p1, len(rows)))

    # 输出冲突
    p2 = os.path.join(OUT, 'calendar_conflicts.csv')
    with open(p2, 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.writer(f)
        w.writerow(['pair', 'overlap_range', 'only_first', 'only_second',
                    'sample_only_first', 'sample_only_second'])
        for c in conflicts:
            w.writerow([c['pair'], c['range'], c['only_a'], c['only_b'],
                        c['sample_a'], c['sample_b']])
    print('已生成: %s（%d 组冲突）' % (p2, len(conflicts)))

    # 按年统计
    print('\n[3] 按年份统计')
    by_year = defaultdict(int)
    for r in rows:
        by_year[r['year']] += 1
    for y in sorted(by_year):
        print('    %s: %d 天' % (y, by_year[y]))

    # 写 audit md
    md = ['# 交易日历审计报告\n',
          '生成时间：%s\n' % datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
          '## 重要声明\n',
          '**本日历为候选数据（candidate），不是交易所官方发布。**\n',
          '`trade_cal` 接口无权限（`api not purchased`），无法获得官方交易日历。\n',
          '因此本日历通过本地数据反推，并用多源投票标记置信度。\n',
          '## 数据来源\n']
    for k, v in sources.items():
        if v:
            ds = sorted(v.keys())
            md.append('- `%s`：%d 个交易日（%s ~ %s）' % (k, len(v), ds[0], ds[-1]))
    md.append('')
    md.append('## 合并结果\n')
    md.append('| 指标 | 数值 |\n|---|---|')
    md.append('| 总交易日 | %d |' % len(rows))
    md.append('| 多源确认（confidence=high） | %d |' % confirmed)
    md.append('| 单源候选（confidence=candidate） | %d |' % candidate)
    md.append('')
    md.append('## 按年份\n')
    md.append('| 年份 | 交易日数 |\n|---|---|')
    for y in sorted(by_year):
        md.append('| %s | %d |' % (y, by_year[y]))
    md.append('')
    md.append('## 交叉核对冲突\n')
    if conflicts:
        md.append('| 数据源对 | 重叠区间 | 仅前者 | 仅后者 | 样例 |\n|---|---|---|---|---|')
        for c in conflicts:
            md.append('| %s | %s | %d | %d | %s / %s |'
                      % (c['pair'], c['range'], c['only_a'], c['only_b'],
                         c['sample_a'][:40] or '-', c['sample_b'][:40] or '-'))
    else:
        md.append('无冲突。\n')
    md.append('')
    md.append('## 无法确认的事项\n')
    md.append('1. **是否包含全部法定交易日**：无官方日历，无法证明没有遗漏')
    md.append('2. **临时休市**（如特殊事件）无法识别')
    md.append('3. **2026 年数据**只到 12-04（`1min_全市场`），之后日期无法确认')
    md.append('4. **2000 年之前**无数据，无法覆盖')
    with open(os.path.join(OUT, 'calendar_audit.md'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(md))
    print('已生成: calendar_audit.md')


if __name__ == '__main__':
    main()
