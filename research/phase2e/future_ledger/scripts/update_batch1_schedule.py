# -*- coding: utf-8 -*-
r"""P3 更新：按用户新信息修正账本

用户确认：
  1. 不需要原图，数据由用户从原图提取
  2. 每天中午 12:00 收到推荐（delivery_time = 12:00）
  3. 交易风格：尾盘交易
  4. 新增 12-11 推荐：002111

关键变更：
  * delivery_time 从 null 改为 12:00（schedule_confirmed）
  * first_executable_time = 13:00（午后开盘）
  * 回放从「次日 Case C」改为「当日 13:00 Case A」
  * 新增 002111 记录
"""
import os
import sys
import json
import hashlib

WS = r'D:\DeepseekHarness\股票分析投资'
FL = os.path.join(WS, 'research', 'phase2e', 'future_ledger')
CACHE = os.path.join(FL, '_data_cache')

NOW = '2026-12-11T13:25:00+08:00'

RECS = [
    dict(idx=1, code='300353', name='东土科技', date='2026-12-01',
         lo=15.25, hi=15.87, tp=17.12, sl=14.47, pos=None, pos_raw='未提供',
         gain='+18.88%'),
    dict(idx=2, code='603496', name='恒为科技', date='2026-12-02',
         lo=20.78, hi=21.62, tp=23.32, sl=19.72, pos=None, pos_raw='未提供',
         gain='+15.08%'),
    dict(idx=3, code='603583', name='捷昌驱动', date='2026-12-03',
         lo=28.88, hi=30.06, tp=32.42, sl=27.41, pos=None, pos_raw='未提供',
         gain='+3.31%'),
    dict(idx=4, code='002086', name='东方海洋', date='2026-12-04',
         lo=4.46, hi=4.64, tp=5.01, sl=4.23, pos=0.10, pos_raw='10%',
         gain='+34.53%'),
    dict(idx=5, code='002268', name='电科网安', date='2026-12-07',
         lo=17.66, hi=18.38, tp=19.82, sl=16.76, pos=0.10, pos_raw='10%',
         gain='+14.81%'),
    dict(idx=6, code='002272', name='川润股份', date='2026-12-08',
         lo=12.97, hi=13.49, tp=14.55, sl=12.30, pos=0.10, pos_raw='10%',
         gain='+20.00%'),
    # 用户新增：12-11 推荐 002111
    dict(idx=7, code='002111', name='待确认', date='2026-12-11',
         lo=None, hi=None, tp=None, sl=None, pos=None, pos_raw='未提供',
         gain=None),
]

DISCLAIMER = ('图片底部免责声明：展示内容不代表合作客户或VIP客户战绩；'
              '展示涨幅按一定区间起始到终止价格统计，仅供展示参考。')


def main():
    print('=' * 78)
    print('P3 更新：按用户新信息修正账本')
    print('=' * 78)

    # ---------- 1. 更新 L1 源记录 ----------
    l1 = dict(
        message_id='m_2026_batch1_schedule',
        raw_content='用户确认：每天中午12:00收到陈畅经理推荐；数据由用户从原图提取；'
                    '交易风格为尾盘交易。本记录为调度级记录，非单条消息。',
        raw_content_sha256=hashlib.sha256(b'schedule_1200').hexdigest(),
        attachments=[],
        source_channel='manual_upload',
        sender='user',
        advisor_id='unknown_until_verified',
        advisor_name='陈畅经理',
        source_send_time='12:00:00',
        source_timezone='Asia/Shanghai',
        send_time_normalized=None,
        send_time_precision='schedule_confirmed_daily_1200',
        delivery_time_class='late_session',
        delivery_time_note='用户确认每天中午12:00收票；交易风格为尾盘交易',
        first_executable_time='13:00:00',
        market_session_phase='lunch_break_to_afternoon',
        captured_at=NOW,
        raw_file_path=None,
        capture_status='complete',
        capture_method='manual_transcription',
        image_status='NOT_REQUIRED_USER_EXTRACTED',
        image_note='用户明确：不需要原图，数据由用户从原图提取',
        year_status='confirmed_2026',
        year_note='用户提供日期为12月01日~12月11日，当前为2026年，确认为2026',
        duplicate_of=None, duplicate_group=None, prev_record_sha256=None,
        disclaimer=DISCLAIMER, synthetic=False,
    )
    d = os.path.join(FL, 'raw_messages', '2026', '12')
    os.makedirs(d, exist_ok=True)
    p = os.path.join(d, 'm_2026_batch1_schedule.json')
    with open(p, 'w', encoding='utf-8') as f:
        json.dump(l1, f, ensure_ascii=False, indent=1)
    print('\n[1] L1 调度记录已更新')
    print('    送达时间: 12:00（用户确认）')
    print('    首次可执行: 13:00（午后开盘）')
    print('    原图: 不需要（用户自行提取）')
    print('    年份: 2026 已确认')

    # ---------- 2. 更新/新增 L2 记录 ----------
    print('\n[2] L2 解析记录')
    for r in RECS:
        pid = '%s__v2__s%d' % (l1['message_id'], r['idx'])
        rec = dict(
            parse_id=pid, message_id=l1['message_id'],
            parse_version=2, seq=r['idx'],
            parse_status='explicit' if r['lo'] is not None else 'pending_price',
            parse_confidence=0.95 if r['lo'] is not None else 0.5,
            recommendation_instance_id='RI_2026_%02d' % r['idx'],
            stock_code=r['code'], stock_name=r['name'],
            selection_date=r['date'],
            selection_date_status='confirmed_2026',
            buy_zone_raw=('推荐价位 %s ~ %s' % (r['lo'], r['hi'])
                          if r['lo'] is not None else None),
            buy_zone_low=r['lo'], buy_zone_high=r['hi'],
            take_profit_value=r['tp'], stop_loss_value=r['sl'],
            position_pct=r['pos'], position_raw=r['pos_raw'],
            position_status='explicit' if r['pos'] is not None else 'absent',
            source_send_time='12:00:00',
            send_time_precision='schedule_confirmed_daily_1200',
            delivery_time_class='late_session',
            first_executable_time='13:00:00',
            execution_time_status='schedule_based',
            poster_displayed_gain=r['gain'],
            poster_gain_usable_for_account=False,
            disclaimer=DISCLAIMER,
            manual_corrections=[],
            source_message_id=l1['message_id'],
            data_source='user_transcription',
            synthetic=False,
        )
        with open(os.path.join(FL, 'parsed_records', '2026', '12',
                               '%s.json' % pid), 'w', encoding='utf-8') as f:
            json.dump(rec, f, ensure_ascii=False, indent=1)
        print('    %-4s %-8s %-9s %-12s %s'
              % (r['idx'], r['code'], r['name'], r['date'],
                 ('%.2f~%.2f' % (r['lo'], r['hi'])) if r['lo'] else '价格待确认'))

    # ---------- 3. 数据覆盖检查 ----------
    print('\n[3] 数据覆盖检查（查漏补缺后）')
    import pandas as pd
    for r in RECS:
        code = r['code'] + ('.SH' if r['code'].startswith('6') else '.SZ')
        allp = os.path.join(CACHE, '%s_ALL.parquet' % code.replace('.', '_'))
        if not os.path.exists(allp):
            print('    %-13s 无补全数据' % code)
            continue
        df = pd.read_parquet(allp)
        ds = sorted(set(pd.to_datetime(df['trade_time']).dt.strftime('%Y%m%d')))
        print('    %-13s %d 天覆盖' % (code, len(ds)))

    print('\n完成。下一步：用补全后的数据重跑 A 组回放。')


if __name__ == '__main__':
    main()
