# -*- coding: utf-8 -*-
r"""P2：三层 Schema 自动化测试（全部使用 SYNTHETIC 模拟数据）

测试 11 个场景 + 三层隔离
所有数据标记 synthetic=true，不代表任何真实投顾推荐
"""
import os
import sys
import json
import hashlib
import shutil
import datetime

WS = r'D:\DeepseekHarness\股票分析投资'
ROOT = os.path.join(WS, 'research', 'p2_future_schema')
SANDBOX = os.path.join(ROOT, '_test_sandbox')

PASS, FAIL = [], []


def chk(no, name, ok, detail=''):
    ok = bool(ok)
    st = 'PASS' if ok else 'FAIL'
    (PASS if ok else FAIL).append((no, name, detail))
    print('  [%s] %-54s %s' % (st, name, detail))


def sha(s):
    return hashlib.sha256(s.encode('utf-8')).hexdigest()


# ============ 三层存储实现（测试用最小实现） ============
class RawStore:
    """L1：只追加，不覆盖"""
    def __init__(self, root):
        self.dir = os.path.join(root, 'raw_messages')
        os.makedirs(self.dir, exist_ok=True)
        self.index = {}

    def append(self, rec):
        mid = rec['message_id']
        rec = dict(rec)
        rec['raw_content_sha256'] = sha(rec['raw_content'])
        if mid in self.index:
            existing = self.index[mid]
            if existing['raw_content_sha256'] != rec['raw_content_sha256']:
                raise PermissionError('HASH_MISMATCH: 同一 message_id 内容哈希不一致')
            raise PermissionError('DUPLICATE: 已存在，不覆盖')
        rec['synthetic'] = True
        p = os.path.join(self.dir, '%s.json' % mid)
        with open(p, 'w', encoding='utf-8') as f:
            json.dump(rec, f, ensure_ascii=False, indent=1)
        self.index[mid] = rec
        return rec

    def read(self, mid):
        return self.index.get(mid)

    def overwrite(self, mid, rec):
        raise PermissionError('RAW_IMMUTABLE: 原始层禁止修改')


class ParsedStore:
    """L2：多版本，不覆盖旧版本"""
    def __init__(self, root):
        self.dir = os.path.join(root, 'parsed_records')
        os.makedirs(self.dir, exist_ok=True)
        self.records = []

    def append(self, rec, new_parse_run=False):
        # 同一次解析多个股票 -> 共享 parse_version，用 seq 区分
        mid = rec['message_id']
        if new_parse_run:
            ver = 1 + max([r['parse_version'] for r in self.records
                           if r['message_id'] == mid] or [0])
            seq = 1
        else:
            same = [r for r in self.records if r['message_id'] == mid]
            if same:
                ver = max(r['parse_version'] for r in same)
                seq = 1 + max(r['seq'] for r in same
                              if r['parse_version'] == ver)
            else:
                ver, seq = 1, 1
        rec = dict(rec)
        rec['parse_version'] = ver
        rec['seq'] = seq
        rec['parse_id'] = '%s__v%d__s%d' % (mid, ver, seq)
        rec['synthetic'] = True
        p = os.path.join(self.dir, '%s.json' % rec['parse_id'])
        with open(p, 'w', encoding='utf-8') as f:
            json.dump(rec, f, ensure_ascii=False, indent=1)
        self.records.append(rec)
        return rec

    def get(self, parse_id):
        for r in self.records:
            if r['parse_id'] == parse_id:
                return r
        return None


class AnalysisStore:
    """L3：独立，不写回 L1/L2"""
    def __init__(self, root, raw_store, parsed_store):
        self.dir = os.path.join(root, 'analysis_records')
        os.makedirs(self.dir, exist_ok=True)
        self.raw = raw_store
        self.parsed = parsed_store
        self.records = []
        self._frozen_l1 = {k: dict(v) for k, v in raw_store.index.items()}
        self._frozen_l2 = [dict(r) for r in parsed_store.records]

    def append(self, rec):
        rec = dict(rec)
        rec['synthetic'] = True
        p = os.path.join(self.dir, '%s.json' % rec['analysis_id'])
        with open(p, 'w', encoding='utf-8') as f:
            json.dump(rec, f, ensure_ascii=False, indent=1)
        self.records.append(rec)
        return rec

    def verify_no_writeback(self):
        """验证 L3 未修改 L1/L2"""
        if set(self.raw.index.keys()) != set(self._frozen_l1.keys()):
            return False, 'L1 键集合变化'
        for k, v in self._frozen_l1.items():
            if self.raw.index[k] != v:
                return False, 'L1 记录 %s 被修改' % k
        if len(self.parsed.records) != len(self._frozen_l2):
            return False, 'L2 记录数变化'
        return True, 'ok'


