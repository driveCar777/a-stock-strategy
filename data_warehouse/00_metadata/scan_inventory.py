# -*- coding: utf-8 -*-
r"""阶段A：只读数据资产盘点

严格只读：
  * 不复制、不移动、不重命名、不解压、不删除、不覆盖任何现有文件
  * 仅读取文件元数据与少量样本内容

输出：
  data_inventory.csv      完整资产清单
  inventory_summary.md    盘点摘要
"""
import os
import sys
import json
import hashlib
import datetime

WS = r'D:\DeepseekHarness\股票分析投资'
OUT = os.path.join(WS, 'data_warehouse', '00_metadata')
os.makedirs(OUT, exist_ok=True)

sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, '.pylibs'))
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
import pandas as pd

ROOTS = [
    ('E:/A股数据', r'E:\A股数据', 'production_market'),
    ('D:/A股历史日线', r'D:\A股历史日线', 'history_daily'),
    ('D:/A股历史日线2', r'D:\A股历史日线2', 'history_daily2'),
    ('D:/DeepseekHarness/股票分析投资/research', os.path.join(WS, 'research'),
     'research'),
    ('D:/DeepseekHarness/股票分析投资/stock_strategy',
     os.path.join(WS, 'stock_strategy'), 'production_code'),
    ('D:/DeepseekHarness/股票分析投资_versions',
     r'D:\DeepseekHarness\股票分析投资_versions', 'versions'),
]

WAREHOUSE = r'E:\A股量化数据仓库'
WH_MANIFEST = os.path.join(WAREHOUSE, '02_数据资产清单', '文件清单.csv')
WH_ZIPS = os.path.join(WAREHOUSE, '02_数据资产清单', 'zip_contents.csv')

PROBE_EXT = {'.parquet', '.csv', '.json', '.db', '.sqlite', '.feather'}
SKIP_DIRS = {'.pylibs', '__pycache__', '.git', 'node_modules', '_data_cache'}


def sha256_file(p, limit=None):
    h = hashlib.sha256()
    try:
        with open(p, 'rb') as f:
            while True:
                b = f.read(1 << 20)
                if not b:
                    break
                h.update(b)
                if limit and f.tell() > limit:
                    break
    except Exception:
        return None
    return h.hexdigest()


def probe_parquet(p):
    try:
        df = pd.read_parquet(p)
    except Exception as e:
        return dict(probe_error=str(e)[:120])
    info = dict(rows=len(df), cols=len(df.columns),
                columns=';'.join(list(df.columns)[:20]))
    for c in ('trade_date', 'date', 'trade_time', 'datetime', 'dt'):
        if c in df.columns:
            try:
                ds = pd.to_datetime(df[c]).dt.strftime('%Y%m%d')
                info['start_date'] = str(ds.min())
                info['end_date'] = str(ds.max())
            except Exception:
                pass
            break
    for c in ('ts_code', 'code', 'symbol'):
        if c in df.columns:
            info['n_symbols'] = int(df[c].nunique())
            info['symbol_sample'] = str(df[c].dropna().iloc[0]) \
                if len(df[c].dropna()) else ''
            break
    return info


def probe_csv(p):
    try:
        df = pd.read_csv(p, encoding='utf-8-sig', nrows=3)
    except Exception:
        try:
            df = pd.read_csv(p, encoding='gbk', nrows=3)
        except Exception as e:
            return dict(probe_error=str(e)[:120])
    try:
        with open(p, 'rb') as f:
            n = sum(1 for _ in f) - 1
    except Exception:
        n = None
    info = dict(rows=n, cols=len(df.columns),
                columns=';'.join(list(df.columns)[:20]))
    for c in ('trade_date', 'date', 'datetime'):
        if c in df.columns:
            info['start_date'] = str(df[c].iloc[0])
            break
    return info


