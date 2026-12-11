# 语义证据重试优化：案例 102 验证

2026-11-24 使用 `deepseek-flash`（非思考模式、temperature 0）对 dddlib 案例 102 `testIsBlank` 运行一次 SemAlign-Evo；独立检出及 Maven 适配、CPU 重排、过滤检索库与上次困难案例试验相同。通过 `uv run python experiments/resumable_benchmark.py --run-dir run_logs/semantic_evidence_retry_102_20261124 --method semalign --model deepseek-flash --start-index 102 --end-index 103 --temperature 0` 执行。

首次计划把 `getQueryCriterion` 标为 `changes[1].evidence[0]` 的 `production_diff` 证据，但该文本不在旧、新生产方法中。新的重试提示给出具体证据路径、文本可匹配的其他来源以及各输入片段，并要求不得为了通过验证伪造证据。第二次计划把这一证据标为 `context`，并继续在 modify 决策中引用实际生产方法中的 `criterion = criterion.and`；计划通过校验。首个执行候选返回 state 3、类级行覆盖率 1.0。结果中测试断言初始查询的 `isBlank("name")` 产生预期 OR 条件。

先前同案例一次运行在计划阶段三次均因证据归属错误中止；本次只是一次成功观察，不能据此证明稳定改善或因果优势。证据校验对生产代码引用匹配旧方法或新方法的任意子串，尚不证明该子串位于变更行，也不证明它能够在语义上支持某项决策。检索库缺乏完整来源信息，不能排除近重复泄漏。

[运行进度](run_logs/semantic_evidence_retry_102_20261124/progress.json)、[交互日志](run_logs/semantic_evidence_retry_102_20261124/attempts/0102/001/output/102__102_dddlib_32f7a/tse.log)、[语义计划](run_logs/semantic_evidence_retry_102_20261124/attempts/0102/001/output/102__102_dddlib_32f7a/semantic_plan.json)、[结果](run_logs/semantic_evidence_retry_102_20261124/attempts/0102/001/output/102__102_dddlib_32f7a/result.json)。未运行完整数据集或变异测试。
