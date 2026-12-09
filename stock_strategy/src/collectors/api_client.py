# -*- coding: utf-8 -*-
"""API 客户端：与 Tushare SDK 协议一致（JSON POST），直连 IP 跳过 SNI

该服务域名在 TLS 握手中携带 SNI 会被对端断开，因此必须直连 IP 且清除 SNI。
"""
import os
import sys
import json
import time
import socket
import ssl
import http.client
import datetime

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(os.path.dirname(_HERE))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from config import settings as C


class ApiError(Exception):
    def __init__(self, api, code, msg):
        self.api = api
        self.code = code
        self.msg = msg
        super().__init__('[%s] code=%s msg=%s' % (api, code, msg))


class NoPermission(ApiError):
    pass


class NoDataNow(ApiError):
    """有权限但当前时点无数据（停盘/未同步）"""
    pass


class _Conn(http.client.HTTPSConnection):
    def __init__(self, timeout):
        super().__init__(C.API_HOST, C.API_PORT, timeout=timeout)

    def connect(self):
        sock = socket.create_connection((C.API_IP, self.port), self.timeout)
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        self.sock = ctx.wrap_socket(sock, server_hostname=None)


class ApiClient:
    def __init__(self, token=None):
        self.token = token or C.get_token()
        if not self.token:
            raise RuntimeError(
                '未设置环境变量 %s。\n'
                'PowerShell 临时设置：$env:TUSHARE_TOKEN = "你的Token"\n'
                '永久设置：[Environment]::SetEnvironmentVariable("TUSHARE_TOKEN","你的Token","User")'
                % C.TOKEN_ENV)
        self._last = 0.0
        self.run_id = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
        self.log = []          # [(api, ts_code, params, ok, rows, code, msg, ms)]

    # ---------------- 底层请求 ----------------
    def _throttle(self):
        gap = C.MIN_INTERVAL - (time.time() - self._last)
        if gap > 0:
            time.sleep(gap)
        self._last = time.time()

    def call(self, api, params=None, fields=''):
        """返回 (code, msg, data)；data = {'fields':[], 'items':[]}"""
        params = params or {}
        body = json.dumps({'api_name': api, 'token': self.token,
                           'params': params, 'fields': fields}).encode('utf-8')
        last_err = None
        for attempt in range(C.MAX_RETRIES + 1):
            self._throttle()
            t0 = time.time()
            try:
                c = _Conn(C.REQUEST_TIMEOUT)
                c.request('POST', '/', body=body,
                          headers={'Content-Type': 'application/json'})
                r = c.getresponse()
                raw = r.read().decode('utf-8', 'ignore')
                c.close()
                js = json.loads(raw)
                code = js.get('code')
                msg = str(js.get('msg') or '')
                data = js.get('data') or {}
                rows = len(data.get('items') or [])
                ms = int((time.time() - t0) * 1000)
                self.log.append(dict(api=api, ts_code=params.get('ts_code'),
                                     params=params, ok=(code == 0), rows=rows,
                                     code=code, msg=msg[:200], ms=ms,
                                     at=datetime.datetime.now().strftime('%H:%M:%S')))
                if code == 0:
                    return code, msg, data
                # 限频：等待重试
                if '每分钟' in msg or '频繁' in msg or 'limit' in msg.lower():
                    time.sleep(3 + attempt * 3)
                    last_err = (code, msg)
                    continue
                # 权限：不重试
                if 'not purchased' in msg:
                    raise NoPermission(api, code, msg)
                # 无数据 / 未同步：不重试
                if code == 50302 or '暂无符合' in msg or '不可读取' in msg \
                        or '数据正在同步' in msg or '请去网盘' in msg:
                    raise NoDataNow(api, code, msg)
                last_err = (code, msg)
                # 参数错误等：直接返回给调用方判断
                return code, msg, data
            except (NoPermission, NoDataNow):
                raise
            except Exception as e:
                last_err = ('EXC', repr(e))
                time.sleep(1.5 + attempt)
        code, msg = last_err if last_err else ('?', 'unknown')
        raise ApiError(api, code, str(msg))

    # ---------------- 便捷封装 ----------------
    def minute(self, ts_code, freq, start, end, limit=None, offset=None):
        p = dict(ts_code=ts_code, freq=freq, start_date=start, end_date=end)
        if limit is not None:
            p['limit'] = limit
        if offset is not None:
            p['offset'] = offset
        return self.call('stk_mins', p)

    def rt_k(self, ts_codes):
        """ts_codes 可为 list 或逗号字符串；返回 (code,msg,data)"""
        if isinstance(ts_codes, (list, tuple)):
            ts_codes = ','.join(ts_codes)
        return self.call('rt_k', dict(ts_code=ts_codes))

    def rt_min(self, ts_code, freq='1MIN'):
        return self.call('rt_min', dict(ts_code=ts_code, freq=freq))

    def auction(self, trade_date, ts_code=None):
        p = dict(trade_date=trade_date)
        if ts_code:
            p['ts_code'] = ts_code
        return self.call('stk_auction', p)

    def auction_open(self, trade_date, ts_code=None):
        p = dict(trade_date=trade_date)
        if ts_code:
            p['ts_code'] = ts_code
        return self.call('stk_auction_o', p)

    def auction_close(self, trade_date, ts_code=None):
        p = dict(trade_date=trade_date)
        if ts_code:
            p['ts_code'] = ts_code
        return self.call('stk_auction_c', p)

    def token_status(self):
        return self.call('token_status', {})

    # ---------------- 日志落库 ----------------
    def flush_log(self, dao):
        for r in self.log:
            dao.insert_sync_log(run_id=self.run_id, api=r['api'], ts_code=r['ts_code'],
                                params=json.dumps(r['params'], ensure_ascii=False),
                                ok=1 if r['ok'] else 0, rows=r['rows'],
                                code=r['code'], message=r['msg'],
                                duration_ms=r['ms'], at=r['at'])
        self.log.clear()
