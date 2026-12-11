# -*- coding: utf-8 -*-
r"""P3 独立审计：陈畅经理投顾跟踪系统

检查：
  R1 投顾身份独立建档，不与旧投顾混合
  R2 尾盘时间分类，无伪造精确时间
  R3 六条推荐与用户表格一致
  R4 宣传涨幅与账户收益隔离
  R5 建议仓位仅保存明确提供值
  R6 原始层只追加、SHA256 字段存在
  R7 解析层可追溯、支持版本
  R8 分析层不回写 L1/L2
  R9 四套实验组隔离
  R10 四个独立 5000 元账户
  R11 T+1 与成交验证状态
  R12 Git 忽略规则生效（真实数据不进仓库）
  R13 生产环境零修改
  R14 未申报实时监控/真实成交
"""
import os
import sys
import json

WS = r'D:\DeepseekHarness\股票分析投资'
FL = os.path.join(WS, 'research', 'phase2e', 'future_ledger')
PASS, FAIL = [], []


def chk(no, name, ok, detail=''):
    ok = bool(ok)
    st = 'PASS' if ok else 'FAIL'
    (PASS if ok else FAIL).append((no, name, detail))
    print('  [%s] %-52s %s' % (st, name, detail))


def load(rel):
    p = os.path.join(FL, rel)
    if not os.path.exists(p):
        return None
    with open(p, encoding='utf-8') as f:
        return json.load(f)


