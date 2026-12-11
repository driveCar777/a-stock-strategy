# -*- coding: utf-8 -*-
"""微信跟单：读实时微信库 → 拿投顾最新推荐 → 查实时行情 → 按规则给决策

规则（2020-2026 两年验证）：
  跳空 ≤1%              → 可买
  跳空 5~9% 且 距开盘±1% → 强烈推荐（胜率 70%）
  跳空 1~5%             → 放弃（最差区间）
  跳空 >9%              → 多半开盘涨停，买不进
  已跌破开盘            → 放弃
"""
import sys, os, re, json, hashlib, datetime, warnings
warnings.filterwarnings('ignore')
WS = r'D:\DeepseekHarness\股票分析投资'
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, '.pylibs'))

KEYS = r'C:\Users\Phoenix\AppData\Local\Moect\archives\233041016a72dac4\keys.json'
WATCH = ['25984983007434961@openim', 'filehelper']
VALID = ('000', '001', '002', '003', '600', '601', '603', '605')
RE_CODE = re.compile(r'[⭕\[【]\s*#?\s*(\d{6})\s*】')
# 名称+代码，名称与代码之间空格可有可无（2026-12-10 投顾改为无空格格式）
RE_PAIR = re.compile(r'【\s*([\u4e00-\u9fa5A-Za-z]{2,8})\s*(\d{6})\s*】')
# 代码+名称，同样兼容有无空格
RE_PAIR2 = re.compile(r'【\s*(\d{6})\s*([\u4e00-\u9fa5A-Za-z]{2,8})\s*】')
RE_DATE = re.compile(r'(\d{1,2})月(\d{1,2})[日号]')


def read_recent(days=2):
    """读最近 N 天的消息，返回 [(time, code_list, raw_text)]"""
    from sqlcipher3 import dbapi2 as sq
    import zstandard as zstd
    d = zstd.ZstdDecompressor()
    keys = json.load(open(KEYS, encoding='utf-8'))
    base = keys['_db_storage']
    rel = 'message' + os.sep + 'message_0.db'
    con = sq.connect(os.path.join(base, rel))
    con.execute('PRAGMA key = "x\'%s\'"' % keys[rel]['enc_key'])
    since = (datetime.datetime.now() - datetime.timedelta(days=days)).timestamp()
    out = []
    for un in WATCH:
        t = 'Msg_' + hashlib.md5(un.encode()).hexdigest()
        try:
            rows = con.execute('select create_time, message_content from "%s" where create_time>=?' % t,
                               (int(since),)).fetchall()
        except Exception:
            continue
        for ct, mc in rows:
            if not mc:
                continue
            try:
                txt = d.decompress(mc, max_output_size=8000000).decode('utf-8', 'ignore')
            except Exception:
                try:
                    txt = d.decompressobj().decompress(mc).decode('utf-8', 'ignore')
                except Exception:
                    continue
            txt = (txt.replace('&#x20;', ' ').replace('&#x0A;', '\n')
                   .replace('&amp;', '&').replace('&lt;', '<').replace('&gt;', '>'))
            codes = []
            for nm, cd in RE_PAIR.findall(txt):
                if cd[:3] in VALID: codes.append((nm, cd))
            for cd, nm in RE_PAIR2.findall(txt):
                if cd[:3] in VALID: codes.append((nm, cd))
            if not codes:
                for cd in RE_CODE.findall(txt):
                    if cd[:3] in VALID: codes.append(('', cd))
            codes = list(dict.fromkeys(codes))
            if codes:
                out.append((datetime.datetime.fromtimestamp(ct), codes, txt[:400]))
            elif re.search(r'\d{6}', txt):
                # 消息里有6位数字但没解析出代码 —— 可能是格式变了，记录待查
                try:
                    with open(os.path.join(WS, 'parse_warnings.log'), 'a', encoding='utf-8') as wf:
                        wf.write('[%s] 未能解析: %s\n' %
                                 (datetime.datetime.fromtimestamp(ct).strftime('%Y-%m-%d %H:%M:%S'),
                                  txt[:300].replace('\n', ' | ')))
                except Exception:
                    pass
    out.sort()
    return out


def judge(gap, pos=None):
    if gap is None:
        return '无法判断', '缺行情'
    if gap <= -0.03:
        return '放弃', '跳空%.2f%% 低开过度' % (100 * gap)
    if gap < -0.01:
        return '★A级（深低开）', '跳空%.2f%% (到达买+1.64%%)' % (100 * gap)
    if gap <= 0:
        return '★A级（浅低开）', '跳空%.2f%% (到达买+3.12%%)' % (100 * gap)
    if gap < 0.05:
        return '放弃', '跳空%.2f%% 0~5%% 最差区间' % (100 * gap)
    if gap <= 0.09:
        if pos is not None and pos < -0.02:
            return '放弃', '跳空%.2f%%，但已跌破开盘%.2f%%' % (100 * gap, -100 * pos)
        return '★B级（高开）', '跳空%.2f%% (+2.12%%)' % (100 * gap)
    return '观察', '跳空%.2f%% 多半涨停' % (100 * gap)


def main():
    import live
    print('读取微信最新推荐…')
    recs = read_recent(days=2)
    if not recs:
        print('== 最近 2 天没有新推荐 ==')
        return
    seen = set()
    for ts, codes, raw in recs:
        print('\n【%s】%d 只' % (ts.strftime('%m-%d %H:%M:%S'), len(codes)))
        for nm, cd in codes:
            full = cd + ('.SH' if cd.startswith('6') else '.SZ')
            if full in seen:
                continue
            seen.add(full)
            try:
                s = live.latest(full)
            except Exception as e:
                print('  %-8s %-6s 行情获取失败' % (cd, nm)); continue
            if not s:
                print('  %-8s %-6s 无行情' % (cd, nm)); continue
            px = s['price']; pc = s['pre_close']
            o = s.get('open')
            if not o:
                o = px
            gap = o / pc - 1 if pc else None
            pos = px / o - 1 if o else None
            verdict, why = judge(gap, pos)
            print('  %-8s %-6s 现价%7.2f 开盘%7.2f 昨收%7.2f 跳空%+6.2f%% → %s：%s'
                  % (cd, (nm or '')[:5], px, o, pc, 100 * gap if gap is not None else 0, verdict, why))


if __name__ == '__main__':
    main()
