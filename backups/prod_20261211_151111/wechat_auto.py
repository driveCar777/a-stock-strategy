# -*- coding: utf-8 -*-
"""微信跟单守护：09:25-09:45 每 30 秒扫一次微信，读到投顾推荐立即分析并通知

用法：pythonw wechat_auto.py       （无窗口后台跑）
      python wechat_auto.py --now  （立即跑一次，测试用）
"""
import sys, os, time, json, re, datetime, hashlib, subprocess, warnings
warnings.filterwarnings('ignore')
WS = r'D:\DeepseekHarness\股票分析投资'
sys.path.insert(0, WS)
sys.path.insert(0, os.path.join(WS, '.pylibs'))

LOG = os.path.join(WS, 'wechat_auto.log')
START = (9, 25)
END = (9, 45)
INTERVAL = 30
NOTIFY_FILE = os.path.join(WS, 'wechat_alert.txt')


def log(msg):
    line = '[%s] %s' % (datetime.datetime.now().strftime('%m-%d %H:%M:%S'), msg)
    try:
        with open(LOG, 'a', encoding='utf-8') as f:
            f.write(line + '\n')
    except Exception:
        pass


def toast(title, body):
    """Windows 原生通知 + 弹窗"""
    try:
        ps = (
            "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType=WindowsRuntime] > $null;"
            "$t = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02);"
            "$x = $t.GetElementsByTagName('text');"
            "$x.Item(0).AppendChild($t.CreateTextNode('%s')) > $null;"
            "$x.Item(1).AppendChild($t.CreateTextNode('%s')) > $null;"
            "$n = [Windows.UI.Notifications.ToastNotification]::new($t);"
            "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('微信跟单').Show($n)"
        ) % (title.replace("'", ''), body.replace("'", '')[:200])
        subprocess.run(['powershell', '-NoProfile', '-Command', ps],
                       capture_output=True, timeout=15)
    except Exception:
        pass
    try:
        subprocess.Popen(['msg', '*', '/TIME:0', '%s\n\n%s' % (title, body)])
    except Exception:
        pass


SENDKEY = 'SCT494040TBM9IqhOKd25ly41j0CN1bHU4'


def push_wechat(title, body):
    """Server酱 推送到手机微信（免费版每天 5 条）"""
    import urllib.request, urllib.parse
    try:
        url = 'https://sctapi.ftqq.com/%s.send' % SENDKEY
        data = urllib.parse.urlencode({'title': title[:32], 'desp': body}).encode('utf-8')
        req = urllib.request.Request(url, data=data, method='POST',
                                     headers={'Content-Type': 'application/x-www-form-urlencoded'})
        resp = urllib.request.urlopen(req, timeout=20).read().decode('utf-8', 'ignore')
        log('微信推送: %s' % resp[:120])
        return resp
    except Exception as e:
        log('微信推送失败: %r' % (e,))
        return None


def already_seen(key):
    try:
        seen = json.load(open(os.path.join(WS, 'wechat_seen.json'), encoding='utf-8'))
    except Exception:
        seen = []
    return key in seen


def mark_seen(key):
    path = os.path.join(WS, 'wechat_seen.json')
    try:
        seen = json.load(open(path, encoding='utf-8'))
    except Exception:
        seen = []
    seen.append(key)
    json.dump(seen[-200:], open(path, 'w', encoding='utf-8'))


def scan_once():
    """扫描一次，返回 (推荐列表, 消息时间) 或 (None, None)"""
    import wechat_pick as W
    import live
    recs = W.read_recent(days=1)
    if not recs:
        return None, None
    # 只认最近 15 分钟内发的新消息，避免对旧消息重复报警
    cutoff = datetime.datetime.now() - datetime.timedelta(minutes=15)
    recs = [r for r in recs if r[0] >= cutoff]
    if not recs:
        return None, None
    # 只取最新一条含代码的消息
    ts, codes, raw = recs[-1]
    # 转发聊天记录含全部历史：只取最后一天（5 只）
    if len(codes) > 10:
        codes = codes[-5:]
    key = ts.strftime('%Y%m%d%H%M%S') + '|' + ','.join(c for _, c in codes)
    if already_seen(key):
        return None, None
    out = []
    seen = set()
    for nm, cd in codes:
        if cd in seen:
            continue
        seen.add(cd)
        full = cd + ('.SH' if cd.startswith('6') else '.SZ')
        try:
            s = live.latest(full)
            if not s:
                continue
            px = s['price']; pc = s['pre_close']
            o = s.get('open') or s.get('today_open')
            if not o:
                a = live.recent_daily(full)
                if a is not None and len(a) and 'day_o' in a:
                    o = float(a.iloc[-1]['day_o'])
            if not o or not pc:
                continue
            gap = o / pc - 1
            pos = px / o - 1
            verdict, why = W.judge(gap, pos)
            out.append(dict(code=cd, name=nm, px=px, open=o, pc=pc,
                            gap=gap, pos=pos, verdict=verdict, why=why))
        except Exception:
            continue
    return out, ts


