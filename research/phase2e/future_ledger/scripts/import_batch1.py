# -*- coding: utf-8 -*-
r"""P3-2/P3-3：建立正式 future_ledger 并导入第一批六条真实推荐

重要说明：
  * 本次会话工作区中【未收到推荐原图文件】，用户以表格形式提供数据
  * 因此原图 SHA256 无法计算 -> 标记 PENDING_ASSET_UPLOAD
  * 六条推荐来自同一张汇总图 -> 共享 source_asset_id，不伪造六条独立微信消息
  * 年份未确认 -> pending_year_verification
  * 精确送达时间未知 -> send_time=null, send_time_precision=late_session_only
"""
import os
import sys
import json
import hashlib
import datetime

WS = r'D:\DeepseekHarness\股票分析投资'
FL = os.path.join(WS, 'research', 'phase2e', 'future_ledger')

ADVISOR = dict(
    advisor_name='陈畅经理',
    advisor_id='unknown_until_verified',
    service_status='subscribed',
    service_type='high_end_advisor',
    delivery_time_class='late_session',
    note='与旧投顾完全隔离，不沿用旧 advisor_id',
)

# 第一批六条（用户提供）
RECS = [
    dict(idx=1, pos='第1张卡片', date_raw='12月01日', code='300353', name='东土科技',
         p_lo=15.25, p_hi=15.87, tp=17.12, sl=14.47, pos_pct=None,
         pos_raw='未提供', gain='+18.88%'),
    dict(idx=2, pos='第2张卡片', date_raw='12月02日', code='603496', name='恒为科技',
         p_lo=20.78, p_hi=21.62, tp=23.32, sl=19.72, pos_pct=None,
         pos_raw='未提供', gain='+15.08%'),
    dict(idx=3, pos='第3张卡片', date_raw='12月03日', code='603583', name='捷昌驱动',
         p_lo=28.88, p_hi=30.06, tp=32.42, sl=27.41, pos_pct=None,
         pos_raw='未提供', gain='+3.31%'),
    dict(idx=4, pos='第4张卡片', date_raw='12月04日', code='002086', name='东方海洋',
         p_lo=4.46, p_hi=4.64, tp=5.01, sl=4.23, pos_pct=0.10,
         pos_raw='10%', gain='+34.53%'),
    dict(idx=5, pos='第5张卡片', date_raw='12月07日', code='002268', name='电科网安',
         p_lo=17.66, p_hi=18.38, tp=19.82, sl=16.76, pos_pct=0.10,
         pos_raw='10%', gain='+14.81%'),
    dict(idx=6, pos='第6张卡片', date_raw='12月08日', code='002272', name='川润股份',
         p_lo=12.97, p_hi=13.49, tp=14.55, sl=12.30, pos_pct=0.10,
         pos_raw='10%', gain='+20.00%'),
]

DISCLAIMER = ('图片底部免责声明：展示内容不代表合作客户或VIP客户战绩；'
              '展示涨幅按一定区间起始到终止价格统计，仅供展示参考。')

SOURCE_ASSET = dict(
    source_asset_id='SA_20261211_CHENCHANG_BATCH1',
    asset_type='composite_recommendation_image',
    asset_status='PENDING_ASSET_UPLOAD',
    note='本次会话工作区未收到原图文件；数据处理自用户提供的结构化表格。'
         '原图上传后需补充 SHA256 并更新本条记录（新增版本，不覆盖）。',
    asset_sha256=None,
    asset_path=None,
    card_count=6,
    disclaimer=DISCLAIMER,
)

NOW = '2026-12-11T13:08:11+08:00'


def sha(s):
    return hashlib.sha256(s.encode('utf-8')).hexdigest()


def ensure_dirs():
    for sub in ['raw_messages/2026/12', 'raw_messages/pending_year',
                'parsed_records/2026/12', 'parsed_records/pending_year',
                'analysis_records/A_advisor_raw',
                'analysis_records/B_codex_independent',
                'analysis_records/C_intraday_tracking',
                'analysis_records/D_advisor_codex_filter',
                'simulated_orders', 'simulated_accounts',
                'daily_reports', 'monthly_reports', 'manifests']:
        os.makedirs(os.path.join(FL, sub), exist_ok=True)


