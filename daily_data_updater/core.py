# -*- coding: utf-8 -*-
r"""daily_data_updater 核心模块

能力：
  * 交易日历读取（不把休市日判为缺失）
  * 覆盖检查（日线/分钟/竞价）
  * 缺口识别与登记
  * 增量下载（写 staging）
  * 独立校验
  * 事务写入 DB
  * 幂等 + 断点续跑 + 任务锁
  * 每日更新报告
"""
import os
import sys
import json
import time
import sqlite3
import datetime
import contextlib

ROOT = r'D:\DeepseekHarness\股票分析投资'
DB = os.path.join(ROOT, 'stock_strategy', 'data', 'stock.db')
WH = r'E:\A股量化数据仓库'
STAGING = os.path.join(WH, '03_标准化数据', 'staging', 'daily_updater')
STATE_DIR = os.path.join(ROOT, 'runtime', 'daily_updater')
LOCK_FILE = os.path.join(STATE_DIR, 'update.lock')
_LOCK_HELD = {'flag': False}
STATE_FILE = os.path.join(STATE_DIR, 'state.json')

E_DATA = r'E:\A股数据'
CAL_CSV = os.path.join(WH, '00_metadata', 'coverage_calendar.csv')

for d in (STAGING, STATE_DIR):
    os.makedirs(d, exist_ok=True)


# ============================================================
# 挂载/环境检查
# ============================================================
class MountError(Exception):
    pass


class LockError(Exception):
    pass


def now():
    return datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')


def require_mount():
    """E盘未挂载立即报错，绝不回退D盘"""
    if not os.path.exists('E:\\'):
        raise MountError('E盘未挂载，禁止回退到D盘或其他路径')
    if not os.path.isdir(WH):
        raise MountError('数据仓库不存在: %s' % WH)


