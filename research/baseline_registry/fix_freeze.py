# -*- coding: utf-8 -*-
"""修正 freeze_baseline.py：
  1. git 调用使用显式路径
  2. 增加不可覆盖守卫（已存在 manifest 时不覆盖，除非 --force 且是首次）
并补 pd 导入到 complete_registry.py
"""
import os

REG = r'D:\DeepseekHarness\股票分析投资\research\baseline_registry'

# ---- 1. freeze_baseline.py ----
p = os.path.join(REG, 'freeze_baseline.py')
s = open(p, encoding='utf-8').read()

old_git = '''def git(*args):
    try:
        r = subprocess.run(['git'] + list(args), cwd=WS, capture_output=True,
                           text=True, encoding='utf-8', timeout=60)
        return r.stdout.strip() if r.returncode == 0 else ''
    except Exception:
        return \'\''''
new_git = '''GIT_CANDIDATES = (r'C:\\Program Files\\Git\\cmd\\git.exe', 'git')


def git(*args):
    for exe in GIT_CANDIDATES:
        try:
            r = subprocess.run([exe] + list(args), cwd=WS, capture_output=True,
                               text=True, encoding='utf-8', timeout=60)
            if r.returncode == 0:
                return r.stdout.strip()
        except Exception:
            continue
    return \'\''''
assert old_git in s, 'git() 未找到'
s = s.replace(old_git, new_git)

# 不可覆盖守卫
old_main = """def main():
    print('=' * 80)
    print('P0-1：冻结历史研究基准')
    print('=' * 80)"""
new_main = """def main(force=False):
    print('=' * 80)
    print('P0-1：冻结历史研究基准')
    print('=' * 80)

    # ---- 不可覆盖守卫 ----
    mp_guard = os.path.join(REG, 'frozen_artifacts.json')
    if os.path.exists(mp_guard) and not force:
        print('  ❌ 已存在 frozen_artifacts.json，禁止直接覆盖。')
        print('     冻结后任何更改必须通过「新增版本 + 更正记录」完成。')
        print('     见 VERSIONS.md')
        return None"""
assert old_main in s, 'main() 未找到'
s = s.replace(old_main, new_main)

s = s.replace("if __name__ == '__main__':\n    main()",
              "if __name__ == '__main__':\n    import argparse\n"
              "    ap = argparse.ArgumentParser()\n"
              "    ap.add_argument('--force', action='store_true')\n"
              "    a = ap.parse_args()\n"
              "    main(force=a.force)")

open(p, 'w', encoding='utf-8').write(s)
print('freeze_baseline.py: git 路径 + 不可覆盖守卫 已修正')

# ---- 2. complete_registry.py: 补 pd ----
p2 = os.path.join(REG, 'complete_registry.py')
s2 = open(p2, encoding='utf-8').read()
if 'import pandas as pd' not in s2:
    s2 = s2.replace("import datetime\n",
                    "import datetime\nimport pandas as pd\n", 1)
    open(p2, 'w', encoding='utf-8').write(s2)
    print('complete_registry.py: 已补 import pandas')
else:
    print('complete_registry.py: 已有 pandas')