def format_title(picks, ts):
    """推送标题（Server酱上限 32 字）"""
    buys = [p for p in picks if p['verdict'].startswith('★')]
    if not buys:
        return '⛔不建议买入 %s' % ts.strftime('%m-%d')
    names = '、'.join(p['name'] for p in buys[:2])
    t = '✅可买%d只 %s' % (len(buys), names)
    return t[:32]


def format_alert(picks, ts):
    """生成告警消息

    重要：Server酱 desp 按 Markdown 渲染，单个换行会被折叠成空格。
    必须用空行（\n\n）分段，列表项之间用单换行。
    """
    scan = datetime.datetime.now().strftime('%H:%M:%S')
    buys = [p for p in picks if p['verdict'].startswith('★')]
    skip = [p for p in picks if p not in buys]

    L = []
    L.append('### 微信跟单 %s' % ts.strftime('%m-%d %H:%M'))
    L.append('')
    L.append('消息 **%s** ｜ 扫描 %s ｜ 共 %d 只'
             % (ts.strftime('%H:%M:%S'), scan, len(picks)))
    L.append('')

    if buys:
        L.append('## ✅ 可买 %d 只' % len(buys))
        L.append('')
        for i, p in enumerate(buys, 1):
            L.append('**%d. %s（%s）**' % (i, p['name'], p['code']))
            L.append('')
            L.append('- 现价 **%.2f**' % p['px'])
            L.append('- 跳空 **%+.2f%%**' % (100 * p['gap']))
            if p.get('pos') is not None:
                L.append('- 相对开盘 **%+.2f%%**' % (100 * p['pos']))
            L.append('- 评级 **%s**' % p['verdict'])
            L.append('')
    else:
        L.append('## ⛔ 今日不建议买入')
        L.append('')

    if skip:
        L.append('---')
        L.append('')
        L.append('**⛔ 放弃 %d 只**' % len(skip))
        L.append('')
        for p in skip:
            L.append('- **%s（%s）**：%s' % (p['name'], p['code'], p['why']))
        L.append('')

    L.append('---')
    L.append('')
    L.append('> 仅供参考，不构成投资建议')
    return '\n'.join(L), buys


def run(now=False):
    if now:
        picks, ts = scan_once()
        if not picks:
            print('没有新推荐'); return
        msg, buys = format_alert(picks, ts)
        print(msg)
        open(NOTIFY_FILE, 'w', encoding='utf-8').write(msg)
        toast('微信跟单 · 抓到推荐', msg)
        push_wechat(format_title(picks, ts), msg)
        return

    log('守护启动，窗口 %02d:%02d-%02d:%02d，间隔 %ds' % (*START, *END, INTERVAL))
    while True:
        nowdt = datetime.datetime.now()
        st = nowdt.replace(hour=START[0], minute=START[1], second=0, microsecond=0)
        et = nowdt.replace(hour=END[0], minute=END[1], second=0, microsecond=0)
        if nowdt < st:
            time.sleep(20); continue
        if nowdt > et:
            log('已过 %02d:%02d，退出' % END); break
        try:
            picks, ts = scan_once()
            if picks:
                msg, buys = format_alert(picks, ts)
                log('抓到推荐：%d 只，可买 %d 只' % (len(picks), len(buys)))
                open(NOTIFY_FILE, 'w', encoding='utf-8').write(msg)
                toast('微信跟单 · 抓到推荐', msg)
                push_wechat(format_title(picks, ts), msg)
                mark_seen(ts.strftime('%Y%m%d%H%M%S') + '|' + ','.join(p['code'] for p in picks))
                break
        except Exception as e:
            log('扫描出错 %r' % (e,))
        time.sleep(INTERVAL)
    log('守护结束')


if __name__ == '__main__':
    run(now='--now' in sys.argv)
