# -*- coding: utf-8 -*-
r"""统一数据路径加载器（阶段B 最小实现）

职责：
  1. 读取 data_paths.yaml
  2. 启动检查 E 盘是否连接
  3. 路径不存在 -> 明确报错，禁止静默回退
  4. 提供只读/可写访问校验

用法：
  from data_paths import get_path, require_mounts, list_datasets
  p = get_path('raw_migrated_daily')
  require_mounts()   # 启动时调用
"""
import os
import sys
import json

WS = r'D:\DeepseekHarness\股票分析投资'
CONFIG = r'E:\A股量化数据仓库\05_数据工具\config\data_paths.yaml'
FALLBACK = os.path.join(WS, 'data_warehouse', '00_metadata', 'data_paths.yaml')


class DataPathError(Exception):
    pass


class MountError(DataPathError):
    pass


def _parse_yaml_simple(text):
    """极简 YAML 解析（避免依赖 pyyaml）

    只支持本配置文件用到的子集：缩进 + key: value
    """
    lines = text.splitlines()
    root = {}
    stack = [(-1, root)]
    for raw in lines:
        if not raw.strip() or raw.strip().startswith('#'):
            continue
        indent = len(raw) - len(raw.lstrip())
        line = raw.strip()
        # YAML 列表项: "- value"
        if line.startswith('- '):
            val = line[2:].strip()
            if val.startswith('"') and val.endswith('"'):
                val = val[1:-1]
            val = val.replace('\\\\', '\\')
            # 找到最近的 dict 父节点
            for ind, node in reversed(stack):
                if isinstance(node, dict):
                    lst = node.setdefault('__list__', [])
                    lst.append(val)
                    break
            continue
        if ':' not in line:
            continue
        k, v = line.split(':', 1)
        k = k.strip().strip('"\'')
        v = v.strip()
        if v.startswith('"') and v.endswith('"'):
            v = v[1:-1]
        # YAML 双引号内 \\ 还原为 \
        v = v.replace('\\\\', '\\')
        while stack and stack[-1][0] >= indent:
            stack.pop()
        parent = stack[-1][1]
        if v == '':
            node = {}
            parent[k] = node
            stack.append((indent, node))
        else:
            parent[k] = v
    return root


def load_config():
    for p in (CONFIG, FALLBACK):
        if os.path.exists(p):
            with open(p, encoding='utf-8') as f:
                return _parse_yaml_simple(f.read()), p
    raise DataPathError('找不到 data_paths.yaml: %s' % CONFIG)


_CFG = None
_CFG_PATH = None


def cfg():
    global _CFG, _CFG_PATH
    if _CFG is None:
        _CFG, _CFG_PATH = load_config()
    return _CFG


def require_mounts():
    """启动检查：仓库盘必须连接"""
    c = cfg()
    vol = c.get('volumes') or {}
    root = vol.get('warehouse_root')
    if not root:
        raise DataPathError('配置缺少 volumes.warehouse_root')
    drive = root[:2] + '\\'
    if not os.path.exists(drive):
        raise MountError(
            '数据仓库盘未连接: %s\n'
            '请检查移动硬盘是否插好。\n'
            '禁止静默回退到其他盘符。' % drive)
    for p in [root]:
        if not os.path.exists(p):
            raise MountError('仓库根目录不存在: %s' % p)
    return True


def get_path(dataset_key, must_exist=True):
    """取数据集路径

    must_exist=True 时路径不存在 -> 抛 DataPathError（不静默返回）
    """
    c = cfg()
    ds = (c.get('datasets') or {}).get(dataset_key)
    if ds is None:
        raise DataPathError('未登记的数据集: %s' % dataset_key)
    p = ds.get('path')
    if not p:
        raise DataPathError('数据集 %s 缺少 path' % dataset_key)
    status = ds.get('status')
    if must_exist:
        if status == 'not_created':
            raise DataPathError(
                '数据集 %s 尚未创建（status=not_created）: %s'
                % (dataset_key, p))
        if not os.path.exists(p):
            raise DataPathError(
                '数据集路径不存在: %s = %s\n'
                '（原始数据层不得静默跳过）' % (dataset_key, p))
    return p