def classify(path, rel):
    r = rel.lower()
    f = os.path.basename(rel).lower()
    if 'research' in r:
        if 'phase2d' in r:
            return 'research_p2d'
        if 'phase2e' in r:
            if 'future_ledger' in r:
                return 'advisor_tracking'
            if 'backtest' in r:
                return 'research_backtest'
            if 'features' in r:
                return 'research_features'
            if 'models' in r:
                return 'research_models'
            if 'validation' in r:
                return 'research_validation'
            if 'outputs' in r:
                return 'research_outputs'
            return 'research_phase2e'
        if 'account_sim' in r:
            return 'research_account'
        if 'baseline_registry' in r:
            return 'research_baseline'
        if 'p2_future_schema' in r:
            return 'research_schema'
        return 'research_other'
    if 'stock_strategy' in r:
        return 'production_code'
    if 'versions' in r:
        return 'version_backup'
    if 'auction' in f or 'auction' in r:
        return 'market_auction'
    if '1min' in r or 'min' in f:
        return 'market_minute'
    if 'daily' in r or '日线' in r or '1d' in f:
        return 'market_daily'
    return 'market_other'


def period_of(rel):
    r = rel.lower()
    if '1min' in r or '1m_' in r or '1m.' in r:
        return '1min'
    if '5min' in r or '5m_' in r:
        return '5min'
    if '15min' in r or '15m' in r:
        return '15min'
    if '30min' in r or '30m' in r:
        return '30min'
    if '60min' in r or '60m' in r:
        return '60min'
    if 'daily' in r or '日线' in r or '1d' in r:
        return '1d'
    return ''


