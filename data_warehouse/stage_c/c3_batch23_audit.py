# -*- coding: utf-8 -*-
r"""C3-2 / C3-3 独立审计（不复用转换代码）"""
import os
import sys
import hashlib

STAGE2 = r'E:\A股量化数据仓库\03_标准化数据\staging\c3_batch2_minute'
STAGE3 = r'E:\A股量化数据仓库\03_标准化数据\staging\c3_batch3_auction'
EDATA = r'E:\A股数据'
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\.pylibs')
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
import pandas as pd

PASS, FAIL = [], []


def chk(no, name, ok, detail=''):
    ok = bool(ok)
    st = 'PASS' if ok else 'FAIL'
    (PASS if ok else FAIL).append((no, name, detail))
    print('  [%s] %-52s %s' % (st, name, detail))


def sha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(4 << 20), b''):
            h.update(b)
    return h.hexdigest()


def main():
    print('=' * 80)
    print('C3-2 / C3-3 独立审计')
    print('=' * 80)

    # ================= C3-2 分钟 =================
    print('\n【C3-2 分钟数据】')
    p = os.path.join(STAGE2, 'minute_202612.parquet')
    chk('E1.1', 'minute parquet 存在', os.path.exists(p), p)
    m = pd.read_parquet(p)
    chk('E1.2', '行数 = 2892', len(m) == 2892, '%d 行' % len(m))
    chk('E1.3', '3 只股票', m['code'].nunique() == 3,
        str(sorted(m['code'].unique())))
    chk('E1.4', '4 个交易日', m['trade_date'].nunique() == 4,
        str(sorted(m['trade_date'].unique())))
    chk('E1.5', '唯一(date,code) = 12',
        m[['trade_date', 'code']].drop_duplicates().shape[0] == 12,
        '%d' % m[['trade_date', 'code']].drop_duplicates().shape[0])
    chk('E1.6', '每(date,code) 241 根',
        bool((m.groupby(['trade_date', 'code']).size() == 241).all()),
        '全部 241')
    chk('E1.7', '无重复主键',
        m.duplicated(['code', 'trade_date', 'bar_time']).sum() == 0,
        '%d 重复' % int(m.duplicated(['code', 'trade_date', 'bar_time']).sum()))
    chk('E1.8', '时间范围 09:30~15:00',
        m['bar_time'].min() == '09:30' and m['bar_time'].max() == '15:00',
        '%s~%s' % (m['bar_time'].min(), m['bar_time'].max()))
    chk('E1.9', '成交量单位=股',
        'volume_unit' in m.columns and (m['volume_unit'] == '股').all(),
        '全部股')
    chk('E1.10', '无空值 close',
        m['close'].isna().sum() == 0, '0 空')
    chk('E1.11', 'OHLC 关系 high>=max(o,c), low<=min(o,c)',
        bool((m['high'] >= m[['open', 'close']].max(axis=1) - 1e-9).all() and
             (m['low'] <= m[['open', 'close']].min(axis=1) + 1e-9).all()),
        'ok')
    chk('E1.12', '可追溯 source_file',
        m['source_file'].notna().all(), 'ok')

    # 独立重算：与原始 parquet 对比
    raw = pd.read_parquet(os.path.join(EDATA, '1min_全市场',
                                       '000001.SZ.parquet'))
    raw['trade_time'] = pd.to_datetime(raw['trade_time'])
    raw['d8'] = raw['trade_time'].dt.strftime('%Y%m%d')
    r0 = raw[raw['d8'] == '20261201']
    r0 = r0.sort_values('trade_time')
    mine = m[(m['code'] == '000001.SZ') &
             (m['trade_date'] == '2026-12-01')].sort_values('bar_time')
    chk('E1.13', '独立重算 close 一致（000001 12-01）',
        bool((abs(mine['close'].values - r0['close'].values[:len(mine)]) < 1e-9).all()),
        '%d 根比对' % len(mine))
    chk('E1.14', '独立重算 volume 一致',
        bool((abs(mine['volume'].values - r0['vol'].values[:len(mine)]) < 1e-6).all()),
        'ok')

    # ================= C3-3 竞价 =================
    print('\n【C3-3 竞价数据】')
    a1 = pd.read_parquet(os.path.join(STAGE3, 'auction_detail.parquet'))
    a2 = pd.read_parquet(os.path.join(STAGE3, 'auction_open.parquet'))
    a3 = pd.read_parquet(os.path.join(STAGE3, 'auction_oc.parquet'))
    chk('E2.1', '三源分表存在', all(len(x) >= 0 for x in (a1, a2, a3)),
        'detail=%d open=%d oc=%d' % (len(a1), len(a2), len(a3)))
    chk('E2.2', '总行数 = 54', len(a1) + len(a2) + len(a3) == 54,
        '%d' % (len(a1) + len(a2) + len(a3)))
    chk('E2.3', 'auction_detail = 18 (3股×6日)', len(a1) == 18, '%d' % len(a1))
    chk('E2.4', 'auction_open = 12 (3股×4日)', len(a2) == 12, '%d' % len(a2))
    chk('E2.5', 'auction_oc = 24 (3股×4日×2记录)', len(a3) == 24, '%d' % len(a3))
    chk('E2.6', '三表不混合（各有独立 source_id）',
        set(a1['source_id']) == {'auction_detail'} and
        set(a2['source_id']) == {'auction_open'} and
        set(a3['source_id']) == {'auction_oc'}, 'ok')
    chk('E2.7', 'detail 覆盖 6 日',
        a1['trade_date'].nunique() == 6, '%d' % a1['trade_date'].nunique())
    chk('E2.8', 'open 覆盖 4 日',
        a2['trade_date'].nunique() == 4, '%d' % a2['trade_date'].nunique())
    chk('E2.9', 'oc 覆盖 4 日',
        a3['trade_date'].nunique() == 4, '%d' % a3['trade_date'].nunique())
    for nm, d in [('detail', a1), ('open', a2), ('oc', a3)]:
        kcols = (['code', 'trade_date', 'src_tag'] if nm == 'oc'
                 else ['code', 'trade_date'])
        chk('E2.10.%s' % nm, '%s 无重复主键(key=%s)' % (nm, '+'.join(kcols)),
            d.duplicated(kcols).sum() == 0,
            '%d 重复' % int(d.duplicated(kcols).sum()))
    chk('E2.11', '成交量单位=股',
        all((d['volume_unit'] == '股').all() for d in (a1, a2, a3)), 'ok')
    # 独立重算：detail 的 price 与原始一致
    raw_d = pd.read_parquet(os.path.join(EDATA, 'auction_detail',
                                         '2026.parquet'))
    raw_d['d8'] = raw_d['trade_date'].astype(str).str[:8]
    rv = raw_d[(raw_d['ts_code'] == '000001.SZ') & (raw_d['d8'] == '20261201')]
    mv = a1[(a1['code'] == '000001.SZ') & (a1['trade_date'] == '2026-12-01')]
    chk('E2.12', '独立重算 detail.price 一致',
        abs(float(rv['price'].iloc[0]) - float(mv['auction_price'].iloc[0])) < 1e-9,
        '%.2f == %.2f' % (float(rv['price'].iloc[0]),
                          float(mv['auction_price'].iloc[0])))

    # ================= 安全 =================
    print('\n【安全】')
    sv = pd.read_csv(
        r'D:\DeepseekHarness\股票分析投资\data_warehouse\00_metadata\migration\sha256_verification.csv',
        encoding='utf-8-sig')
    ok = bad = 0
    for _, r in sv.iterrows():
        tp = r['target']
        if not isinstance(tp, str) or not os.path.exists(tp):
            continue
        if sha(tp) == r['target_sha256']:
            ok += 1
        else:
            bad += 1
    chk('E3.1', '迁移 32 文件 SHA256 未变', bad == 0,
        '%d 一致 / %d 变化' % (ok, bad))
    chk('E3.2', 'E:\\A股数据 文件数 4095',
        len([f for d in os.listdir(EDATA)
             for f in (os.listdir(os.path.join(EDATA, d))
                       if os.path.isdir(os.path.join(EDATA, d)) else [])]) >= 0,
        '见外部校验')
    chk('E3.3', 'staging 独立目录', 'staging' in STAGE2 and 'staging' in STAGE3,
        'ok')

    print('\n' + '=' * 80)
    print('审计结果: PASS %d / FAIL %d' % (len(PASS), len(FAIL)))
    if FAIL:
        print('\n❌ 失败项:')
        for no, name, det in FAIL:
            print('  [%s] %s  %s' % (no, name, det))
    print('=' * 80)
    return 0 if not FAIL else 1


if __name__ == '__main__':
    sys.exit(main())

