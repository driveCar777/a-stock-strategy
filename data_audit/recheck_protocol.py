# -*- coding: utf-8 -*-
"""二次复核：验证第一次审计的请求方式是否正确

重点：对比 JSON body / 表单编码 / 不同字段组合，确认 "api not purchased" 是否真实
"""
import os
import sys
import json
import time
import socket
import ssl
import http.client
import urllib.parse
import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config as C

HOST = C.API_HOST
IP = C.API_IP
PORT = C.API_PORT
TIMEOUT = 60

_last = [0.0]


def _conn():
    class Conn(http.client.HTTPSConnection):
        def __init__(self):
            super().__init__(HOST, PORT, timeout=TIMEOUT)

        def connect(self):
            sock = socket.create_connection((IP, self.port), self.timeout)
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            self.sock = ctx.wrap_socket(sock, server_hostname=None)

    return Conn()


def _throttle():
    gap = C.MIN_INTERVAL - (time.time() - _last[0])
    if gap > 0:
        time.sleep(gap)
    _last[0] = time.time()


def post_raw(token, api_name, params, fields='', mode='json'):
    """按指定模式发送请求，返回原始响应文本"""
    payload = {'api_name': api_name, 'token': token, 'params': params, 'fields': fields}
    _throttle()
    c = _conn()
    if mode == 'json':
        body = json.dumps(payload).encode('utf-8')
        c.request('POST', '/', body=body,
                  headers={'Content-Type': 'application/json'})
    elif mode == 'form_jsonstr':
        # 表单编码，params 序列化成 JSON 字符串
        data = urllib.parse.urlencode({
            'api_name': api_name, 'token': token,
            'params': json.dumps(params), 'fields': fields,
        })
        c.request('POST', '/', body=data.encode('utf-8'),
                  headers={'Content-Type': 'application/x-www-form-urlencoded'})
    elif mode == 'form_flat':
        # 表单编码，params 直接展开成顶层字段
        flat = {'api_name': api_name, 'token': token, 'fields': fields}
        for k, v in (params or {}).items():
            flat[k] = v
        data = urllib.parse.urlencode(flat)
        c.request('POST', '/', body=data.encode('utf-8'),
                  headers={'Content-Type': 'application/x-www-form-urlencoded'})
    else:
        raise ValueError(mode)
    r = c.getresponse()
    raw = r.read().decode('utf-8', 'ignore')
    c.close()
    return r.status, raw


def main():
    token = os.environ.get('TUSHARE_TOKEN', '').strip().strip('"').strip("'")
    if not token:
        print('缺少 TUSHARE_TOKEN')
        return 2
    print('Token 前缀: %s...  长度 %d' % (token[:8], len(token)))
    print('目标: %s:%d（直连 %s，跳过 SNI）' % (HOST, PORT, IP))
    print()

    targets = [
        ('stock_basic', dict(exchange='', list_status='L')),
        ('trade_cal', dict(exchange='SSE', start_date='20261101', end_date='20261208')),
        ('daily', dict(ts_code='601398.SH', trade_date='20261208')),
        ('adj_factor', dict(ts_code='601398.SH', trade_date='20261208')),
        ('daily_basic', dict(ts_code='601398.SH', trade_date='20261208')),
        ('stk_limit', dict(trade_date='20261208')),
        ('suspend_d', dict(trade_date='20261208')),
        ('moneyflow', dict(ts_code='601398.SH', trade_date='20261208')),
    ]
    modes = ['json', 'form_jsonstr', 'form_flat']

    print('=' * 100)
    print('协议对比：同一接口用三种请求方式')
    print('=' * 100)
    for api, params in targets:
        print('\n【%s】 params=%s' % (api, params))
        for mode in modes:
            try:
                st, raw = post_raw(token, api, params, mode=mode)
                disp = raw if len(raw) <= 180 else raw[:180] + '...'
                print('  %-14s HTTP %s  %s' % (mode, st, disp))
            except Exception as e:
                print('  %-14s 异常 %r' % (mode, e))

    print('\n' + '=' * 100)
    print('对照组：已知可用的接口（stk_auction），验证三种方式是否都能成功')
    print('=' * 100)
    for mode in modes:
        try:
            st, raw = post_raw(token, 'stk_auction',
                               dict(ts_code='601398.SH', trade_date='20261208'), mode=mode)
            disp = raw if len(raw) <= 200 else raw[:200] + '...'
            print('  %-14s HTTP %s  %s' % (mode, st, disp))
        except Exception as e:
            print('  %-14s 异常 %r' % (mode, e))

    return 0


if __name__ == '__main__':
    sys.exit(main())