def access_of(dataset_key):
    c = cfg()
    ds = (c.get('datasets') or {}).get(dataset_key) or {}
    return ds.get('access', 'unknown')


def check_writable(target_path):
    """检查目标路径是否允许写入"""
    c = cfg()
    wp = c.get('write_policy') or {}
    forbidden = wp.get('forbidden_write_roots') or []
    if isinstance(forbidden, dict):
        forbidden = forbidden.get('__list__', [])
    if isinstance(forbidden, str):
        forbidden = [forbidden]
    for f in forbidden:
        if target_path.lower().startswith(str(f).lower()):
            raise DataPathError(
                '禁止写入 %s（在黑名单 %s 内）' % (target_path, f))
    allowed = wp.get('allowed_write_roots') or []
    if isinstance(allowed, dict):
        allowed = allowed.get('__list__', [])
    if isinstance(allowed, str):
        allowed = [allowed]
    ok = any(target_path.lower().startswith(str(a).lower()) for a in allowed)
    if not ok:
        raise DataPathError(
            '目标 %s 不在写入白名单内。允许: %s' % (target_path, allowed))
    return True


def list_datasets():
    c = cfg()
    out = []
    for k, v in (c.get('datasets') or {}).items():
        if not isinstance(v, dict):
            continue
        p = v.get('path', '')
        out.append(dict(
            key=k, path=p, layer=v.get('layer', ''),
            access=v.get('access', ''),
            exists=os.path.exists(p),
            status=v.get('status', 'ready'),
            description=v.get('description', ''),
        ))
    return out


def selftest():
    print('=' * 74)
    print('统一数据路径配置 自检')
    print('=' * 74)

    c = cfg()
    print('\n[配置] %s' % _CFG_PATH)
    print('  版本: %s' % c.get('version'))
    print('  仓库根: %s' % (c.get('volumes') or {}).get('warehouse_root'))

    print('\n[1] 盘符连接检查')
    try:
        require_mounts()
        print('  ✅ E 盘已连接，仓库根存在')
    except MountError as e:
        print('  ❌ %s' % e)
        return 1

    print('\n[2] 数据集清单')
    ds = list_datasets()
    print('  共 %d 个数据集' % len(ds))
    print('  %-24s %-8s %-10s %-6s %s'
          % ('key', 'layer', 'access', 'exists', 'path'))
    n_ok = n_no = 0
    for d in ds:
        flag = 'OK' if d['exists'] else ('待建' if d['status'] == 'not_created'
                                         else 'MISSING')
        if d['exists']:
            n_ok += 1
        elif d['status'] != 'not_created':
            n_no += 1
        print('  %-24s %-8s %-10s %-6s %s'
              % (d['key'], d['layer'], d['access'], flag,
                 d['path'][:44]))
    print('\n  已存在 %d / 待建 %d / 缺失 %d'
          % (n_ok, sum(1 for d in ds if d['status'] == 'not_created'), n_no))

    print('\n[3] 写入策略检查')
    for p in [r'E:\A股数据\x.parquet',
              r'E:\A股量化数据仓库\01_raw\x.parquet',
              r'E:\A股量化数据仓库\02_standard\x.parquet']:
        try:
            check_writable(p)
            print('  ✅ 可写: %s' % p)
        except DataPathError as e:
            print('  🚫 拒绝: %s' % p)

    print('\n[4] 关键数据集可读性')
    for k in ('raw_migrated_daily', 'raw_migrated_daily2',
              'production_1min', 'production_auction_detail',
              'advisor_ledger', 'research_baseline'):
        try:
            p = get_path(k)
            print('  ✅ %-24s %s' % (k, p))
        except DataPathError as e:
            print('  ❌ %-24s %s' % (k, str(e)[:60]))

    print('\n[5] E盘未连接模拟（不实际断开）')
    print('  检测逻辑: os.path.exists("E:\\\\") -> False 时抛 MountError')
    print('  禁止回退: 配置中无 D 盘备选路径，get_path 直接抛错')

    print('\n' + '=' * 74)
    print('自检结论: %s' % ('PASS' if n_no == 0 else 'FAIL（有路径缺失）'))
    return 0 if n_no == 0 else 1


if __name__ == '__main__':
    sys.exit(selftest())