def main():
    print('=' * 84)
    print('阶段A：只读数据资产盘点')
    print('=' * 84)
    rows = []

    # ---------- 1. 仓库 zip（用现成清单，不扫 270GB）----------
    print('\n[1] 数据仓库 zip 清单（复用仓库自带 manifest）')
    try:
        wl = pd.read_csv(WH_MANIFEST, encoding='utf-8-sig')
        print('  文件清单.csv: %d 行' % len(wl))
        wh_rows = []
        for _, r in wl.iterrows():
            rel = str(r['relative_path'])
            wh_rows.append(dict(
                layer='01_raw_warehouse',
                root='E:/A股量化数据仓库',
                path='E:/A股量化数据仓库/' + rel,
                file_name=str(r['file_name']),
                ext=str(r['ext']),
                size_bytes=int(r['size_bytes']) if pd.notna(r['size_bytes']) else None,
                data_type=str(r.get('data_type', '')),
                category=('market_daily' if '日线' in rel or 'daily' in rel.lower()
                          else 'market_minute' if '分时' in rel or 'min' in rel.lower()
                          else 'other'),
                period=period_of(rel),
                source='百度网盘_2000-26.4',
                probe_note='zip未解压，清单来自仓库manifest',
                current_usage='历史研究数据源',
                suggested_layer='01_raw',
            ))
        rows.extend(wh_rows)
        print('  zip 条目已登记: %d' % len(wh_rows))
        # data_type 分布
        print('\n  data_type 分布:')
        for k, v in wl['data_type'].value_counts().head(15).items():
            print('    %-40s %d' % (str(k)[:40], v))
        print('\n  top_dir 分布:')
        for k, v in wl['top_dir'].value_counts().head(15).items():
            print('    %-40s %d' % (str(k)[:40], v))
    except Exception as e:
        print('  ⚠️ 仓库清单读取失败: %s' % e)

    # ---------- 2. 各目录文件 ----------
    print('\n[2] 扫描本地目录')
    for label, root, cat in ROOTS:
        if not os.path.isdir(root):
            print('  ⚠️ 跳过不存在: %s' % root)
            continue
        n = 0
        probed = 0
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
            for fn in filenames:
                full = os.path.join(dirpath, fn)
                try:
                    rel = os.path.relpath(full, WS).replace('\\', '/')
                except ValueError:
                    # 跨盘符：用 root 标签 + 相对 root 的路径
                    rel = label + '/' + os.path.relpath(full, root).replace('\\', '/')
                ext = os.path.splitext(fn)[1].lower()
                try:
                    st = os.stat(full)
                except Exception:
                    continue
                info = {}
                # 探测：小目录全探，大目录抽样
                big = cat == 'production_market' and '1min_全市场' in full
                if ext in PROBE_EXT and (not big or probed < 8):
                    if ext == '.parquet':
                        info = probe_parquet(full)
                        probed += 1
                    elif ext == '.csv':
                        info = probe_csv(full)
                        probed += 1
                rows.append(dict(
                    layer='01_raw' if not rel.startswith('research')
                    else '04_research',
                    root=label,
                    path=rel,
                    file_name=fn,
                    ext=ext,
                    size_bytes=st.st_size,
                    data_type=cat,
                    category=classify(full, rel),
                    period=period_of(rel),
                    source=label,
                    mtime=datetime.datetime.fromtimestamp(st.st_mtime)
                    .strftime('%Y-%m-%d %H:%M:%S'),
                    probe_note=('sampled' if big else ''),
                    **info))
                n += 1
        print('  %-42s %6d 文件, 探测 %d' % (label, n, probed))

    # ---------- 3. 输出 ----------
    df = pd.DataFrame(rows)
    p = os.path.join(OUT, 'data_inventory_raw.csv')
    df.to_csv(p, index=False, encoding='utf-8-sig')
    print('\n[3] 原始清单: %s (%d 行)' % (p, len(df)))

    # 汇总
    print('\n' + '=' * 84)
    print('盘点汇总')
    print('=' * 84)
    print('\n  按 root:')
    for k, g in df.groupby('root'):
        print('    %-42s %6d 文件  %8.1f MB'
              % (k, len(g), g['size_bytes'].sum() / 1024**2))
    print('\n  按 category:')
    for k, g in df.groupby('category'):
        print('    %-24s %6d 文件  %8.1f MB'
              % (k, len(g), g['size_bytes'].sum() / 1024**2))
    print('\n  按 ext:')
    for k, g in df.groupby('ext'):
        print('    %-12s %6d 文件  %8.1f MB'
              % (k, len(g), g['size_bytes'].sum() / 1024**2))

    # 数据覆盖范围（有探测结果的）
    print('\n  有日期范围探测的文件（样本）:')
    sub = df[df['start_date'].notna() & df['end_date'].notna()] \
        if 'start_date' in df.columns else pd.DataFrame()
    if len(sub):
        g = sub.groupby('root').agg(
            n=('path', 'count'),
            min_start=('start_date', 'min'),
            max_end=('end_date', 'max'),
            max_symbols=('n_symbols', 'max'))
        print(g.to_string())

    # 保存汇总
    sm = os.path.join(OUT, 'inventory_summary.md')
    with open(sm, 'w', encoding='utf-8') as f:
        f.write('# 数据资产盘点摘要（阶段A 只读）\n\n')
        f.write('生成时间：%s\n\n' % datetime.datetime.now()
                .strftime('%Y-%m-%d %H:%M:%S'))
        f.write('**只读审计：未复制/移动/重命名/解压/删除/覆盖任何文件**\n\n')
        f.write('## 总量\n\n')
        f.write('| 根目录 | 文件数 | 大小(MB) |\n|---|---:|---:|\n')
        for k, g in df.groupby('root'):
            f.write('| %s | %d | %.1f |\n'
                    % (k, len(g), g['size_bytes'].sum() / 1024**2))
        f.write('\n## 按分类\n\n| 分类 | 文件数 | 大小(MB) |\n|---|---:|---:|\n')
        for k, g in df.groupby('category'):
            f.write('| %s | %d | %.1f |\n'
                    % (k, len(g), g['size_bytes'].sum() / 1024**2))
        f.write('\n## 按扩展名\n\n| 扩展名 | 文件数 | 大小(MB) |\n|---|---:|---:|\n')
        for k, g in df.groupby('ext'):
            f.write('| %s | %d | %.1f |\n'
                    % (k, len(g), g['size_bytes'].sum() / 1024**2))
    print('\n  摘要: %s' % sm)


if __name__ == '__main__':
    main()

