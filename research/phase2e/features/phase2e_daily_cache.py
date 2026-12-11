# -*- coding: utf-8 -*-
r"""phase2e 阶段1：构建日线缓存（只读原始仓库，缓存写入 phase2e）

只提取 521 个交易样本涉及的股票，避免全量解压。
输出：outputs/daily_cache.parquet
"""
import os
import sys
import zipfile

WS = r'D:\DeepseekHarness\股票分析投资'
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, '.pylibs'))
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
import pandas as pd

WH = r'E:\A股量化数据仓库\01_原始数据\百度网盘_2000-26.4'
DAILY_ZIP = os.path.join(WH, r'股票更新至4.30\每只股票一个文件\不复权.zip')
LEDGER = os.path.join(WS, 'research', 'phase2d', 'history_ledger')
OUT = os.path.join(WS, 'research', 'phase2e', 'outputs')
os.makedirs(OUT, exist_ok=True)

CACHE = os.path.join(OUT, 'daily_cache.parquet')


def main():
    print('=' * 80)
    print('构建日线缓存')
    print('=' * 80)

    if os.path.exists(CACHE):
        print('  已存在: %s (%.1f MB)' % (CACHE, os.path.getsize(CACHE) / 1024**2))
        return

    # 需要的股票
    m = pd.read_csv(os.path.join(LEDGER, 'recommendation_market_mapping.csv'),
                    encoding='utf-8-sig', dtype=str)
    prim = m[(m['is_primary_trade'] == 'True') & (m['mapping_status'] == 'ok')]
    codes = sorted(set(prim['stock_code']))
    print('  需要的股票: %d 只' % len(codes))

    print('  打开日线压缩包（%.2f GB）…' % (os.path.getsize(DAILY_ZIP) / 1e9))
    z = zipfile.ZipFile(DAILY_ZIP)
    names = z.namelist()
    # 建立 code -> member 映射
    code2member = {}
    for n in names:
        base = os.path.basename(n)
        if not base.endswith('.csv'):
            continue
        # 形如 000001_金玥数据.csv
        c = base.split('_')[0]
        if c.isdigit() and len(c) == 6:
            code2member[c] = n
    print('  包内股票: %d 只, 本次需要命中: %d 只'
          % (len(code2member), sum(1 for c in codes if c in code2member)))

    rows = []
    miss = []
    for i, c in enumerate(codes):
        n = code2member.get(c)
        if n is None:
            miss.append(c)
            continue
        raw = z.read(n)
        for enc in ('utf-8-sig', 'utf-8', 'gbk', 'gb18030'):
            try:
                txt = raw.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        else:
            miss.append(c)
            continue
        lines = txt.splitlines()
        if len(lines) < 2:
            miss.append(c)
            continue
        header = lines[0]
        for ln in lines[1:]:
            p = ln.split(',')
            if len(p) < 21:
                continue
            try:
                def f(i):
                    try:
                        return float(p[i]) if p[i] not in ('', None) else None
                    except (ValueError, IndexError):
                        return None
                rows.append((
                    c, p[0],          # code, date
                    f(4), f(5), f(6), f(7), f(8),   # open high low close prev_close
                    f(9), f(10),      # vol amount
                    p[14],            # is_st
                    f(15),            # 量比
                    p[20],            # 是否涨停
                    p[3],             # 所属行业
                    f(11),            # 换手率
                    f(12),            # 涨幅%
                    f(13),            # 振幅%
                    f(16), f(17), f(18), f(19),   # 3/6/10/25日涨幅
                    f(24),            # 流通市值
                    f(28), f(29), f(30),  # 5/10/20日线
                ))
            except (ValueError, IndexError):
                continue
        if (i + 1) % 50 == 0:
            print('  进度 %d/%d' % (i + 1, len(codes)), flush=True)

    z.close()
    print('  解析行数: %d' % len(rows))
    if miss:
        print('  缺失股票 %d 只: %s' % (len(miss), miss[:10]))

    df = pd.DataFrame(rows, columns=[
        'code', 'date', 'open', 'high', 'low', 'close', 'prev_close',
        'vol', 'amount', 'is_st', 'vol_ratio', 'is_limit_up',
        'industry', 'turnover', 'pct', 'amp',
        'pct3', 'pct6', 'pct10', 'pct25',
        'float_mv', 'ma5', 'ma10', 'ma20'])
    df['date'] = df['date'].astype(str).str.replace('-', '')
    print('  日期范围: %s ~ %s' % (df['date'].min(), df['date'].max()))
    df.to_parquet(CACHE, index=False)
    print('  已保存: %s (%.1f MB)' % (CACHE, os.path.getsize(CACHE) / 1024**2))

    # 打印表头帮助确认字段含义
    print('\n  原始表头（第一只股票）:')
    z = zipfile.ZipFile(DAILY_ZIP)
    raw = z.read(code2member[codes[0]]).decode('utf-8-sig')
    hdr = raw.splitlines()[0].split(',')
    for i, h in enumerate(hdr):
        print('    [%2d] %s' % (i, h))
    z.close()


if __name__ == '__main__':
    main()