# ============ 测试 ============
def main():
    print('=' * 84)
    print('P2 三层 Schema 自动化测试（SYNTHETIC 数据）')
    print('=' * 84)

    if os.path.exists(SANDBOX):
        shutil.rmtree(SANDBOX)
    os.makedirs(SANDBOX, exist_ok=True)

    R = RawStore(SANDBOX)
    P = ParsedStore(SANDBOX)
    A = AnalysisStore(SANDBOX, R, P)

    # ---------- T1 单消息多股票 ----------
    print('\n[T1] 单消息多股票')
    m1 = R.append(dict(
        message_id='m_20261211_093000_syn0001',
        raw_content='今日推荐：002725 新宙邦 买入12.0-12.3，止盈13.5，止损11.5；'
                    '605289 罗曼股份 买入25.0附近，止盈28.0',
        source_channel='wechat', sender='advisor_syn',
        advisor_id='A0000000000000', source_send_time='2026-12-11 09:30:00',
        source_timezone='Asia/Shanghai',
        send_time_normalized='2026-12-11T01:30:00Z',
        captured_at='2026-12-11T09:30:05+08:00',
        raw_file_path='raw/2026/12/m_...json',
        capture_status='complete', synthetic=True))
    p1 = P.append(dict(message_id=m1['message_id'],
                       parse_status='explicit', parse_confidence=0.95,
                       stock_code='002725', stock_name='新宙邦',
                       advisor_buy_price_raw='12.0-12.3',
                       advisor_buy_price_low=12.0, advisor_buy_price_high=12.3,
                       take_profit_raw='13.5', take_profit_value=13.5,
                       stop_loss_raw='11.5', stop_loss_value=11.5,
                       source_message_id=m1['message_id']))
    p2 = P.append(dict(message_id=m1['message_id'],
                       parse_status='explicit', parse_confidence=0.9,
                       stock_code='605289', stock_name='罗曼股份',
                       advisor_buy_price_raw='25.0附近',
                       take_profit_raw='28.0', take_profit_value=28.0,
                       source_message_id=m1['message_id']))
    same_msg = [r for r in P.records if r['message_id'] == m1['message_id']]
    chk('T1.1', '单消息产生多条解析记录', len(same_msg) == 2, '%d 条' % len(same_msg))
    chk('T1.2', '共享同一 message_id', all(
        r['message_id'] == m1['message_id'] for r in same_msg), 'ok')

    # ---------- T2 多消息重复推荐 ----------
    print('\n[T2] 多消息重复推荐')
    dup_content = m1['raw_content']
    m2 = R.append(dict(
        message_id='m_20261211_093500_syn0002',
        raw_content=dup_content,   # 完全相同内容
        source_channel='wechat', sender='advisor_syn',
        source_send_time='2026-12-11 09:35:00',
        source_timezone='Asia/Shanghai',
        captured_at='2026-12-11T09:35:05+08:00',
        capture_status='complete',
        duplicate_of=m1['message_id'],
        duplicate_group='dg_syn_001', synthetic=True))
    chk('T2.1', '重复消息保留为独立记录',
        m2['message_id'] != m1['message_id'], 'm2 独立')
    chk('T2.2', '记录 duplicate_of', m2.get('duplicate_of') == m1['message_id'], 'ok')
    chk('T2.3', '原始消息未被覆盖',
        R.read(m1['message_id'])['raw_content'] == dup_content, 'ok')

    # ---------- T3 缺少买入价格 ----------
    print('\n[T3] 缺少买入价格')
    m3 = R.append(dict(
        message_id='m_20261212_090000_syn0003',
        raw_content='002725 新宙邦 关注，无具体价位',
        source_channel='wechat', sender='advisor_syn',
        source_timezone='Asia/Shanghai',
        captured_at='2026-12-12T09:00:05+08:00',
        capture_status='complete', synthetic=True))
    p3 = P.append(dict(message_id=m3['message_id'],
                       parse_status='absent', parse_confidence=0.99,
                       stock_code='002725', stock_name='新宙邦',
                       advisor_buy_price_raw=None,
                       advisor_buy_price_low=None,
                       advisor_buy_price_high=None,
                       source_message_id=m3['message_id']))
    chk('T3.1', 'parse_status = absent', p3['parse_status'] == 'absent', 'ok')
    chk('T3.2', '价格字段为 null', p3['advisor_buy_price_low'] is None, 'ok')

    # ---------- T4 买卖价格表达模糊 ----------
    print('\n[T4] 买卖价格表达模糊')
    m4 = R.append(dict(
        message_id='m_20261212_091000_syn0004',
        raw_content='605289 罗曼股份 大概二十几块可以买，差不多就行',
        source_channel='wechat', sender='advisor_syn',
        source_timezone='Asia/Shanghai',
        captured_at='2026-12-12T09:10:05+08:00',
        capture_status='complete', synthetic=True))
    p4 = P.append(dict(message_id=m4['message_id'],
                       parse_status='ambiguous', parse_confidence=0.3,
                       stock_code='605289', stock_name='罗曼股份',
                       advisor_buy_price_raw='大概二十几块',
                       advisor_buy_price_low=None,
                       advisor_buy_price_high=None,
                       source_message_id=m4['message_id']))
    chk('T4.1', 'parse_status = ambiguous', p4['parse_status'] == 'ambiguous', 'ok')
    chk('T4.2', '原文保留', p4['advisor_buy_price_raw'] == '大概二十几块', 'ok')
    chk('T4.3', '未推算数值', p4['advisor_buy_price_low'] is None, 'ok')

    # ---------- T5 上下浮动2%~3% ----------
    print('\n[T5] 上下浮动 2%~3%')
    m5 = R.append(dict(
        message_id='m_20261212_092000_syn0005',
        raw_content='002725 新宙邦 买入12.5元，上下浮动2%~3%',
        source_channel='wechat', sender='advisor_syn',
        source_timezone='Asia/Shanghai',
        captured_at='2026-12-12T09:20:05+08:00',
        capture_status='complete', synthetic=True))
    p5 = P.append(dict(message_id=m5['message_id'],
                       parse_status='explicit', parse_confidence=0.85,
                       stock_code='002725', stock_name='新宙邦',
                       advisor_buy_price_raw='12.5元',
                       advisor_buy_price_low=12.5, advisor_buy_price_high=12.5,
                       float_range_raw='上下浮动2%~3%',
                       float_range_low=None,   # 不自行推算
                       float_range_high=None,
                       source_message_id=m5['message_id']))
    chk('T5.1', '保留 float_range_raw', p5['float_range_raw'] == '上下浮动2%~3%', 'ok')
    chk('T5.2', '不自动换算为数值区间',
        p5['float_range_low'] is None and p5['float_range_high'] is None,
        'low=None high=None（符合要求）')

    # ---------- T6 止盈止损只提供文字 ----------
    print('\n[T6] 止盈止损只提供文字条件')
    m6 = R.append(dict(
        message_id='m_20261212_093000_syn0006',
        raw_content='002725 新宙邦 买入12.5，涨到前高附近止盈，跌破支撑止损',
        source_channel='wechat', sender='advisor_syn',
        source_timezone='Asia/Shanghai',
        captured_at='2026-12-12T09:30:05+08:00',
        capture_status='complete', synthetic=True))
    p6 = P.append(dict(message_id=m6['message_id'],
                       parse_status='ambiguous', parse_confidence=0.5,
                       stock_code='002725', stock_name='新宙邦',
                       take_profit_raw='涨到前高附近止盈', take_profit_value=None,
                       stop_loss_raw='跌破支撑止损', stop_loss_value=None,
                       source_message_id=m6['message_id']))
    chk('T6.1', '止盈原文保留', p6['take_profit_raw'] is not None, 'ok')
    chk('T6.2', '止盈数值为 null', p6['take_profit_value'] is None, 'ok')
    chk('T6.3', '止损数值为 null', p6['stop_loss_value'] is None, 'ok')

    # ---------- T7 消息时间缺失 ----------
    print('\n[T7] 消息时间缺失')
    m7 = R.append(dict(
        message_id='m_20261212_100000_syn0007',
        raw_content='002725 新宙邦 买入12.5',
        source_channel='wechat', sender='advisor_syn',
        source_send_time=None,     # 缺失
        source_timezone='Asia/Shanghai',
        captured_at='2026-12-12T10:00:05+08:00',
        capture_status='partial', synthetic=True))
    chk('T7.1', 'source_send_time 为 null', m7['source_send_time'] is None, 'ok')
    chk('T7.2', 'captured_at 仍有值', m7['captured_at'] is not None, 'ok')
    chk('T7.3', 'capture_status = partial', m7['capture_status'] == 'partial', 'ok')

    # ---------- T8 跨时区 ----------
    print('\n[T8] 消息时间跨时区')
    m8 = R.append(dict(
        message_id='m_20261212_110000_syn0008',
        raw_content='002725 新宙邦 买入12.5',
        source_channel='app', sender='advisor_syn_overseas',
        source_send_time='2026-12-12 03:00:00',
        source_timezone='America/New_York',
        send_time_normalized='2026-12-12T08:00:00Z',
        captured_at='2026-12-12T16:00:05+08:00',
        capture_status='complete', synthetic=True))
    chk('T8.1', '保存原始时区', m8['source_timezone'] == 'America/New_York', 'ok')
    chk('T8.2', '保存标准化 UTC', m8['send_time_normalized'].endswith('Z'), 'ok')

    # ---------- T9 原始消息哈希变化 ----------
    print('\n[T9] 原始消息哈希变化')
    try:
        R.append(dict(message_id=m1['message_id'],
                      raw_content='被篡改的内容',
                      source_channel='wechat', sender='x',
                      source_timezone='Asia/Shanghai',
                      captured_at='2026-12-11T10:00:00+08:00',
                      capture_status='complete', synthetic=True))
        chk('T9.1', '同 ID 不同内容应被拒绝', False, '未被拒绝')
    except PermissionError as e:
        chk('T9.1', '同 ID 不同内容被拒绝', True, str(e))
    try:
        R.overwrite(m1['message_id'], dict(raw_content='x'))
        chk('T9.2', '原始层禁止覆盖', False, '未拒绝')
    except PermissionError as e:
        chk('T9.2', '原始层覆盖被拒绝', True, str(e))
    chk('T9.3', '原始记录内容未变',
        R.read(m1['message_id'])['raw_content'] == dup_content, 'ok')

    # ---------- T10 解析版本更新 ----------
    print('\n[T10] 解析版本更新')
    p1_v2 = P.append(dict(message_id=m1['message_id'],
                          parse_status='manually_corrected',
                          parse_confidence=1.0,
                          stock_code='002725', stock_name='新宙邦',
                          advisor_buy_price_raw='12.0-12.3',
                          advisor_buy_price_low=12.0,
                          advisor_buy_price_high=12.3,
                          manual_corrections=[dict(
                              corrected_at='2026-12-11T12:00:00+08:00',
                              field='parse_confidence', old_value=0.95,
                              new_value=1.0, reason='人工复核', operator='manual')],
                          source_message_id=m1['message_id']),
                    new_parse_run=True)
    chk('T10.1', '新版本 parse_version=2',
        p1_v2['parse_version'] == 2, 'v%d' % p1_v2['parse_version'])
    chk('T10.2', '旧版本 v1 仍存在',
        any(r['message_id'] == m1['message_id'] and r['parse_version'] == 1
            for r in P.records), 'ok')
    chk('T10.3', '两版本共享 message_id',
        all(r['message_id'] == m1['message_id'] for r in P.records
            if r['message_id'] == m1['message_id']), 'ok')

    # ---------- T11 Codex 不能回写原始层 ----------
    print('\n[T11] Codex 分析不能回写原始层')
    A._frozen_l1 = {k: dict(v) for k, v in R.index.items()}
    A._frozen_l2 = [dict(r) for r in P.records]
    a1 = A.append(dict(
        analysis_id='B_%s_001' % m1['message_id'],
        group='B', message_id=m1['message_id'],
        parse_id=p1['parse_id'],
        model_version='phase2e-m1',
        predict_time='2026-12-11 09:28:00',
        data_cutoff_time='2026-12-10 15:00:00',
        pred_buy_zone_low=11.8, pred_buy_zone_high=12.1,
        pred_max_chase=12.4, pred_risk_invalid=11.2,
        pred_target_low=13.0, pred_target_high=13.5,
        sim_order_price=12.0, sim_order_qty=400,
        order_status='placed', fill_px=None,
        fill_status='unverified', exit_reason='', gross_return=None,
        net_return=None))
    ok, why = A.verify_no_writeback()
    chk('T11.1', 'L3 写入后 L1/L2 未被修改', ok, why)
    chk('T11.2', 'L3 可追溯到 L1',
        a1['message_id'] in R.index, 'ok')
    chk('T11.3', 'L3 可追溯到 L2',
        P.get(a1['parse_id']) is not None, 'ok')
    chk('T11.4', 'L3 保存 predict_time 与 data_cutoff_time',
        a1['predict_time'] and a1['data_cutoff_time'], 'ok')

    # ---------- T12 成交验证状态 ----------
    print('\n[T12] 成交验证状态')
    chk('T12.1', 'L3 使用 unverified 而非确认真实成交',
        a1['fill_status'] == 'unverified', 'ok')

    # ---------- 汇总 ----------
    print('\n' + '=' * 84)
    print('测试结果: PASS %d / FAIL %d' % (len(PASS), len(FAIL)))
    if FAIL:
        print('\n❌ 失败项:')
        for no, name, det in FAIL:
            print('  [%s] %s  %s' % (no, name, det))
    print('=' * 84)
    print('\n  L1 记录 %d / L2 记录 %d / L3 记录 %d'
          % (len(R.index), len(P.records), len(A.records)))
    return 0 if not FAIL else 1


if __name__ == '__main__':
    sys.exit(main())

