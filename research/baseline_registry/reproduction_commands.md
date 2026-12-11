# 复现命令

工作目录：`D:/DeepseekHarness/股票分析投资`  
Python：`C:/Users/Phoenix/.dsh/dsh-runtimes/dsh-primary-runtime/dependencies/python/python.exe`  
Git commit：`324a51f`（分支 `feature/advisor-decision-assistant-v1`）

## 环境变量

```powershell
$env:PYTHONIOENCODING='utf-8'
$py='C:\Users\Phoenix\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe'
```

## 阶段1 特征

```powershell
& $py -X utf8 research\phase2e\features\phase2e_daily_cache.py
& $py -X utf8 research\phase2e\features\phase2e_daily_supplement.py
& $py -X utf8 research\phase2e\features\phase2e_features.py
& $py -X utf8 research\phase2e\features\phase2e_feature_audit.py
```

## 阶段2 五模型

```powershell
& $py -X utf8 research\phase2e\models\phase2e_model_atr.py
& $py -X utf8 research\phase2e\models\phase2e_model_support_resistance.py
& $py -X utf8 research\phase2e\models\phase2e_model_vwap.py
& $py -X utf8 research\phase2e\models\phase2e_model_opening_pullback.py
& $py -X utf8 research\phase2e\models\phase2e_model_breakout_retest.py
& $py -X utf8 research\phase2e\tests\test_phase2e_models.py
```

## 阶段3 盘前回测

```powershell
& $py -X utf8 research\phase2e\backtest\phase2e_bt_premarket.py
& $py -X utf8 research\phase2e\validation\phase2e_audit_stage3.py
```

## 阶段4 盘中回测

```powershell
& $py -X utf8 research\phase2e\validation\phase2e_vwap_auction_audit.py
& $py -X utf8 research\phase2e\backtest\phase2e_bt_intraday.py
& $py -X utf8 research\phase2e\validation\phase2e_audit_stage4.py
```

## 阶段5 退出策略

```powershell
& $py -X utf8 research\phase2e\backtest\phase2e_bt5_exits.py
& $py -X utf8 research\phase2e\validation\phase2e_audit_stage5.py
```

## 阶段6 Walk-Forward

```powershell
& $py -X utf8 research\phase2e\validation\phase2e_audit_stage6_step1.py
& $py -X utf8 research\phase2e\backtest\phase2e_walkforward.py
& $py -X utf8 research\phase2e\validation\phase2e_audit_stage6.py
& $py -X utf8 research\phase2e\validation\phase2e_audit_stage6_supplement.py
```

## 基准校验

```powershell
& $py -X utf8 research\baseline_registry\verify_baseline.py
```

## 已知注意事项

1. `stock_code` 在 CSV 中保留前导零，读取必须 `dtype={"stock_code": str}`
2. 2025 分钟成交量单位=手，2026=股，需按年份归一化
3. 2026H2 日线为分钟聚合，静态字段（is_st/industry/float_mv）为代理
4. 同一股票同日多模型信号不能当独立样本
