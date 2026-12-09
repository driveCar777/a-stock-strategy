# -*- coding: utf-8 -*-
"""从实时微信库提取投顾历史推荐（含精确发送时间）

微信转发聊天记录的结构：
  <dataitem>
      <datadesc>正文（空格被编码成 &#x20;）</datadesc>
      <sourcetime>2026-10-26 09:30:25</sourcetime>
      <srcMsgCreateTime>1792978225</srcMsgCreateTime>
  </dataitem>

输出 wechat_recs.csv: send_time, date, advisor, n, codes, names
"""
import sys, os, re, json, hashlib, datetime
sys.path.insert(0, r'D:\DeepseekHarness\股票分析投资\.pylibs')
from sqlcipher3 import dbapi2 as sq
import zstandard as zstd
import pandas as pd

KEYS = os.environ.get('MOECT_KEYS', 'C:/Users/<USER>/AppData/Local/Moect/archives/<archives>/keys.json')
OUT = r'D:\DeepseekHarness\股票分析投资\wechat_recs.csv'
VALID = ('000', '001', '002', '003', '300', '301', '600', '601', '603', '605', '688')

RE_ITEM = re.compile(r'<dataitem[ >].*?</dataitem>', re.S)
RE_DESC = re.compile(r'<datadesc>(.*?)</datadesc>', re.S)
RE_ST = re.compile(r'<sourcetime>(.*?)</sourcetime>')
RE_EPOCH = re.compile(r'<srcMsgCreateTime>(\d{9,11})</srcMsgCreateTime>')
RE_SNAME = re.compile(r'<sourcename>(.*?)</sourcename>')
RE_LIC = re.compile(r'([\u4e00-\u9fa5]{2,4})\s*[：:]?\s*[（(]?\s*(A09\d{10})')
RE_PAIR = re.compile(r'【\s*([\u4e00-\u9fa5A-Za-z]{2,8})\s+(\d{6})\s*】')
RE_PAIR2 = re.compile(r'【\s*(\d{6})\s*([\u4e00-\u9fa5A-Za-z]{2,8})\s*】')

d = zstd.ZstdDecompressor()


def live_db():
    keys = json.load(open(KEYS, encoding='utf-8'))
    base = keys['_db_storage']
    rel = 'message' + os.sep + 'message_0.db'
    con = sq.connect(os.path.join(base, rel))
    con.execute('PRAGMA key = "x\'%s\'"' % keys[rel]['enc_key'])
    return con


def dec(mc):
    if not mc:
        return ''
    for fn in (lambda: d.decompress(mc, max_output_size=8000000),
               lambda: d.decompressobj().decompress(mc)):
        try:
            o = fn()
            return o.decode('utf-8', 'ignore') if isinstance(o, bytes) else str(o)
        except Exception:
            pass
    return ''


def unesc(s):
    return (s.replace('&#x20;', ' ').replace('&#x0A;', '\n').replace('&#x0D;', '\r')
             .replace('&amp;', '&').replace('&lt;', '<').replace('&gt;', '>').replace('&quot;', '"'))


def extract_pairs(text):
    pairs = []
    for nm, cd in RE_PAIR.findall(text):
        if cd[:3] in VALID:
            pairs.append((nm, cd))
    for cd, nm in RE_PAIR2.findall(text):
        if cd[:3] in VALID:
            pairs.append((nm, cd))
    return list(dict.fromkeys(pairs))


def parse_record(txt):
    out = []
    for item in RE_ITEM.findall(txt):
        md = RE_DESC.search(item)
        if not md:
            continue
        desc = unesc(md.group(1))
        pairs = extract_pairs(desc)
        if not pairs:
            continue
        me = RE_EPOCH.search(item)
        if me:
            st = datetime.datetime.fromtimestamp(int(me.group(1)))
        else:
            ms = RE_ST.search(item)
            if not ms:
                continue
            try:
                st = datetime.datetime.strptime(unesc(ms.group(1)).strip(), '%Y-%m-%d %H:%M:%S')
            except ValueError:
                continue
        sn = RE_SNAME.search(item)
        adv = ''
        ml = RE_LIC.search(desc)
        if ml:
            adv = unesc(ml.group(1)) + '|' + ml.group(2)
        out.append((st, unesc(sn.group(1)) if sn else '', pairs, adv))
    return out


if __name__ == '__main__':
    con = live_db()
    t = 'Msg_' + hashlib.md5('filehelper'.encode()).hexdigest()
    rows = []
    for ct, mc in con.execute('select create_time, message_content from "%s" where local_type=81604378673 order by create_time' % t):
        txt = dec(mc)
        if '聊天记录' not in txt[:300]:
            continue
        title = re.search(r'<title>(.*?)</title>', txt)
        title = unesc(title.group(1)) if title else '?'
        got = parse_record(txt)
        print('%-40s %6d字  %3d 条' % (title[:38], len(txt), len(got)))
        for st, sender, pairs, adv in got:
            rows.append(dict(send_time=st, date=st.strftime('%Y-%m-%d'), sender=sender, advisor=adv,
                             title=title, n=len(pairs),
                             codes=' '.join(c for _, c in pairs),
                             names=' '.join(n for n, _ in pairs)))
    df = pd.DataFrame(rows).drop_duplicates(subset=['send_time', 'codes']).sort_values('send_time')
    df.to_csv(OUT, index=False, encoding='utf-8-sig')
    print('\n共 %d 条推荐，覆盖 %d 个日期（%s ~ %s）'
          % (len(df), df.date.nunique(), df.date.min(), df.date.max()))
    print('\n发送时刻分布:')
    print(df.send_time.dt.strftime('%H:%M').value_counts().head(12).to_string())
    print('\n保存:', OUT)
    print()
    print(df.head(10)[['send_time', 'sender', 'n', 'codes']].to_string(index=False))
