# -*- coding: utf-8 -*-
"""消息类型分类器

三类：
  RECOMMENDATION  每日真实推荐（可进入交易决策）
  RECAP           盘中复盘 / 营销宣传（不可作为推荐）
  FORWARD_HISTORY 转发聊天记录（历史归档，不可作为推荐）
  UNKNOWN         无法确定 -> 标记待人工确认，默认不可交易

判定依据全部来自真实消息样本（2026-12-08 ~ 2026-12-10 共 13 条）。
"""
import re
import datetime

# 类型
RECOMMENDATION = 'recommendation'
RECAP = 'recap'
FORWARD_HISTORY = 'forward_history'
UNKNOWN = 'unknown'

# 可交易（只有推荐）
TRADABLE_TYPES = {RECOMMENDATION}

# ---------- 特征词（来自真实样本）----------

# 每日推荐：12-09「12月9号👇【强势股票】收到了吗？」、12-10「12月10号👇【强势股票】收到了吗？」
RE_RECO_TITLE = re.compile(r'(\d{1,2}月\d{1,2}[日号]?\s*)?[【\[]?\s*强势股票\s*[】\]]?\s*收到了吗')
RE_RECO_TITLE2 = re.compile(r'^\s*\d{1,2}月\d{1,2}[日号]?\s*[👇]?\s*[【\[]?\s*强势')

# 转发聊天记录
RE_FORWARD = re.compile(r'聊天记录')
RE_FORWARD_MSG = re.compile(r'wxid_[a-z0-9]+:')

# 复盘/宣传特征
RECAP_MARKERS = [
    '涨停', '赚', '获利', '内部', '精准', '买点', '卖点', '照抄',
    '免费', '付费', '598', '不要做选择题', '单独', '记录都在',
    '随便赚', '你但凡听我一句', '能不能赚钱', '带你办',
    '回复【', '回复[', '服务期', '怎么办理',
]

# 时间窗口（A股开盘前）
RECO_WINDOW = (datetime.time(9, 0), datetime.time(9, 45))


def _count_markers(text):
    return sum(1 for m in RECAP_MARKERS if m in text)


def classify(raw_text, codes, msg_time):
    """返回 dict(type, confidence, reasons, needs_review)

    codes: [(name, code), ...]
    msg_time: datetime
    """
    text = raw_text or ''
    n_codes = len(codes or [])
    reasons = []

    # ---- 1. 转发聊天记录 ----
    if RE_FORWARD.search(text) or RE_FORWARD_MSG.search(text) or n_codes > 10:
        reasons.append('含"聊天记录"或 wxid 前缀，或股票数>10（实际 %d）' % n_codes)
        return dict(type=FORWARD_HISTORY, confidence='high',
                    reasons=reasons, needs_review=False)

    # ---- 2. 每日推荐 ----
    if RE_RECO_TITLE.search(text) or RE_RECO_TITLE2.search(text):
        tm = msg_time.time() if msg_time else None
        in_window = (tm is not None and RECO_WINDOW[0] <= tm <= RECO_WINDOW[1])
        reasons.append('标题含"强势股票收到了吗"')
        # 关键：有推荐标题但解析出 0 只股票 -> 必须告警，不能当作有效推荐
        if n_codes == 0:
            reasons.append('⚠️ 有推荐标题但解析出 0 只股票（可能是代码格式异常/解析失败），需人工确认')
            return dict(type=UNKNOWN, confidence='low',
                        reasons=reasons, needs_review=True)
        if in_window:
            reasons.append('发送时间 %s 在推荐窗口 09:00-09:45 内' % tm.strftime('%H:%M'))
            return dict(type=RECOMMENDATION, confidence='high',
                        reasons=reasons, needs_review=False)
        reasons.append('⚠️ 发送时间 %s 不在 09:00-09:45 窗口，标记待人工确认' % (tm.strftime('%H:%M') if tm else '?'))
        return dict(type=UNKNOWN, confidence='medium',
                    reasons=reasons, needs_review=True)

    # ---- 3. 复盘/宣传 ----
    marks = _count_markers(text)
    if marks >= 2:
        reasons.append('命中 %d 个宣传/复盘特征词' % marks)
        hit = [m for m in RECAP_MARKERS if m in text][:5]
        reasons.append('命中词: %s' % '、'.join(hit))
        return dict(type=RECAP, confidence='high' if marks >= 3 else 'medium',
                    reasons=reasons, needs_review=False)

    # ---- 4. 有时间窗但无标题的有代码消息 ----
    if n_codes > 0:
        tm = msg_time.time() if msg_time else None
        if tm is not None and RECO_WINDOW[0] <= tm <= RECO_WINDOW[1]:
            reasons.append('无明确标题，但发送时间在推荐窗口内且有 %d 只股票' % n_codes)
            return dict(type=UNKNOWN, confidence='low',
                        reasons=reasons, needs_review=True)
        reasons.append('有 %d 只股票但无推荐标题、无宣传特征、不在推荐窗口' % n_codes)
        return dict(type=UNKNOWN, confidence='low',
                    reasons=reasons, needs_review=True)

    reasons.append('无股票代码')
    return dict(type=UNKNOWN, confidence='low', reasons=reasons, needs_review=True)


def is_tradable(msg_type):
    return msg_type in TRADABLE_TYPES
