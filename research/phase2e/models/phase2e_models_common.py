# -*- coding: utf-8 -*-
r"""phase2e 阶段2：五种价格区间模型的公共定义

统一输出字段（用户指定 12 项）：
  1. buy_zone_low           合理买入区间下限
  2. buy_zone_high          合理买入区间上限
  3. preferred_entry        优先关注买价
  4. max_chase_price        最高可接受追价
  5. risk_invalid_price     风险失效参考价
  6. target_zone_low        预期止盈区间下限
  7. target_zone_high       预期止盈区间上限
  8. model_state            模型状态
  9. predict_time           预测时间
 10. data_cutoff_time       数据截止时间
 11. params_json            使用的参数
 12. data_quality           数据质量状态

模型状态（用户要求，不得强行给每条样本生成区间）：
  buy_zone       价格进入合理区间，可考虑买入
  wait           价格不在区间但未失效，继续等待
  abandon        条件不满足/风险过高，放弃
  insufficient_data  数据不足，无法判断

设计原则：
  * 不融合、不调参：参数为**先验默认值**，锁定后不做历史优化
  * 盘前模型 data_cutoff = T-1 收盘
  * 盘中模型 data_cutoff = 预测时点，只用已完成分钟K线
  * 禁止用信号K线收盘价同时判断和成交（本阶段只输出区间，不涉成交）
"""
import os
import sys
import json

WS = r'D:\DeepseekHarness\股票分析投资'
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, '.pylibs'))
sys.path.insert(0, r'C:\Users\Phoenix\.pylibs')
import pandas as pd

OUT = os.path.join(WS, 'research', 'phase2e', 'outputs')

MODEL_VERSION = 'phase2e-m1'

# 统一输出列（顺序固定）
OUTPUT_COLS = [
    'model_name', 'model_version',
    'message_id', 'stock_code', 'stock_name', 'target_trade_date',
    'predict_time', 'data_cutoff_time', 'data_cutoff_kind',
    'model_state', 'state_reason',
    'buy_zone_low', 'buy_zone_high', 'preferred_entry', 'max_chase_price',
    'risk_invalid_price', 'target_zone_low', 'target_zone_high',
    'params_json', 'data_quality', 'note',
]

# 状态常量
S_BUY = 'buy_zone'
S_WAIT = 'wait'
S_ABANDON = 'abandon'
S_NODATA = 'insufficient_data'


def rnd(x, nd=3):
    """价格四舍五入；None 透传"""
    if x is None:
        return None
    try:
        return round(float(x), nd)
    except (TypeError, ValueError):
        return None


def make_row(model_name, r, state, reason,
             bz_low=None, bz_high=None, pref=None, chase=None,
             risk=None, tz_low=None, tz_high=None,
             params=None, data_quality='ok', note='',
             predict_time=None, cutoff=None, cutoff_kind=None):
    """构造统一格式的一条输出"""
    if params is not None and not isinstance(params, str):
        params = json.dumps(params, ensure_ascii=False, sort_keys=True)
    return dict(
        model_name=model_name,
        model_version=MODEL_VERSION,
        message_id=r.get('message_id'),
        stock_code=str(r.get('stock_code')),
        stock_name=r.get('stock_name'),
        target_trade_date=r.get('target_trade_date'),
        predict_time=predict_time,
        data_cutoff_time=cutoff,
        data_cutoff_kind=cutoff_kind,
        model_state=state,
        state_reason=reason,
        buy_zone_low=rnd(bz_low),
        buy_zone_high=rnd(bz_high),
        preferred_entry=rnd(pref),
        max_chase_price=rnd(chase),
        risk_invalid_price=rnd(risk),
        target_zone_low=rnd(tz_low),
        target_zone_high=rnd(tz_high),
        params_json=params or '',
        data_quality=data_quality,
        note=note,
    )


def load_premarket_features():
    """盘前特征（已审计，520 行 × 60 列）"""
    p = os.path.join(OUT, 'phase2e_model_features.csv')
    df = pd.read_csv(p, encoding='utf-8-sig', dtype={
        'message_id': str, 'stock_code': str, 'stock_name': str,
        'target_trade_date': str, 'pattern': str, 'industry': str})
    return df


def load_intraday_features():
    """盘中特征（已审计，2080 行 × 19 列）"""
    p = os.path.join(OUT, 'phase2e_intraday_features.csv')
    df = pd.read_csv(p, encoding='utf-8-sig', dtype={
        'message_id': str, 'stock_code': str, 'target_trade_date': str,
        'predict_time': str, 'last_bar': str, 'state': str})
    return df


def save_model_output(name, rows):
    """保存单模型输出（不覆盖其他模型）"""
    df = pd.DataFrame(rows, columns=OUTPUT_COLS)
    p = os.path.join(OUT, 'phase2e_zone_%s.csv' % name)
    df.to_csv(p, index=False, encoding='utf-8-sig')
    return p, df


def quality_from_row(row, required_fields):
    """数据质量判定

    规则：
      * 必需字段缺失 -> insufficient_data
      * 2026 H2 的静态代理字段（is_st/industry/float_mv）只标记 quality=proxy
        不参与硬性过滤（用户要求）
    """
    miss = [f for f in required_fields
            if row.get(f) is None or (isinstance(row.get(f), float)
                                      and pd.isna(row.get(f)))]
    if miss:
        return 'missing:%s' % ','.join(miss), S_NODATA
    q = 'ok'
    # 2026 H2 的静态代理标记（不使用，仅留痕）
    code = str(row.get('stock_code', ''))
    d8 = str(row.get('target_trade_date', ''))
    if d8 > '20260424':
        q = 'ok_daily_from_minute'   # 日线由分钟聚合
    return q, None
