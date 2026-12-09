import http.client, ssl, socket, json, time

HOST = 'quantdata888.duckdns.org'
IP = '38.76.160.225'
TOKEN_FILE = os.environ.get('TUSHARE_TOKEN_FILE', '')  # 可选：从文件读 Token

def load_token():
    tok = os.environ.get('TUSHARE_TOKEN', '').strip()
    if tok:
        return tok
    raw = open(TOKEN_FILE, 'rb').read()
    for enc in ('utf-8-sig', 'utf-8', 'gbk'):
        try:
            return raw.decode(enc).strip().splitlines()[0].strip().strip('"\'')
        except Exception:
            continue
    raise RuntimeError('token decode failed')

class Conn(http.client.HTTPSConnection):
    """跳过 SNI 的 HTTPS 连接：域名 SNI 会被中断，但纯 IP 握手可通。"""
    def __init__(self, timeout=120):
        super().__init__(HOST, 443, timeout=timeout)
    def connect(self):
        sock = socket.create_connection((IP, self.port), self.timeout)
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        self.sock = ctx.wrap_socket(sock, server_hostname=None)

_last = [0.0]
MIN_INTERVAL = 0.34

def call(api_name, params=None, fields='', retries=4, min_interval=MIN_INTERVAL):
    body = json.dumps({'api_name': api_name, 'token': load_token(),
                       'params': params or {}, 'fields': fields}).encode()
    err = None
    for attempt in range(retries):
        gap = min_interval - (time.time() - _last[0])
        if gap > 0:
            time.sleep(gap)
        try:
            c = Conn()
            c.request('POST', '/', body=body, headers={'Content-Type': 'application/json'})
            r = c.getresponse()
            raw = r.read()
            c.close()
            _last[0] = time.time()
            js = json.loads(raw)
            if js.get('code') == 0:
                return js['data']
            msg = str(js.get('msg'))
            err = 'code=%s %s' % (js.get('code'), msg)
            if '每分钟' in msg or '频繁' in msg or 'limit' in msg.lower():
                time.sleep(4 + attempt * 4); continue
            if js.get('code') in (2003,) or 'not purchased' in msg.lower():
                raise PermissionError(msg)
            time.sleep(1.5 + attempt); continue
        except PermissionError:
            raise
        except Exception as e:
            err = repr(e)
            _last[0] = time.time()
            time.sleep(2 + attempt * 2)
    raise RuntimeError('%s failed: %s' % (api_name, err))

def to_df(data):
    import pandas as pd
    if not data or not data.get('fields'):
        return pd.DataFrame()
    return pd.DataFrame(data['items'], columns=data['fields'])