def write_json(rel, obj):
    p = os.path.join(FL, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    return p


def main():
    print('=' * 80)
    print('P3-2/P3-3：建立 future_ledger 并导入第一批推荐')
    print('=' * 80)
    ensure_dirs()
    print('  目录已建立')

    # ---------- 启用标记 ----------
    flags = {
        'MANUAL_CAPTURE_ENABLED.flag': 'enabled=true\nmode=manual_upload\n'
                                       'enabled_at=%s\n' % NOW,
        'FUTURE_LEDGER_ENABLED.flag': 'enabled=true\nenabled_at=%s\n' % NOW,
        'LIVE_TRADING_ENABLED.flag': 'enabled=false\nreason=not_authorized\n',
        'BROKER_ORDER_ENABLED.flag': 'enabled=false\nreason=not_authorized\n',
        'AUTO_WECHAT_CAPTURE_ENABLED.flag': 'enabled=false\nreason=not_implemented\n',
    }
    for fn, content in flags.items():
        with open(os.path.join(FL, fn), 'w', encoding='utf-8') as f:
            f.write(content)
    print('  开关文件已写入 5 个')

    # ---------- 投顾身份档案 ----------
    write_json('manifests/advisor_profile.json', dict(
        **ADVISOR,
        created_at=NOW,
        isolation_note='旧投顾历史推荐（121条消息/521笔交易）不计入本档案',
        legacy_data_excluded=True,
    ))
    print('  投顾档案: %s (%s)' % (ADVISOR['advisor_name'],
                                  ADVISOR['advisor_id']))

    # ---------- 源素材（图片占位） ----------
    write_json('manifests/source_asset.json', dict(
        **SOURCE_ASSET, captured_at=NOW, upload_pending=True))

    # ---------- L1 原始层 ----------
    l1 = dict(
        message_id='m_pending_year_batch1_composite',
        raw_content='[原始图片未上传] 用户以结构化表格提供六条推荐数据',
        raw_content_sha256=sha('placeholder_batch1'),
        attachments=[dict(
            type='image', status='PENDING_ASSET_UPLOAD',
            source_asset_id=SOURCE_ASSET['source_asset_id'],
            sha256=None)],
        source_channel='manual_upload',
        sender='user',
        advisor_id='unknown_until_verified',
        advisor_name='陈畅经理',
        source_send_time=None,
        source_timezone='Asia/Shanghai',
        send_time_normalized=None,
        send_time_precision='late_session_only',
        captured_at=NOW,
        raw_file_path=None,
        capture_status='partial',
        capture_method='manual_transcription',
        delivery_time_class='late_session',
        selection_date_span='12月01日 ~ 12月08日',
        year_status='pending_year_verification',
        year_candidates=[2026],
        duplicate_of=None,
        duplicate_group=None,
        prev_record_sha256=None,
        disclaimer=DISCLAIMER,
        synthetic=False,
        notes='原图为一张汇总拼图，六条推荐共享 source_asset_id；'
              '不伪造六条独立微信消息。',
    )
    write_json('raw_messages/2026/12/m_pending_year_batch1_composite.json', l1)
    print('\n  L1 原始层: 1 条源记录（六条推荐共享）')

    # ---------- L2 解析层 ----------
    l2_list = []
    for r in RECS:
        mid = 'm_pending_year_batch1_composite'
        parse_id = '%s__v1__s%d' % (mid, r['idx'])
        rec = dict(
            parse_id=parse_id,
            message_id=mid,
            parse_version=1,
            seq=r['idx'],
            parse_status='explicit',
            parse_confidence=0.95,
            source_asset_id=SOURCE_ASSET['source_asset_id'],
            card_position=r['pos'],
            recommendation_instance_id='RI_BATCH1_%02d' % r['idx'],
            stock_code=r['code'],
            stock_name=r['name'],
            # 原文
            selection_date_raw=r['date_raw'],
            buy_zone_raw='推荐价位 %s ~ %s' % (r['p_lo'], r['p_hi']),
            take_profit_raw=str(r['tp']),
            stop_loss_raw=str(r['sl']),
            position_raw=r['pos_raw'],
            # 解析值
            buy_zone_low=r['p_lo'],
            buy_zone_high=r['p_hi'],
            take_profit_value=r['tp'],
            stop_loss_value=r['sl'],
            position_pct=r['pos_pct'],
            position_status=('explicit' if r['pos_pct'] is not None
                             else 'absent'),
            # 时间
            selection_date=None,
            selection_date_status='year_pending',
            source_send_time=None,
            send_time_precision='late_session_only',
            delivery_time_class='late_session',
            first_executable_time_status='unverified',
            # 宣传数据（独立保存，不计入收益）
            poster_displayed_gain=r['gain'],
            poster_gain_usable_for_account=False,
            disclaimer=DISCLAIMER,
            manual_corrections=[],
            source_message_id=mid,
            synthetic=False,
        )
        write_json('parsed_records/2026/12/%s.json' % parse_id, rec)
        l2_list.append(rec)
    print('  L2 解析层: %d 条' % len(l2_list))

    # ---------- 账户初始化 ----------
    accts = []
    for g, label in (('A', '投顾原始价格'), ('B', 'Codex独立判断'),
                     ('C', '盘中动态跟踪'), ('D', '投顾+Codex过滤')):
        acc = dict(
            account_id='ACC_%s_5000' % g,
            group=g, group_label=label,
            initial_cash=5000.0,
            cash=5000.0,
            positions=[],
            realized_pnl=0.0,
            total_fees=0.0,
            total_assets=5000.0,
            created_at=NOW,
            currency='CNY',
            isolation='独立资金/持仓/盈亏，不与其他组合并',
        )
        write_json('simulated_accounts/%s.json' % acc['account_id'], acc)
        accts.append(acc)
    print('  独立模拟账户: %d 个（各 5000 元）' % len(accts))

    # ---------- manifest ----------
    manifest = dict(
        created_at=NOW,
        advisor=ADVISOR,
        batch_id='BATCH1',
        recommendation_count=len(RECS),
        source_asset=SOURCE_ASSET,
        accounts=[a['account_id'] for a in accts],
        flags=dict(manual_capture_enabled=True, future_ledger_enabled=True,
                   live_trading_enabled=False, broker_order_enabled=False,
                   automatic_wechat_capture_enabled=False),
        known_gaps=[
            '原始图片未上传（PENDING_ASSET_UPLOAD）：无法计算图片 SHA256',
            '年份未确认（pending_year_verification）：12月01-08日，候选2026',
            '精确送达时间未知：send_time=null, late_session_only',
            '2026-12-07 及之后无行情数据（分钟库止于 2026-12-04）',
            '旧投顾历史数据（121消息/521交易）已隔离，不计入本账本',
        ],
    )
    write_json('manifests/batch1_manifest.json', manifest)
    print('\n  manifest 已写入')

    # ---------- 汇总输出 ----------
    print('\n' + '=' * 80)
    print('入库结果')
    print('=' * 80)
    print('  %-4s %-8s %-9s %8s %8s %8s %8s %-8s %-10s' % (
        '#', '代码', '名称', '区间下', '区间上', '止盈', '止损', '仓位', '宣传涨幅'))
    for r in RECS:
        print('  %-4d %-8s %-9s %8.2f %8.2f %8.2f %8.2f %-8s %-10s' % (
            r['idx'], r['code'], r['name'], r['p_lo'], r['p_hi'],
            r['tp'], r['sl'], r['pos_raw'], r['gain']))
    print('\n  ⚠️ 宣传涨幅单独保存，不计入账户收益')
    print('  ⚠️ 前三条仓位=absent（未提供），未补成 10%')


if __name__ == '__main__':
    main()
