# -*- coding: utf-8 -*-
"""把投顾跟单项目整理进仓库 advisor_follow/，并脱敏

处理：
  1. 复制源码
  2. Server酱 SendKey -> 从环境变量 SERVERCHAN_KEY 读取
  3. 硬编码 Windows 用户路径 -> 改为相对/可配置
  4. Moect keys 路径 -> 从环境变量 MOECT_KEYS 读取，带默认值
  5. Token 文件路径 -> 从环境变量 TUSHARE_TOKEN 优先
"""
import os
import re
import shutil

SRC = r'D:\DeepseekHarness\股票分析投资'
DST = os.path.join(SRC, 'advisor_follow')

FILES = [
    # 信号采集
    'wechat_recs.py', 'wechat_pick.py', 'clipboard_watch.py', 'archive_recs.py',
    # 策略判断 / 研究
    'dynamic_entry.py', 'analyze_intraday.py', 'analyze_t10.py',
    # 回测成交
    'canonical.py', 'bt_newrule.py', 'wechat_backtest.py', 'wechat_bt_5k.py',
    'validate_rule.py', 'sweep_auction.py', 'sweep_11years.py',
    'test_morning.py', 'test_auction.py', 'bt_clean.py', 'daily_sim.py',
    'exit_test.py', 'exit_5k.py',
    # GUI
    'wechat_gui.py', 'stock_app.py',
    # 守护与推送
    'wechat_auto.py',
    # 公共模块
    'live.py', 'apiclient.py', 'recs.py', 'engine.py', 'strategies.py', 'scan.py',
]


def sanitize(name, txt):
    """返回 (新内容, 改动说明)"""
    notes = []
    orig = txt

    if name == 'wechat_auto.py':
        # 1) SendKey 改为环境变量
        m = re.search(r"SENDKEY\s*=\s*'([^']+)'", txt)
        if m:
            txt = txt.replace(m.group(0),
                              "SENDKEY = os.environ.get('SERVERCHAN_KEY', '')  # 从环境变量读取")
            notes.append('Server酱 SendKey 改为环境变量 SERVERCHAN_KEY')
        # 2) 补充 os 导入（若已有则跳过）
        if 'import os' not in txt.split('\n')[0:20].__str__():
            if '\nimport os' not in txt:
                txt = txt.replace('import sys, os, time', 'import sys, os, time')
        # 3) push 前检查 key
        txt = txt.replace(
            "    try:\n        url = 'https://sctapi.ftqq.com/%s.send' % SENDKEY",
            "    if not SENDKEY:\n        log('未设置 SERVERCHAN_KEY，跳过微信推送')\n        return None\n    try:\n        url = 'https://sctapi.ftqq.com/%s.send' % SENDKEY")

    if name in ('wechat_recs.py', 'wechat_pick.py', 'archive_recs.py'):
        # Moect keys 路径改为可配置（用 lambda 避免反斜杠被 re 转义）
        new_keys = ("KEYS = os.environ.get('MOECT_KEYS', "
                    "'C:/Users/<USER>/AppData/Local/Moect/archives/<archives>/keys.json')")
        new_txt, n = re.subn(r"KEYS\s*=\s*r'[^']*keys\.json'",
                             lambda m: new_keys, txt)
        if n:
            txt = new_txt
            notes.append('Moect keys.json 路径改为环境变量 MOECT_KEYS')

    if name == 'apiclient.py':
        new_tok = ("TOKEN_FILE = os.environ.get('TUSHARE_TOKEN_FILE', '')  "
                   "# 可选：从文件读 Token")
        txt, n = re.subn(r"TOKEN_FILE\s*=\s*r'[^']*'", lambda m: new_tok, txt)
        if n:
            notes.append('Token 文件路径改为环境变量 TUSHARE_TOKEN_FILE')
        # 优先环境变量
        if "def load_token():\n    raw = open(TOKEN_FILE, 'rb').read()" in txt:
            txt = txt.replace(
                "def load_token():\n    raw = open(TOKEN_FILE, 'rb').read()",
                "def load_token():\n    tok = os.environ.get('TUSHARE_TOKEN', '').strip()\n"
                "    if tok:\n        return tok\n    raw = open(TOKEN_FILE, 'rb').read()")
            notes.append('优先从环境变量 TUSHARE_TOKEN 读取')

    # 统一处理 Windows 用户名路径（保留结构但匿名化）
    def anon(m):
        return m.group(0).replace('Phoenix', '<USER>')
    txt2 = re.sub(r'C:[\\/]+Users[\\/]+Phoenix', 'C:/Users/<USER>', txt)
    if txt2 != txt:
        notes.append('匿名化 Windows 用户路径')
        txt = txt2

    return txt, notes


def main():
    os.makedirs(DST, exist_ok=True)
    copied, changed, missing = [], [], []
    for f in FILES:
        src = os.path.join(SRC, f)
        if not os.path.exists(src):
            missing.append(f)
            continue
        txt = open(src, encoding='utf-8', errors='ignore').read()
        new, notes = sanitize(f, txt)
        if new != txt:
            changed.append((f, notes))
        with open(os.path.join(DST, f), 'w', encoding='utf-8', newline='\n') as out:
            out.write(new)
        copied.append(f)

    print('已复制 %d 个文件到 advisor_follow/' % len(copied))
    print('\n脱敏改动：')
    for f, notes in changed:
        print('  %-24s %s' % (f, '; '.join(notes)))
    if missing:
        print('\n缺失文件：', missing)


if __name__ == '__main__':
    main()
