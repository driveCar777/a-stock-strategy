# -*- coding: utf-8 -*-
r"""阶段B：迁移后资产登记更新
  * 探测两个新数据集的真实内容
  * 追加到 data_inventory / data_catalog / source_registry
  * 不影响原有记录
"""
import os
import sys
import json
import datetime

WS = r'D:\DeepseekHarness\股票分析投资'
OUT = os.path.join(WS, 'data_warehouse', '00_metadata')
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, '.pylibs'))
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
import pandas as pd

NEW_SETS = [
    dict(dataset_id='DS_MIGRATED_DAILY',
         orig='D:\\A股历史日线',
         current='E:\\A股量化数据仓库\\01_raw\\D盘历史日线',
         files=26, bytes_=413929000),
    dict(dataset_id='DS_MIGRATED_DAILY2',
         orig='D:\\A股历史日线2',
         current='E:\\A股量化数据仓库\\01_raw\\D盘历史日线2',
         files=6, bytes_=495939000),
]


def main():
    print('=' * 78)
    print('阶段B：迁移后资产登记更新')
    print('=' * 78)

    # ---------- 1. 探测新数据集 ----------
    print('\n[1] 探测新数据集内容')
    probes = []
    for s in NEW_SETS:
        root = s['current']
        files = sorted(os.listdir(root))
        print('\n  【%s】%d 文件' % (s['dataset_id'], len(files)))
        total_rows = 0
        min_d = max_d = None
        cols = []
        syms = set()
        for f in files:
            p = os.path.join(root, f)
            try:
                d = pd.read_parquet(p)
            except Exception as e:
                print('    ⚠️ %s 读取失败 %s' % (f, e))
                continue
            total_rows += len(d)
            cols = list(d.columns)
            for c in ('trade_date', 'date', 'datetime'):
                if c in d.columns:
                    ds = pd.to_datetime(d[c].astype(str), errors='coerce')
                    mn, mx = ds.min(), ds.max()
                    if mn is not None and pd.notna(mn):
                        min_d = min(min_d, mn) if min_d is not None else mn
                        max_d = max(max_d, mx) if max_d is not None else mx
                    break
            for c in ('ts_code', 'code', 'symbol'):
                if c in d.columns:
                    syms |= set(d[c].dropna().astype(str).unique())
                    break
            print('    %-14s %8d 行  %d 列' % (f, len(d), len(d.columns)))
        probes.append(dict(
            dataset_id=s['dataset_id'], orig=s['orig'], current=s['current'],
            files=len(files), rows=total_rows,
            columns=';'.join(cols),
            start_date=(min_d.strftime('%Y-%m-%d') if min_d is not None else ''),
            end_date=(max_d.strftime('%Y-%m-%d') if max_d is not None else ''),
            n_symbols=len(syms),
            volume_unit='待核实',
            adjustment='unknown',
        ))
        print('    合计 %d 行, 日期 %s ~ %s, 股票 %d 只'
              % (total_rows,
                 min_d.strftime('%Y-%m-%d') if min_d is not None else '?',
                 max_d.strftime('%Y-%m-%d') if max_d is not None else '?',
                 len(syms)))
        print('    列: %s' % cols)

    # ---------- 2. 追加到 source_registry ----------
    print('\n[2] 追加 source_registry')
    sp = os.path.join(OUT, 'source_registry.csv')
    sr = pd.read_csv(sp, encoding='utf-8-sig')
    added = []
    for i, pr in enumerate(probes, start=12):
        sid = 'SRC%03d' % (len(sr) + i - 11)
        row = dict(
            source_id=sid,
            name='迁移-%s' % pr['dataset_id'],
            path=pr['current'],
            format='parquet',
            size_gb=round(pr['files'] and
                          sum(os.path.getsize(os.path.join(pr['current'], f))
                              for f in os.listdir(pr['current'])) / 1024**3, 3),
            files=pr['files'],
            coverage='%s ~ %s' % (pr['start_date'], pr['end_date']),
            period='1d',
            volume_unit='待核实',
            adjustment='unknown',
            contains_auction='否',
            status='只读（迁移副本，D盘原件保留）',
            note='阶段B从D盘复制，SHA256已校验；原始路径=%s' % pr['orig'],
        )
        sr = pd.concat([sr, pd.DataFrame([row])], ignore_index=True)
        added.append(row)
        print('  + %s %s (%d 文件)' % (sid, row['name'], row['files']))
    sr.to_csv(sp, index=False, encoding='utf-8-sig')
    print('  source_registry.csv 现有 %d 个来源' % len(sr))

    # ---------- 3. 追加到 data_inventory / data_catalog ----------
    print('\n[3] 追加 data_inventory / data_catalog')
    ip = os.path.join(OUT, 'data_inventory.csv')
    cp = os.path.join(OUT, 'data_catalog.csv')
    inv = pd.read_csv(ip, encoding='utf-8-sig')
    cat = pd.read_csv(cp, encoding='utf-8-sig')
    n0 = len(inv)
    new_rows = []
    for pr in probes:
        root = pr['current']
        for f in sorted(os.listdir(root)):
            full = os.path.join(root, f)
            new_rows.append(dict(
                layer='01_raw',
                root='E:/A股量化数据仓库',
                path=full.replace('\\', '/'),
                file_name=f,
                ext='.parquet',
                size_bytes=os.path.getsize(full),
                data_type='migrated_daily',
                category='market_daily',
                period='1d',
                source=pr['dataset_id'],
                start_date=pr['start_date'],
                end_date=pr['end_date'],
                n_symbols=pr['n_symbols'],
                rows=None, cols=None,
                columns=pr['columns'],
                current_usage='待数据价值评估',
                suggested_layer='01_raw',
                migrate_status='migrated_from_D',
                orig_source_path=pr['orig'],
                sha256_verified='True',
            ))
    newdf = pd.DataFrame(new_rows)
    inv2 = pd.concat([inv, newdf], ignore_index=True)
    inv2.to_csv(ip, index=False, encoding='utf-8-sig')
    print('  data_inventory.csv: %d -> %d 行' % (n0, len(inv2)))

    # data_catalog
    n0 = len(cat)
    cat_new = newdf.copy()
    cat_new['dataset_id'] = [
        'DS%05d' % (len(cat) + i + 1) for i in range(len(cat_new))]
    for c in cat.columns:
        if c not in cat_new.columns:
            cat_new[c] = ''
    cat2 = pd.concat([cat, cat_new[cat.columns]], ignore_index=True)
    cat2.to_csv(cp, index=False, encoding='utf-8-sig')
    print('  data_catalog.csv: %d -> %d 行' % (n0, len(cat2)))

    # ---------- 4. 保存探测结果 ----------
    pp = os.path.join(OUT, 'migration', 'migrated_dataset_probe.json')
    with open(pp, 'w', encoding='utf-8') as f:
        json.dump(dict(
            probed_at=datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            datasets=probes), f, ensure_ascii=False, indent=1)
    print('\n[4] 探测结果: %s' % pp)

    print('\n' + '=' * 78)
    print('登记更新完成')
    print('=' * 78)
    for pr in probes:
        print('  %-20s %d 文件 %d 行 %s~%s (%d 股票)'
              % (pr['dataset_id'], pr['files'], pr['rows'],
                 pr['start_date'], pr['end_date'], pr['n_symbols']))


if __name__ == '__main__':
    main()
