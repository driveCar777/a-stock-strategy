# -*- coding: utf-8 -*-
"""补齐 baseline_registry 的 Git 信息与文档"""
import os
import sys
import json
import subprocess
import datetime
import pandas as pd

WS = r'D:\DeepseekHarness\股票分析投资'
REG = os.path.join(WS, 'research', 'baseline_registry')

# 显式设置 PATH 以找到 git
MACHINE = 'C:\\Program Files\\Git\\cmd'
for cand in (MACHINE, 'C:\\Program Files\\Git\\bin'):
    if os.path.isdir(cand):
        os.environ['PATH'] = cand + ';' + os.environ.get('PATH', '')
        break


def git(*args):
    for exe in ('git', r'C:\Program Files\Git\cmd\git.exe'):
        try:
            r = subprocess.run([exe] + list(args), cwd=WS, capture_output=True,
                               text=True, encoding='utf-8', timeout=60)
            if r.returncode == 0:
                return r.stdout.strip()
        except Exception:
            continue
    return ''


def main():
    print('=' * 80)
    print('补齐 baseline_registry')
    print('=' * 80)

    commit = git('rev-parse', 'HEAD')
    branch = git('rev-parse', '--abbrev-ref', 'HEAD')
    print('  branch = %r' % branch)
    print('  commit = %r' % commit)

    mp = os.path.join(REG, 'frozen_artifacts.json')
    m = json.load(open(mp, encoding='utf-8'))
    m['git']['branch'] = branch or 'UNKNOWN'
    m['git']['commit_full'] = commit or 'UNKNOWN'
    m['git']['commit_short'] = commit[:7] if commit else 'UNKNOWN'
    # 记录冻结时的 commit 时间
    ct = git('show', '-s', '--format=%cI', 'HEAD') if commit else ''
    m['git']['commit_time'] = ct
    with open(mp, 'w', encoding='utf-8') as f:
        json.dump(m, f, ensure_ascii=False, indent=1)
    print('  已更新 Git 信息')

    # ---- frozen_claims.md ----
    claims = [
        ('C1', '520 交易样本 ≠ 520 独立观测（分布在 98 个交易日）',
         '阶段1', 'phase2e_features_report.md', '冻结'),
        ('C2', '成交量单位不一致：2025 仓库 CSV=手(×100股)，2026 生产 parquet=股',
         '阶段1', 'phase2e_features_report.md §5.1', '冻结'),
        ('C3', '2026H2 日线为分钟聚合（仓库日线止于 2026-04-24），静态字段为代理',
         '阶段1', 'phase2e_features_report.md §5.2', '冻结'),
        ('C4', 'M1 ATR 区间触及率 36.0%（187/519），未触及时距上沿 3.43%',
         '阶段3', 'phase2e_backtest_premarket_report.md §2.1', '冻结'),
        ('C5', 'M1 三情景 D1 中位全负：-1.39% / -0.59% / -0.35%，胜率 42-47%',
         '阶段3', 'phase2e_backtest_premarket_report.md §2.3', '冻结'),
        ('C6', '首板次日在 M1/M3/M4/M5 全负：-1.21% / -0.59% / -0.88% / -1.56%',
         '阶段3+4', '两份 backtest 报告', '冻结'),
        ('C7', '大跌反包在 M1/M3/M4 为正（+5.63%~+7.3%），但样本仅 11-21',
         '阶段3+4', '两份 backtest 报告', '冻结'),
        ('C8', 'VWAP 09:30 分钟量仅完整竞价量的 75.5%（中位），仅 35% 完全一致',
         '阶段4', 'phase2e_backtest_intraday_report.md §一', '冻结'),
        ('C9', 'trailing 去除 Top5% 后均值塌陷（+1.52%→+0.26%，去 Top10% 转负）',
         '阶段5+6', 'phase2e_walkforward_report.md §八', '冻结'),
        ('C10', '【已更正】最长连续亏损：按交易时间顺序 21 笔；按交易日 4 个连续亏损日。'
                '原报告「265 笔」为错误统计',
         '阶段6补', 'phase2e_stage6_supplement_audit.md §一', '已更正'),
        ('C11', '无任何「入场模型×退出策略」组合达到「可靠 Edge」标准',
         '阶段6', 'phase2e_walkforward_report.md §十三', '冻结'),
    ]

    cp = os.path.join(REG, 'frozen_claims.md')
    with open(cp, 'w', encoding='utf-8') as f:
        f.write('# 历史核心结论（冻结）\n\n')
        f.write('**规则：本文件结论不可改写。更正必须通过新增 C 编号 + 更正记录。**\n\n')
        f.write('冻结版本：%s  \nGit commit：`%s`  \n分支：`%s`  \n冻结时间：%s\n\n'
                % (m['registry_version'], commit[:7], branch,
                   m['frozen_at']))
        f.write('| 编号 | 结论 | 阶段 | 出处 | 状态 |\n|---|---|---|---|---|\n')
        for cid, text, stage, ref, status in claims:
            f.write('| %s | %s | %s | %s | %s |\n' % (cid, text, stage, ref, status))

        # C10 完整更正记录（不静默覆盖）
        f.write('\n---\n\n## C10 完整更正记录（不静默覆盖原报告）\n\n')
        f.write('### 原始（错误）表述\n\n')
        f.write('> 阶段6 报告 §八：**最大连续亏损笔数 265 / 397（66.8%）**\n\n')
        f.write('### 错误原因\n\n')
        f.write('`phase2e_walkforward.py` 中：\n\n')
        f.write('```python\n')
        f.write('r = tr[%s].astype(float).dropna().sort_values(ascending=False)  # 按收益降序\n'
                % "'gross'")
        f.write('losses = (r < 0).astype(int).values  # 在排序后序列上数连续\n')
        f.write('```\n\n')
        f.write('所有负收益被排到末尾，连续长度 = 亏损总笔数（265）。\n\n')
        f.write('### 更正结果\n\n')
        f.write('| 口径 | 最大连续亏损 |\n|---|---:|\n')
        f.write('| 原报告（收益排序后）| **265 笔（错误）** |\n')
        f.write('| 按 (交易日, 成交时间, 股票代码) 顺序 | **21 笔** |\n')
        f.write('| 按交易日聚合 | **4 个连续亏损日** |\n\n')
        f.write('逐笔区间：2025-06-27 09:37（300598）→ 2025-07-01 10:32（002015），跨 3 个交易日。\n\n')
        f.write('按模型：M1 7 / M2 1 / M3 8 / M4 12 / M5 10。\n\n')
        f.write('### 影响\n\n')
        f.write('- 尾部依赖结论：不改变\n')
        f.write('- 「无可靠 Edge」结论：不改变\n')
        f.write('- **风险描述：显著改变**（21 笔 ≠ 265 笔）\n\n')
        f.write('### 证据文件\n\n')
        f.write('- `research/phase2e/validation/phase2e_audit_stage6_supplement.py`\n')
        f.write('- `research/phase2e/backtest/phase6/phase6_supplement_audit.csv`\n')
        f.write('- `research/phase2e/reports/phase2e_stage6_supplement_audit.md`\n\n')
        f.write('**原阶段6 报告文件未被修改，保留原样。**\n')
    print('  已写: %s' % cp)

    # ---- reproduction_commands.md ----
    rp = os.path.join(REG, 'reproduction_commands.md')
    with open(rp, 'w', encoding='utf-8') as f:
        f.write('# 复现命令\n\n')
        f.write('工作目录：`D:/DeepseekHarness/股票分析投资`  \n')
        f.write('Python：`C:/Users/Phoenix/.dsh/dsh-runtimes/dsh-primary-runtime/dependencies/python/python.exe`  \n')
        f.write('Git commit：`%s`（分支 `%s`）\n\n' % (commit[:7], branch))
        f.write('## 环境变量\n\n```powershell\n')
        f.write('$env:PYTHONIOENCODING=\x27utf-8\x27\n')
        f.write('$py=\x27C:\\Users\\Phoenix\\.dsh\\dsh-runtimes\\dsh-primary-runtime\\dependencies\\python\\python.exe\x27\n')
        f.write('```\n\n')
        f.write('## 阶段1 特征\n\n```powershell\n')
        f.write('& $py -X utf8 research\\phase2e\\features\\phase2e_daily_cache.py\n')
        f.write('& $py -X utf8 research\\phase2e\\features\\phase2e_daily_supplement.py\n')
        f.write('& $py -X utf8 research\\phase2e\\features\\phase2e_features.py\n')
        f.write('& $py -X utf8 research\\phase2e\\features\\phase2e_feature_audit.py\n```\n\n')
        f.write('## 阶段2 五模型\n\n```powershell\n')
        for fn in ('phase2e_model_atr', 'phase2e_model_support_resistance',
                   'phase2e_model_vwap', 'phase2e_model_opening_pullback',
                   'phase2e_model_breakout_retest'):
            f.write('& $py -X utf8 research\\phase2e\\models\\%s.py\n' % fn)
        f.write('& $py -X utf8 research\\phase2e\\tests\\test_phase2e_models.py\n```\n\n')
        f.write('## 阶段3 盘前回测\n\n```powershell\n')
        f.write('& $py -X utf8 research\\phase2e\\backtest\\phase2e_bt_premarket.py\n')
        f.write('& $py -X utf8 research\\phase2e\\validation\\phase2e_audit_stage3.py\n```\n\n')
        f.write('## 阶段4 盘中回测\n\n```powershell\n')
        f.write('& $py -X utf8 research\\phase2e\\validation\\phase2e_vwap_auction_audit.py\n')
        f.write('& $py -X utf8 research\\phase2e\\backtest\\phase2e_bt_intraday.py\n')
        f.write('& $py -X utf8 research\\phase2e\\validation\\phase2e_audit_stage4.py\n```\n\n')
        f.write('## 阶段5 退出策略\n\n```powershell\n')
        f.write('& $py -X utf8 research\\phase2e\\backtest\\phase2e_bt5_exits.py\n')
        f.write('& $py -X utf8 research\\phase2e\\validation\\phase2e_audit_stage5.py\n```\n\n')
        f.write('## 阶段6 Walk-Forward\n\n```powershell\n')
        f.write('& $py -X utf8 research\\phase2e\\validation\\phase2e_audit_stage6_step1.py\n')
        f.write('& $py -X utf8 research\\phase2e\\backtest\\phase2e_walkforward.py\n')
        f.write('& $py -X utf8 research\\phase2e\\validation\\phase2e_audit_stage6.py\n')
        f.write('& $py -X utf8 research\\phase2e\\validation\\phase2e_audit_stage6_supplement.py\n```\n\n')
        f.write('## 基准校验\n\n```powershell\n')
        f.write('& $py -X utf8 research\\baseline_registry\\verify_baseline.py\n```\n\n')
        f.write('## 已知注意事项\n\n')
        f.write('1. `stock_code` 在 CSV 中保留前导零，读取必须 `dtype={"stock_code": str}`\n')
        f.write('2. 2025 分钟成交量单位=手，2026=股，需按年份归一化\n')
        f.write('3. 2026H2 日线为分钟聚合，静态字段（is_st/industry/float_mv）为代理\n')
        f.write('4. 同一股票同日多模型信号不能当独立样本\n')
    print('  已写: %s' % rp)

    # ---- attempt_log.csv ----
    ap = os.path.join(REG, 'attempt_log.csv')
    rows = [
        ('A001', '2026-12-11', 'ATR区间(1.5倍)20日胜率', '盘前区间回测',
         '520样本全量', '中位负，胜率42-47%', '无效', 'C4,C5', 'phase2e_bt_trades_M1_atr.csv', '是'),
        ('A002', '2026-12-11', '支撑阻力区间择时', '盘前区间回测',
         '520样本全量', '仅132区间，20次触及，样本不足', '不确定', 'C4', 'phase2e_bt_trades_M2_sr.csv', '是'),
        ('A003', '2026-12-11', 'VWAP均值回归', '盘中回测',
         '2080快照', '日胜率44.8%，中位负', '无效', 'C5', 'phase2e_bt4_stockday_M3_vwap.csv', '是'),
        ('A004', '2026-12-11', '开盘回撤反弹', '盘中回测',
         '2080快照', '日胜率42.6%，中位负', '无效', 'C5', 'phase2e_bt4_stockday_M4_pullback.csv', '是'),
        ('A005', '2026-12-11', '突破回踩', '盘中回测',
         '2080快照', '日胜率32.8%，最差', '无效', 'C5', 'phase2e_bt4_stockday_M5_breakout.csv', '是'),
        ('A006', '2026-12-11', '九种退出策略比较', '退出研究',
         '563入场×9', '仅trailing均值正但中位负', '部分有效', 'C9', 'phase2e_bt5_trades.csv', '是'),
        ('A007', '2026-12-11', '3%移动止盈', '首尾依赖分析',
         '397 OOS', '去Top5%后+0.26%，去Top10%转负', '高度依赖尾部', 'C9', 'phase6_trailing_tail.csv', '是'),
        ('A008', '2026-12-11', 'Walk-Forward 3窗口', '时序样本外',
         '397 OOS', '无组合达到可靠Edge', '无Edge', 'C11', 'phase6_oos_summary.csv', '是'),
        ('A009', '2026-12-11', '首板次日 vs 非首板', '形态分组',
         '520', '首板-1.21%，非首板+1.44%', '形态差异显著', 'C6', 'phase2e_bt4_by_pattern_*.csv', '是'),
        ('A010', '2026-12-11', '大跌反包形态', '形态分组',
         '32样本', 'M3 +5.63%(胜90.9%)，M4 +3.03%', '样本不足待验证', 'C7', 'phase2e_bt4_by_pattern_*.csv', '是'),
    ]
    df = pd.DataFrame(rows, columns=[
        'attempt_id', 'date', 'hypothesis', 'design', 'sample',
        'result', 'verdict', 'ref_claims', 'artifact', 'is_reported'])
    df.to_csv(ap, index=False, encoding='utf-8-sig')
    print('  已写: %s (%d 条)' % (ap, len(df)))

    # 同步 VERSIONS 里的 commit
    vp = os.path.join(REG, 'VERSIONS.md')
    s = open(vp, encoding='utf-8').read()
    s = s.replace('| %s |' % 'UNKNOWN', '| %s |' % (commit[:7] if commit else 'UNKNOWN'))
    open(vp, 'w', encoding='utf-8').write(s)
    print('  已同步 VERSIONS.md')


if __name__ == '__main__':
    main()
