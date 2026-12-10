# 阶段1 消息分类测试报告

生成时间：2026-12-10 13:03:49

## 重要说明：样本量不足

**微信库当前只有 13 条可读消息**（`read_recent` 上限，历史转发记录不含原始文本）。

这是**极小样本**，不足以证明分类器在长期真实场景下的稳定性。

本轮补充了 **16 条合成格式变体**测试鲁棒性，但合成样本不能替代真实样本。


## A. 真实消息分类结果

| 时间 | 股票数 | 人工标注 | 分类结果 | 置信度 | 待确认 | 正确 |
|---|---|---|---|---|---|---|
| 2026-12-08 13:57 | 165 | forward_history | forward_history | high | 否 | ✅ |
| 2026-12-08 13:58 | 154 | forward_history | forward_history | high | 否 | ✅ |
| 2026-12-08 13:59 | 97 | forward_history | forward_history | high | 否 | ✅ |
| 2026-12-08 19:00 | 4 | recap | recap | high | 否 | ✅ |
| 2026-12-08 20:44 | 1 | recap | recap | high | 否 | ✅ |
| 2026-12-09 09:29 | 4 | recommendation | recommendation | high | 否 | ✅ |
| 2026-12-09 10:22 | 1 | recap | recap | high | 否 | ✅ |
| 2026-12-09 10:52 | 1 | recap | recap | high | 否 | ✅ |
| 2026-12-09 11:21 | 1 | recap | recap | high | 否 | ✅ |
| 2026-12-09 18:49 | 1 | recap | recap | high | 否 | ✅ |
| 2026-12-10 09:30 | 5 | recommendation | recommendation | high | 否 | ✅ |
| 2026-12-10 11:09 | 4 | recap | recap | high | 否 | ✅ |
| 2026-12-10 11:52 | 1 | recap | recap | high | 否 | ✅ |

**正确 13 / 13**

### 混淆矩阵

| 真值＼预测 | recommendation | recap | forward_history | unknown |
|---|---|---|---|---|
| recommendation | 2 | . | . | . |
| recap | . | 8 | . | . |
| forward_history | . | . | 3 | . |

## B. 格式变体鲁棒性

| 用例 | 期望 | 结果 | 正确 | 待确认 |
|---|---|---|---|---|
| 推荐-标准 | recommendation | recommendation | ✅ | 否 |
| 推荐-无空格 | recommendation | recommendation | ✅ | 否 |
| 推荐-代码在前 | recommendation | recommendation | ✅ | 否 |
| 推荐-多只 | recommendation | recommendation | ✅ | 否 |
| 推荐-窗口边缘09:44 | recommendation | recommendation | ✅ | 否 |
| 推荐-窗口外08:00 | unknown | unknown | ✅ | 是 |
| 推荐-窗口外14:00 | unknown | unknown | ✅ | 是 |
| 宣传-涨停 | recap | recap | ✅ | 否 |
| 宣传-买点 | recap | recap | ✅ | 否 |
| 宣传-内部 | recap | recap | ✅ | 否 |
| 宣传-办卡 | recap | recap | ✅ | 否 |
| 转发-聊天记录 | forward_history | forward_history | ✅ | 否 |
| 转发-大量代码 | forward_history | forward_history | ✅ | 否 |
| 未知-无代码 | unknown | unknown | ✅ | 是 |
| 未知-有代码无标题 | unknown | unknown | ✅ | 是 |
| 未知-空消息 | unknown | unknown | ✅ | 是 |

**正确 16 / 16**

## C. 各类型样本覆盖度

| 类型 | 真实样本数 | 合成样本数 | 评估 |
|---|---|---|---|
| recommendation | 2 | 5 | ⚠️ 真实样本极少（2），结论弱 |
| recap | 8 | 4 | ✅ 有 8 条真实样本 |
| forward_history | 3 | 2 | ✅ 有 3 条真实样本 |
| unknown | 0 | 5 | ❌ 无真实样本，仅有合成 |

## D. 明确无法确认的项

1. **同一天多条真实推荐**：当前 13 条中只有 12-10 一天同时有推荐+宣传，**没有"同一天两条真实推荐"的真实样本**
2. **多个投顾同时推荐**：13 条全部来自同一个微信会话（`25984983007434961@openim`），**没有多投顾样本**
3. **同一投顾多次发送推荐**：无样本
4. **长期格式变化**：仅有 3 天数据，无法验证格式漂移
5. **非交易时段推荐**：无真实样本（合成测试已覆盖）

## E. 结论

- 真实样本 13 条，分类正确 13 条（100%）
- 合成变体 16 条，正确 16 条（100%）
- **真实样本量不足以宣称分类器已在生产环境验证**
- 建议：继续每日累积真实消息，至少 100 条后再评估