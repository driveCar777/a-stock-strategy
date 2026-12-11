# -*- coding: utf-8 -*-
r"""C3-4a：auction_oc 逻辑视图（保留完整底表，不物理拆分）

底表主键: (code, trade_date, src_tag)
视图1: auction_open_view  -> src_tag = stk_auction_o
视图2: auction_close_view -> src_tag = stk_auction_c
"""
import os
import sys
import json
import datetime

STAGE3 = r'E:\A股量化数据仓库\03_标准化数据\staging\c3_batch3_auction'
VIEWS = os.path.join(STAGE3, 'views')
os.makedirs(VIEWS, exist_ok=True)
AUD = r'E:\A股量化数据仓库\06_备份与校验\stage_c\c3_batch4_auction_views'
os.makedirs(AUD, exist_ok=True)

sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资')
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\.pylibs')
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
import pandas as pd

def main():
    print('=' * 80)
    print('C3-4a：auction_oc 逻辑视图')
    print('=' * 80)

    src = os.path.join(STAGE3, 'auction_oc.parquet')
    d = pd.read_parquet(src)
    print('\n[1] 底表（完整保留，不删任何记录）')
    print('  行数: %d' % len(d))
    print('  src_tag 分布:')
    print(d['src_tag'].value_counts().to_string())
    print('  主键 (code, trade_date, src_tag) 重复: %d'
          % int(d.duplicated(['code', 'trade_date', 'src_tag']).sum()))

    # ---------- 视图 ----------
    print('\n[2] 建立逻辑视图（过滤，不删底表）')
    v_open = d[d['src_tag'] == 'stk_auction_o'].copy()
    v_close = d[d['src_tag'] == 'stk_auction_c'].copy()

    # 视图规范化列名（便于查询）
    def rename(dd, prefix):
        m = {
            'auction_open': '%s_open' % prefix,
            'auction_close': '%s_price' % prefix,
            'auction_high': '%s_high' % prefix,
            'auction_low': '%s_low' % prefix,
            'auction_volume': '%s_volume' % prefix,
            'auction_amount': '%s_amount' % prefix,
            'auction_vwap': '%s_vwap' % prefix,
        }
        out = dd.rename(columns=m)
        out['view_name'] = prefix
        return out

    vo = rename(v_open, 'open_auction')
    vc = rename(v_close, 'close_auction')

    p1 = os.path.join(VIEWS, 'auction_open_view.parquet')
    p2 = os.path.join(VIEWS, 'auction_close_view.parquet')
    vo.to_parquet(p1, index=False)
    vc.to_parquet(p2, index=False)
    print('  auction_open_view:  %d 行 -> %s' % (len(vo), p1))
    print('  auction_close_view: %d 行 -> %s' % (len(vc), p2))

    # ---------- 验证 ----------
    print('\n[3] 视图验证')
    checks = []
    def chk(n, ok, det=''):
        checks.append(dict(check=n, result='PASS' if ok else 'FAIL',
                           detail=det))
        print('  [%s] %-44s %s' % ('PASS' if ok else 'FAIL', n, det))

    chk('底表完整保留', len(d) == 24, '%d 行' % len(d))
    chk('open_view 行数 = 12', len(vo) == 12, '%d' % len(vo))
    chk('close_view 行数 = 12', len(vc) == 12, '%d' % len(vc))
    chk('两视图相加 = 底表', len(vo) + len(vc) == len(d),
        '%d + %d = %d' % (len(vo), len(vc), len(vo) + len(vc)))
    chk('open_view 全为 stk_auction_o',
        (v_open['src_tag'] == 'stk_auction_o').all(), 'ok')
    chk('close_view 全为 stk_auction_c',
        (v_close['src_tag'] == 'stk_auction_c').all(), 'ok')
    chk('open_view 无重复主键',
        vo.duplicated(['code', 'trade_date']).sum() == 0, '0 重复')
    chk('close_view 无重复主键',
        vc.duplicated(['code', 'trade_date']).sum() == 0, '0 重复')
    # 价格合理性：开盘竞价价 vs 收盘竞价价
    chk('open_view 价格列非空',
        vo['open_auction_price'].notna().all(), 'ok')
    chk('close_view 价格列非空',
        vc['close_auction_price'].notna().all(), 'ok')

    # 样例展示
    print('\n[4] 样例对比（000001.SZ 2026-12-01）')
    so = vo[(vo['code'] == '000001.SZ') & (vo['trade_date'] == '2026-12-01')]
    sc = vc[(vc['code'] == '000001.SZ') & (vc['trade_date'] == '2026-12-01')]
    if len(so) and len(sc):
        print('  开盘竞价: price=%.2f vol=%.0f amount=%.0f'
              % (float(so['open_auction_price'].iloc[0]),
                 float(so['open_auction_volume'].iloc[0]),
                 float(so['open_auction_amount'].iloc[0])))
        print('  收盘竞价: price=%.2f vol=%.0f amount=%.0f'
              % (float(sc['close_auction_price'].iloc[0]),
                 float(sc['close_auction_volume'].iloc[0]),
                 float(sc['close_auction_amount'].iloc[0])))

    # ---------- manifest ----------
    man = dict(
        created_at=datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        base_table=src,
        base_table_rows=len(d),
        base_table_key=['code', 'trade_date', 'src_tag'],
        policy='底表完整保留，仅建立逻辑视图过滤，不物理删除任何记录',
        views=dict(
            auction_oc_all=dict(path=src, rows=len(d)),
            auction_open_view=dict(path=p1, rows=len(vo),
                                   filter="src_tag == 'stk_auction_o'"),
            auction_close_view=dict(path=p2, rows=len(vc),
                                    filter="src_tag == 'stk_auction_c'"),
        ),
        verification=checks,
    )
    mp = os.path.join(VIEWS, 'manifest.json')
    with open(mp, 'w', encoding='utf-8') as f:
        json.dump(man, f, ensure_ascii=False, indent=1)
    pd.DataFrame(checks).to_csv(
        os.path.join(AUD, 'auction_oc_view_audit.csv'),
        index=False, encoding='utf-8-sig')
    print('\n  manifest: %s' % mp)
    n_fail = sum(1 for c in checks if c['result'] == 'FAIL')
    print('\n  审计: PASS %d / FAIL %d' % (len(checks) - n_fail, n_fail))
    return 0 if n_fail == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