@contextlib.contextmanager
def task_lock(name='daily_update'):
    """单进程锁：原子创建锁文件，跨进程与同进程均互斥"""
    require_mount()
    if _LOCK_HELD['flag']:
        raise LockError('本进程已有更新任务在运行')
    if os.path.exists(LOCK_FILE):
        # 检查持有者是否仍存活
        alive = False
        try:
            info = json.load(open(LOCK_FILE, encoding='utf-8'))
            pid = int(info.get('pid') or 0)
            if pid and pid != os.getpid():
                try:
                    os.kill(pid, 0)
                    alive = True
                except OSError:
                    alive = False
            elif pid == os.getpid():
                alive = False
        except Exception:
            alive = False
        if alive:
            raise LockError('已有更新任务在运行（pid=%s, %s）'
                            % (info.get('pid'), info.get('started_at')))
        # 陈旧锁，清理
        try:
            os.remove(LOCK_FILE)
        except Exception:
            pass
    # 原子占用
    try:
        fd = os.open(LOCK_FILE, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        raise LockError('已有更新任务在运行（锁文件竞争）')
    try:
        os.write(fd, json.dumps(dict(name=name, pid=os.getpid(),
                                     started_at=now()),
                                ensure_ascii=False).encode('utf-8'))
        os.close(fd)
        _LOCK_HELD['flag'] = True
        yield
    finally:
        _LOCK_HELD['flag'] = False
        try:
            os.remove(LOCK_FILE)
        except Exception:
            pass


# ============================================================
# 交易日历
# ============================================================
def load_calendar():
    """读取交易日历；不可用时从 DB 已有日期兜底"""
    days = set()
    if os.path.exists(CAL_CSV):
        import csv
        with open(CAL_CSV, encoding='utf-8-sig', errors='replace') as f:
            rd = csv.DictReader(f)
            for r in rd:
                d = (r.get('trade_date') or r.get('date') or '').strip()
                if not d:
                    continue
                if len(d) == 8 and d.isdigit():
                    d = '%s-%s-%s' % (d[:4], d[4:6], d[6:])
                flag = (r.get('is_trading_day') or r.get('trading') or '1')
                if str(flag).strip() in ('1', 'True', 'true', 'Y', 'y'):
                    days.add(d[:10])
    if not days:
        # 兜底：从 DB 分钟/日线日期
        c = sqlite3.connect(DB, timeout=30)
        for t, col in (('daily_bars', 'trade_date'),
                       ('minute_bars', 'trade_date')):
            try:
                for (d,) in c.execute('SELECT DISTINCT %s FROM %s' % (col, t)):
                    if d:
                        days.add(str(d)[:10])
            except Exception:
                pass
        c.close()
    return sorted(days)


def norm_date(d):
    """日期归一化为 YYYY-MM-DD"""
    if d is None:
        return None
    s = str(d).strip()
    if not s:
        return None
    s = s.replace('/', '-').replace('.', '-')
    if len(s) >= 10 and s[4] == '-':
        return s[:10]
    if len(s) == 8 and s.isdigit():
        return '%s-%s-%s' % (s[:4], s[4:6], s[6:])
    return s[:10]


def is_trading_day(d, calendar):
    return d in calendar


# ============================================================
# 覆盖检查
# ============================================================
def db_coverage():
    """DB 内各表覆盖范围"""
    c = sqlite3.connect(DB, timeout=30)
    out = {}
    for t, col, key in [('daily_bars', 'trade_date', 'ts_code'),
                        ('minute_bars', 'trade_date', 'ts_code'),
                        ('auction_data', 'trade_date', 'ts_code')]:
        try:
            r = c.execute(
                'SELECT MIN(%s),MAX(%s),COUNT(DISTINCT %s),COUNT(*),'
                'COUNT(DISTINCT %s) FROM %s'
                % (col, col, key, col, t)).fetchone()
            out[t] = dict(min_date=norm_date(r[0]),
                          max_date=norm_date(r[1]),
                          n_stocks=r[2], rows=r[3], n_days=r[4])
        except Exception as e:
            out[t] = dict(error=str(e)[:80])
    c.close()
    return out


def file_coverage():
    """文件型数据源覆盖"""
    out = {}
    d = os.path.join(E_DATA, '1min_全市场')
    if os.path.isdir(d):
        fs = [x for x in os.listdir(d) if x.endswith('.parquet')]
        out['1min_全市场'] = dict(files=len(fs), path=d)
    for nm in ('auction_detail', 'auction_open', 'auction_oc'):
        p = os.path.join(E_DATA, nm, '2026.parquet')
        out[nm] = dict(exists=os.path.exists(p),
                       path=p if os.path.exists(p) else None)
    return out


def db_gaps(calendar, lookback_days=30):
    """识别 DB 缺口：应有交易日 vs 实际有数据日期"""
    if not calendar:
        return dict(error='no_calendar')
    today = datetime.date.today().strftime('%Y-%m-%d')
    recent = [d for d in calendar if d <= today][-lookback_days:]
    c = sqlite3.connect(DB, timeout=30)
    gaps = {}
    for t, col in [('daily_bars', 'trade_date'),
                   ('minute_bars', 'trade_date'),
                   ('auction_data', 'trade_date')]:
        try:
            have = set(norm_date(r[0]) for r in
                       c.execute('SELECT DISTINCT %s FROM %s' % (col, t)))
            have.discard(None)
        except Exception:
            have = set()
        miss = [d for d in recent if d not in have]
        gaps[t] = dict(checked_days=len(recent), missing_days=miss,
                       missing_count=len(miss))
    c.close()
    return gaps


# ============================================================
# 缺口登记（持久化）
# ============================================================
def ensure_gap_table():
    c = sqlite3.connect(DB, timeout=30)
    c.execute("""CREATE TABLE IF NOT EXISTS data_gap_tasks (
        gap_id      INTEGER PRIMARY KEY AUTOINCREMENT,
        data_type   TEXT NOT NULL,
        trade_date  TEXT NOT NULL,
        ts_code     TEXT,
        status      TEXT NOT NULL DEFAULT 'pending',
        reason      TEXT,
        attempts    INTEGER DEFAULT 0,
        last_try_at TEXT,
        created_at  TEXT NOT NULL,
        updated_at  TEXT,
        UNIQUE(data_type, trade_date, ts_code)
    )""")
    c.commit()
    c.close()


def register_gap(data_type, trade_date, ts_code=None, reason=None):
    ensure_gap_table()
    c = sqlite3.connect(DB, timeout=30)
    try:
        # NULL 在 UNIQUE 中视为互不相同 -> 用 '' 代替 NULL 保证幂等
        k = ts_code if ts_code else ''
        c.execute("""INSERT INTO data_gap_tasks(
            data_type, trade_date, ts_code, status, reason, created_at,
            updated_at) VALUES (?,?,?,?,?,?,?)
            ON CONFLICT(data_type, trade_date, ts_code) DO UPDATE SET
              reason=excluded.reason, updated_at=excluded.updated_at""",
            (data_type, trade_date, k, 'pending', reason, now(), now()))
        c.commit()
    finally:
        c.close()


def update_gap_status(data_type, trade_date, ts_code, status, reason=None):
    ensure_gap_table()
    c = sqlite3.connect(DB, timeout=30)
    try:
        k = ts_code if ts_code else ''
        c.execute("""UPDATE data_gap_tasks
            SET status=?, reason=COALESCE(?,reason), attempts=attempts+1,
                last_try_at=?, updated_at=?
            WHERE data_type=? AND trade_date=? AND ts_code=?""",
            (status, reason, now(), now(), data_type, trade_date, k))
        c.commit()
    finally:
        c.close()


GAP_STATUSES = ('pending', 'downloading', 'completed', 'source_unavailable',
                'source_empty', 'failed', 'verified')


# ============================================================
# 状态文件（断点续跑）
# ============================================================
def load_state():
    if os.path.exists(STATE_FILE):
        try:
            return json.load(open(STATE_FILE, encoding='utf-8'))
        except Exception:
            pass
    return dict(last_run=None, last_success=None, runs=[])


def save_state(st):
    st['runs'] = st.get('runs', [])[-20:]
    json.dump(st, open(STATE_FILE, 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)


# ============================================================
# 接口探测与下载（基于 apiclient）
# ============================================================
def probe_api():
    """探测 apiclient 可用性（不输出 token）"""
    info = dict(available=False, interfaces={})
    try:
        sys.path.insert(0, ROOT)
        import apiclient as ac
        info['module'] = 'apiclient'
        try:
            cli = ac.Client() if hasattr(ac, 'Client') else None
            info['has_client_class'] = cli is not None
        except Exception:
            pass
        # 尝试连接
        try:
            tok = ac.load_token() if hasattr(ac, 'load_token') else None
            info['token_loaded'] = bool(tok)
        except Exception as e:
            info['token_error'] = str(e)[:80]
        info['available'] = info.get('token_loaded', False)
    except Exception as e:
        info['error'] = str(e)[:120]
    return info


# 已知接口能力（来自阶段A审计 + 现有脚本）
INTERFACES = {
    'stk_mins': dict(desc='分钟行情', used_by='fetch_all_1min.py'),
    'stk_auction_detail': dict(desc='竞价明细', used_by='fetch_auction_detail.py'),
    'stk_auction_oc': dict(desc='竞价开收盘', used_by='fetch_auction_oc.py'),
    'daily': dict(desc='日线', used_by='待确认'),
    'stock_basic': dict(desc='股票列表', used_by='待确认'),
}


def build_tasks(calendar, lookback_days=30):
    """生成待更新任务清单（只列缺口）"""
    gaps = db_gaps(calendar, lookback_days)
    tasks = []
    for t, g in gaps.items():
        if not isinstance(g, dict):
            continue
        for d in g.get('missing_days', []):
            tasks.append(dict(data_type=t, trade_date=d, ts_code=None,
                              reason='db_no_coverage'))
    return tasks


# ============================================================
# 主流程
# ============================================================
def run(mode='check', lookback_days=30, do_download=False):
    require_mount()
    t0 = time.time()
    report = dict(started_at=now(), mode=mode, mount_ok=True,
                  calendar_days=0, coverage={}, file_coverage={},
                  gaps={}, tasks=[], downloaded=0, validated=0,
                  written=0, failed=0, errors=[], status='unknown')
    with task_lock():
        cal = load_calendar()
        report['calendar_days'] = len(cal)
        if cal:
            report['calendar_range'] = [cal[0], cal[-1]]
        report['coverage'] = db_coverage()
        report['file_coverage'] = file_coverage()
        if mode in ('check', 'all', 'gaps'):
            report['gaps'] = db_gaps(cal, lookback_days)
            tasks = build_tasks(cal, lookback_days)
            report['tasks'] = tasks
            for t in tasks:
                register_gap(t['data_type'], t['trade_date'],
                             t['ts_code'], t['reason'])
        if mode in ('all', 'update') and do_download:
            report['api'] = probe_api()
            if not report['api'].get('available'):
                report['errors'].append(
                    'API 不可用，跳过下载（已记录为 source_unavailable）')
                for t in report['tasks']:
                    update_gap_status(t['data_type'], t['trade_date'],
                                      t['ts_code'], 'source_unavailable',
                                      'api_unavailable')
            else:
                report['download'] = _execute_downloads(
                    report['tasks'], report)
                report['downloaded'] = report['download'].get('ok_days', 0)
                report['failed'] = report['download'].get('fail_days', 0)
        report['finished_at'] = now()
        report['elapsed_sec'] = round(time.time() - t0, 2)
        report['status'] = 'ok' if not report['errors'] else 'partial'
        st = load_state()
        st['last_run'] = now()
        if report['status'] == 'ok':
            st['last_success'] = now()
        st['runs'].append(dict(at=now(), mode=mode,
                               tasks=len(report['tasks']),
                               status=report['status']))
        save_state(st)
    # 报告落盘
    rp = os.path.join(STAGING, 'report_%s.json' % now().replace(':', '').
                      replace(' ', '_'))
    json.dump(report, open(rp, 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    report['report_path'] = rp
    return report


def _execute_downloads(tasks, report):
    """真实下载执行器（串行）"""
    from . import downloader as DL
    res = dict(ok_days=0, fail_days=0, rows=0, inserted=0, detail=[],
               skipped=[])
    # 1. 竞价：按日聚合（每交易日只需 1 次调用）
    days = sorted(set(t['trade_date'] for t in tasks
                      if t['data_type'] == 'auction_data'))
    for d in days:
        update_gap_status('auction_data', d, None, 'downloading', 'auto')
        try:
            r = DL.download_auction(d, 'detail')
            if not r['ok']:
                update_gap_status('auction_data', d, None,
                                  'source_unavailable',
                                  str(r.get('error'))[:80])
                res['fail_days'] += 1
                res['detail'].append(dict(day=d, ok=False,
                                          error=r.get('error')))
                continue
            cls = DL.classify_auction_nulls(r['df'])
            w = DL.write_auction_db(r['df'], 'detail')
            update_gap_status('auction_data', d, None, 'completed', 'auto')
            res['ok_days'] += 1
            res['rows'] += r['rows']
            res['inserted'] += w['inserted']
            res['detail'].append(dict(day=d, ok=True, rows=r['rows'],
                                      inserted=w['inserted'],
                                      null_price=cls['null_price']))
        except Exception as e:
            update_gap_status('auction_data', d, None, 'failed',
                              str(e)[:80])
            res['fail_days'] += 1
            res['detail'].append(dict(day=d, ok=False,
                                      error=str(e)[:120]))
    # 2. 分钟：按股票+日
    min_tasks = [t for t in tasks if t['data_type'] == 'minute_bars']
    for t in min_tasks:
        if not t.get('ts_code'):
            res['skipped'].append('minute:%s(无股票指定)' % t['trade_date'])
            continue
        update_gap_status('minute_bars', t['trade_date'], t['ts_code'],
                          'downloading', 'auto')
        try:
            r = DL.download_minute([t['ts_code']], t['trade_date'])
            if not r['ok']:
                update_gap_status('minute_bars', t['trade_date'],
                                  t['ts_code'], 'source_unavailable',
                                  str(r.get('errors'))[:80])
                res['fail_days'] += 1
                continue
            v = DL.validate_minute(r['df'], t['trade_date'])
            if not v['ok']:
                update_gap_status('minute_bars', t['trade_date'],
                                  t['ts_code'], 'failed', 'validation')
                res['fail_days'] += 1
                continue
            w = DL.write_minute_db(r['df'])
            update_gap_status('minute_bars', t['trade_date'], t['ts_code'],
                              'completed', 'auto')
            res['ok_days'] += 1
            res['rows'] += r['rows']
            res['inserted'] += w['inserted']
        except Exception as e:
            update_gap_status('minute_bars', t['trade_date'], t['ts_code'],
                              'failed', str(e)[:80])
            res['fail_days'] += 1
    # 3. 日线：无 API 权限
    daily_tasks = [t for t in tasks if t['data_type'] == 'daily_bars']
    for t in daily_tasks:
        update_gap_status('daily_bars', t['trade_date'], t.get('ts_code'),
                          'source_unavailable',
                          'no_daily_api_permission')
        res['skipped'].append('daily:%s(无API权限)' % t['trade_date'])
    report['errors'].append(
        '日线 %d 个缺口标记 source_unavailable（API 无权限）'
        % len(daily_tasks)) if daily_tasks else None
    return res


def print_report(r):
    print('=' * 78)
    print('每日数据更新报告')
    print('=' * 78)
    print('  开始 %s  结束 %s  耗时 %.2fs'
          % (r['started_at'], r['finished_at'], r['elapsed_sec']))
    print('  交易日历: %d 天 %s'
          % (r['calendar_days'], r.get('calendar_range', '')))
    print('\n  DB 覆盖:')
    for t, v in r['coverage'].items():
        print('    %-16s %s ~ %s  %s股 %d行 %d日'
              % (t, v.get('min_date'), v.get('max_date'), v.get('n_stocks'),
                 v.get('rows', 0), v.get('n_days', 0)))
    print('\n  文件源:')
    for t, v in r['file_coverage'].items():
        print('    %-16s %s' % (t, v))
    print('\n  缺口:')
    for t, g in r.get('gaps', {}).items():
        if isinstance(g, dict):
            print('    %-16s 检查%d日 缺%d日 %s'
                  % (t, g.get('checked_days', 0),
                     g.get('missing_count', 0),
                     g.get('missing_days', [])[:5]))
    print('\n  任务: %d' % len(r['tasks']))
    if r.get('errors'):
        print('  错误:')
        for e in r['errors']:
            print('    - %s' % e)
    print('\n  状态: %s' % r['status'])
    print('  报告: %s' % r.get('report_path'))


if __name__ == '__main__':
    print_report(run('check'))
