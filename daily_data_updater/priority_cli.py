# -*- coding: utf-8 -*-
"""优先补数 CLI

用法:
  python -m daily_data_updater.priority_cli stats
  python -m daily_data_updater.priority_cli enqueue-recs
  python -m daily_data_updater.priority_cli tier
  python -m daily_data_updater.priority_cli run --priority P0 --limit 50
  python -m daily_data_updater.priority_cli run --priority P0 --dry-run
"""
import sys
import json
import argparse

from . import priority as P


def main(argv=None):
    ap = argparse.ArgumentParser(prog='priority_cli')
    ap.add_argument('cmd', choices=['stats', 'enqueue-recs', 'tier', 'run'])
    ap.add_argument('--priority', default='P0')
    ap.add_argument('--limit', type=int, default=20)
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--json', action='store_true')
    a = ap.parse_args(argv)
    if a.cmd == 'stats':
        r = P.queue_stats()
        if a.json:
            print(json.dumps(r, ensure_ascii=False, indent=1))
        else:
            print('priority  data_type  status      n')
            for x in r:
                print('%-8s %-9s %-11s %d'
                      % (x['priority'], x['data_type'], x['status'], x['n']))
        return 0
    if a.cmd == 'enqueue-recs':
        r = P.enqueue_recommendation_stocks('P0')
        print(json.dumps(r, ensure_ascii=False))
        return 0
    if a.cmd == 'tier':
        r = P.tier_market()
        print(json.dumps(r, ensure_ascii=False))
        return 0
    if a.cmd == 'run':
        r = P.run_tier(a.priority, a.limit, a.dry_run)
        print(json.dumps(r, ensure_ascii=False, indent=1, default=str))
        return 0


if __name__ == '__main__':
    sys.exit(main())
