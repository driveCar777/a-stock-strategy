# -*- coding: utf-8 -*-
"""daily_data_updater 包入口

用法:
  python -m daily_data_updater check          检查覆盖与缺口
  python -m daily_data_updater gaps           列出缺口
  python -m daily_data_updater update         增量更新（默认只检查，需 --download 才下载）
  python -m daily_data_updater all            完整检查+更新+报告
  python -m daily_data_updater report         生成报告
"""
import argparse
import sys

from . import core


def main(argv=None):
    ap = argparse.ArgumentParser(prog='daily_data_updater')
    ap.add_argument('mode', nargs='?', default='check',
                    choices=['check', 'gaps', 'update', 'all', 'report'])
    ap.add_argument('--lookback', type=int, default=30,
                    help='回溯交易日数（默认30）')
    ap.add_argument('--download', action='store_true',
                    help='允许实际下载（默认仅检查）')
    ap.add_argument('--json', action='store_true', help='输出JSON')
    args = ap.parse_args(argv)
    try:
        r = core.run(args.mode, lookback_days=args.lookback,
                     do_download=args.download)
    except core.MountError as e:
        print('❌ %s' % e, file=sys.stderr)
        return 2
    except core.LockError as e:
        print('⏸  %s' % e, file=sys.stderr)
        return 3
    if args.json:
        import json
        print(json.dumps(r, ensure_ascii=False, indent=1, default=str))
    else:
        core.print_report(r)
    return 0


if __name__ == '__main__':
    sys.exit(main())