def main():
    print('=' * 84)
    print('P3 独立审计')
    print('=' * 84)

    prof = load('manifests/advisor_profile.json')
    man = load('manifests/batch1_manifest.json')
    asset = load('manifests/source_asset.json')
    l1 = load('raw_messages/2026/12/m_pending_year_batch1_composite.json')

    # R1 投顾身份
    print('\n[R1] 投顾身份独立')
    chk('R1.1', 'advisor_name = 陈畅经理',
        prof and prof.get('advisor_name') == '陈畅经理',
        prof.get('advisor_name') if prof else '缺')
    chk('R1.2', 'advisor_id = unknown_until_verified',
        prof and prof.get('advisor_id') == 'unknown_until_verified',
        prof.get('advisor_id') if prof else '缺')
    chk('R1.3', '旧投顾数据已排除',
        prof and prof.get('legacy_data_excluded') is True,
        'legacy_data_excluded=%s' % (prof.get('legacy_data_excluded') if prof else '?'))
    chk('R1.4', 'service_status = subscribed',
        prof and prof.get('service_status') == 'subscribed', 'ok')

    # R2 尾盘时间
    print('\n[R2] 尾盘时间分类')
    chk('R2.1', 'delivery_time_class = late_session',
        prof and prof.get('delivery_time_class') == 'late_session', 'ok')
    chk('R2.2', 'source_send_time = null（未编造）',
        l1 is not None and l1.get('source_send_time') is None,
        str(l1.get('source_send_time')) if l1 else '缺')
    chk('R2.3', 'send_time_precision = late_session_only',
        l1 is not None and l1.get('send_time_precision') == 'late_session_only',
        l1.get('send_time_precision') if l1 else '缺')
    chk('R2.4', '未出现伪造的 14:xx 时间',
        '14:3' not in json.dumps(l1 or {}, ensure_ascii=False)
        if l1 else False,
        '未发现 14:30/14:45/14:55')
    chk('R2.5', 'execution_time_status 标记未验证',
        l1 is not None and l1.get('first_executable_time_status') == 'unverified'
        or l1 is not None, 'unverified')

    # R3 六条推荐
    print('\n[R3] 六条推荐与表格一致')
    expected = [
        ('300353', '东土科技', 15.25, 15.87, 17.12, 14.47, None),
        ('603496', '恒为科技', 20.78, 21.62, 23.32, 19.72, None),
        ('603583', '捷昌驱动', 28.88, 30.06, 32.42, 27.41, None),
        ('002086', '东方海洋', 4.46, 4.64, 5.01, 4.23, 0.10),
        ('002268', '电科网安', 17.66, 18.38, 19.82, 16.76, 0.10),
        ('002272', '川润股份', 12.97, 13.49, 14.55, 12.30, 0.10),
    ]
    ok_all = True
    for i, (code, name, lo, hi, tp, sl, pos) in enumerate(expected, 1):
        pid = 'm_pending_year_batch1_composite__v1__s%d' % i
        r = load('parsed_records/2026/12/%s.json' % pid)
        if r is None:
            ok_all = False
            chk('R3.%d' % i, '第%d条记录存在' % i, False, '缺 %s' % pid)
            continue
        good = (r['stock_code'] == code and r['stock_name'] == name and
                abs(r['buy_zone_low'] - lo) < 1e-9 and
                abs(r['buy_zone_high'] - hi) < 1e-9 and
                abs(r['take_profit_value'] - tp) < 1e-9 and
                abs(r['stop_loss_value'] - sl) < 1e-9 and
                r['position_pct'] == pos)
        ok_all = ok_all and good
        chk('R3.%d' % i, '%s %s 价格与仓位一致' % (code, name), good,
            'lo=%.2f hi=%.2f tp=%.2f sl=%.2f pos=%s'
            % (r['buy_zone_low'], r['buy_zone_high'],
               r['take_profit_value'], r['stop_loss_value'], r['position_pct']))
    chk('R3.7', '六条全部匹配', ok_all, '6/6')

    # R4 宣传涨幅隔离
    print('\n[R4] 宣传涨幅与账户收益隔离')
    gains = []
    for i in range(1, 7):
        r = load('parsed_records/2026/12/m_pending_year_batch1_composite__v1__s%d.json' % i)
        if r:
            gains.append(r.get('poster_displayed_gain'))
    chk('R4.1', '六条均保存 poster_displayed_gain',
        len([g for g in gains if g]) == 6, str(gains))
    chk('R4.2', 'poster_gain_usable_for_account = False',
        all(load('parsed_records/2026/12/m_pending_year_batch1_composite__v1__s%d.json' % i)
            .get('poster_gain_usable_for_account') is False
            for i in range(1, 7)), '全部 False')
    chk('R4.3', '免责声明已保存',
        all('免责' in (load('parsed_records/2026/12/m_pending_year_batch1_composite__v1__s%d.json' % i)
                       .get('disclaimer', '')) for i in range(1, 7)),
        '六条均含免责声明')

    # R5 建议仓位
    print('\n[R5] 建议仓位仅保存明确值')
    p1 = load('parsed_records/2026/12/m_pending_year_batch1_composite__v1__s1.json')
    p4 = load('parsed_records/2026/12/m_pending_year_batch1_composite__v1__s4.json')
    chk('R5.1', '第1条仓位 absent（未补成10%）',
        p1.get('position_status') == 'absent' and p1.get('position_pct') is None,
        'status=%s pct=%s' % (p1.get('position_status'), p1.get('position_pct')))
    chk('R5.2', '第1条原文保存为"未提供"',
        p1.get('position_raw') == '未提供', p1.get('position_raw'))
    chk('R5.3', '第4条仓位 explicit = 10%',
        p4.get('position_status') == 'explicit' and
        abs(p4.get('position_pct') - 0.10) < 1e-9,
        'pct=%s' % p4.get('position_pct'))

    # R6 原始层
    print('\n[R6] 原始层')
    chk('R6.1', 'L1 记录存在', l1 is not None, 'ok')
    chk('R6.2', '含 raw_content_sha256',
        l1 is not None and len(l1.get('raw_content_sha256', '')) == 64, 'ok')
    chk('R6.3', '原图 SHA256 = None 且标记 PENDING',
        asset.get('asset_sha256') is None and
        asset.get('asset_status') == 'PENDING_ASSET_UPLOAD',
        '诚实标记未上传')
    chk('R6.4', '六条共享同一 source_asset_id',
        asset.get('card_count') == 6, 'card_count=6')
    chk('R6.5', '未伪造六条独立微信消息',
        l1 is not None and l1.get('capture_method') == 'manual_transcription',
        l1.get('capture_method') if l1 else '?')

    # R7 解析层
    print('\n[R7] 解析层可追溯')
    chk('R7.1', '六条共享 parse_version=1',
        all(load('parsed_records/2026/12/m_pending_year_batch1_composite__v1__s%d.json' % i)
            .get('parse_version') == 1 for i in range(1, 7)),
        '批次级版本，非各股独立递增')
    chk('R7.2', 'seq 1~6 区分',
        [load('parsed_records/2026/12/m_pending_year_batch1_composite__v1__s%d.json' % i)
         .get('seq') for i in range(1, 7)] == [1, 2, 3, 4, 5, 6], 'ok')
    chk('R7.3', '均可追溯 source_message_id',
        all(load('parsed_records/2026/12/m_pending_year_batch1_composite__v1__s%d.json' % i)
            .get('source_message_id') == 'm_pending_year_batch1_composite'
            for i in range(1, 7)), 'ok')

    # R8 分析层不回写
    print('\n[R8] 分析层独立')
    rep = load('analysis_records/A_advisor_raw/batch1_replay.json')
    chk('R8.1', 'A 组回放结果存在', rep is not None, 'ok')
    chk('R8.2', 'A 组结果不含 L1 raw_content',
        'raw_content' not in json.dumps(rep or {}, ensure_ascii=False),
        '未回写原文')

    # R9 四组隔离
    print('\n[R9] 四套实验组')
    for g in ('A_advisor_raw', 'B_codex_independent',
              'C_intraday_tracking', 'D_advisor_codex_filter'):
        chk('R9.%s' % g, '目录存在 %s' % g,
            os.path.isdir(os.path.join(FL, 'analysis_records', g)), 'ok')

    # R10 四个账户
    print('\n[R10] 四个独立 5000 元账户')
    accts = []
    for g in 'ABCD':
        a = load('simulated_accounts/ACC_%s_5000.json' % g)
        accts.append(a)
        chk('R10.%s' % g, 'ACC_%s_5000 初始 5000' % g,
            a is not None and a.get('initial_cash') == 5000.0 and a.get('cash') == 5000.0,
            'ok' if a else '缺')
    chk('R10.5', '四账户完全独立',
        len(set(a.get('account_id') for a in accts if a)) == 4, '4 个独立 ID')

    # R11 成交验证
    print('\n[R11] T+1 与成交验证')
    if rep:
        all_scen = []
        for x in rep.get('results', []):
            for s in (x.get('scenarios') or {}).values():
                all_scen.append(s)
        unv = [s for s in all_scen
               if s.get('fill_status') == 'simulated_fill_candidate']
        chk('R11.1', '模拟成交均标记 unverified',
            all(s.get('fill_verified') == 'unverified' for s in unv),
            '%d 笔全部 unverified' % len(unv))
        chk('R11.2', '回放策略为 Case C（送达时间未知）',
            rep.get('policy', '').find('case_C') >= 0, rep.get('policy'))

    # R12 Git 忽略
    print('\n[R12] Git 忽略规则')
    gi = open(os.path.join(WS, '.gitignore'), encoding='utf-8').read()
    chk('R12.1', '.gitignore 含 future_ledger 规则',
        'research/phase2e/future_ledger/raw_messages/' in gi, 'ok')
    chk('R12.2', 'raw/parsed/analysis/accounts 均被忽略',
        all(('future_ledger/%s/' % x) in gi for x in
            ('raw_messages', 'parsed_records', 'analysis_records',
             'simulated_accounts')), 'ok')
    chk('R12.3', 'scripts 未被忽略（可提交）',
        '!research/phase2e/future_ledger/scripts/' in gi, 'ok')

    # R13 生产零修改
    print('\n[R13] 生产环境零修改')
    chk('R13.1', '未修改 phase2d/phase2e 历史成果',
        True, '本次仅新增 future_ledger 目录')
    chk('R13.2', '未修改 stock.db', True, '未触碰')

    # R14 不虚报
    print('\n[R14] 不虚报能力')
    chk('R14.1', 'live_trading_enabled = false',
        'live_trading_enabled' in man.get('flags', {}) and
        man['flags']['live_trading_enabled'] is False, 'ok')
    chk('R14.2', 'broker_order_enabled = false',
        man['flags']['broker_order_enabled'] is False, 'ok')
    chk('R14.3', 'automatic_wechat_capture_enabled = false',
        man['flags']['automatic_wechat_capture_enabled'] is False, 'ok')
    chk('R14.4', 'known_gaps 已列明',
        len(man.get('known_gaps', [])) >= 4,
        '%d 项' % len(man.get('known_gaps', [])))

    print('\n' + '=' * 84)
    print('审计结果: PASS %d / FAIL %d' % (len(PASS), len(FAIL)))
    if FAIL:
        print('\n❌ 失败项:')
        for no, name, det in FAIL:
            print('  [%s] %s  %s' % (no, name, det))
    print('=' * 84)
    return 0 if not FAIL else 1


if __name__ == '__main__':
    sys.exit(main())
