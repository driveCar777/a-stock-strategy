# -*- coding: utf-8 -*-
"""微信任务健康检查（常驻工具）

用法：
  python check_tasks.py          # 检查
  python check_tasks.py --json   # JSON 输出

退出码：0 = 全部正常，1 = 存在异常
"""
import os
import sys
import json
import subprocess

PS = r'''
Get-ScheduledTask | Where-Object { $_.TaskName -like '*微信*' } | ForEach-Object {
    $a = $_.Actions[0]
    $i = $_ | Get-ScheduledTaskInfo
    [PSCustomObject]@{
        Name = $_.TaskName
        State = $_.State
        Exe = $a.Execute
        Arg = $a.Arguments
        LastResult = $i.LastTaskResult
    }
} | ConvertTo-Json -Compress
'''


def check_arg(arg):
    """区分：文件路径 vs 命令行参数

    返回 (status, note)
      status: ok / fail / na
    """
    if not arg:
        return 'na', '无参数'
    a = arg.strip().strip('"')
    # 命令行开关（--xxx / -x）不是文件路径
    if a.startswith('-'):
        return 'na', '命令行参数，无需检查路径'
    # 多参数：取第一个看起来像路径的
    first = a.split()[0].strip('"')
    if os.path.exists(first):
        return 'ok', first
    return 'fail', first


def main():
    to_json = '--json' in sys.argv
    r = subprocess.run(['powershell', '-NoProfile', '-Command', PS],
                       capture_output=True)
    out = r.stdout.decode('utf-8', 'ignore').strip()
    if not out:
        out = r.stdout.decode('gbk', 'ignore').strip()
    try:
        data = json.loads(out)
        if isinstance(data, dict):
            data = [data]
    except Exception as e:
        print('解析失败: %s' % e)
        return 1

    results = []
    all_ok = True
    for d in data:
        exe = (d.get('Exe') or '')
        arg = (d.get('Arg') or '')
        exe_ok = os.path.exists(exe)
        arg_st, arg_note = check_arg(arg)
        arg_ok = arg_st != 'fail'
        if not (exe_ok and arg_ok):
            all_ok = False
        results.append(dict(
            name=d['Name'], state=d.get('State'), exe=exe, exe_ok=exe_ok,
            arg=arg, arg_status=arg_st, arg_note=arg_note,
            last_result=d.get('LastResult'),
            ok=(exe_ok and arg_ok),
        ))

    if to_json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
        return 0 if all_ok else 1

    print('=' * 78)
    print('微信任务健康检查')
    print('=' * 78)
    for x in results:
        print('\n【%s】 %s' % (x['name'], '✅ 正常' if x['ok'] else '❌ 异常'))
        print('  状态      : %s' % x['state'])
        print('  Execute   : %s' % x['exe'])
        print('    存在    : %s' % ('OK' if x['exe_ok'] else 'FAIL'))
        print('  Argument  : %s' % x['arg'])
        print('    状态    : %s (%s)' % (x['arg_status'], x['arg_note']))
        print('  上次结果  : %s' % x['last_result'])

    print('\n' + '=' * 78)
    print('结论: %s' % ('✅ 全部正常' if all_ok else '❌ 存在异常'))
    print('=' * 78)
    return 0 if all_ok else 1


if __name__ == '__main__':
    sys.exit(main())
