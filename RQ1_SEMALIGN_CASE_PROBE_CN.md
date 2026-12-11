# SemAlign-Evo 案例探索（2026-11-24）

本次在运行前选择 dddlib 同一提交 `32f7a3d1d6d33c31e154fe893ab8ea3b73b32389` 的案例 3 `testContainsText`（曾出现旧测试断言被丢弃）及案例 102 `testIsBlank`（复测先前候选次数差异）。各方法每例运行一次；执行顺序为 CommitUp/3、SemAlign-Evo/3、SemAlign-Evo/102、CommitUp/102。使用官方 `deepseek-flash`、非思考模式、temperature 0、同一个过滤检索库和临时 Java/Maven 适配。四组清单的代码、数据集和检索库指纹相同；不保证模型服务版本固定或运行之间独立。

| 案例 | 方法 | 状态 | 实际执行候选 | 模型响应 | 耗时 | 观察 |
| --- | --- | --- | ---: | ---: | ---: | --- |
| 3 | CommitUp | 通过（state 3） | 1 | 3 | 118.0 秒 | 验证先添加 eq，再组合 containsText 的场景；没有单独验证原测试的无前置条件场景 |
| 3 | SemAlign-Evo | 通过（state 3） | 1 | 5 | 128.3 秒 | 在无前置条件下验证 containsText，保留原测试场景；没有验证组合条件场景 |
| 102 | SemAlign-Evo | 运行中止 | 0 | — | 70.4 秒 | 三次语义计划校验失败，未产生测试结果 |
| 102 | CommitUp | 通过（state 3） | 1 | 3 | 65.3 秒 | 原复合 OR 场景的断言通过 |

案例 3 的旧测试检查全新查询调用 `containsText("name", "a")` 后是否含有对应条件。SemAlign-Evo 的测试检查 `getQueryCriterion()` 等于该条件，保留这一单条件场景；CommitUp 的测试先执行 `eq("id", 1)`，再检查 `AndCriterion`，覆盖组合场景，但未单独执行无前置条件场景。前者在**旧场景保留**维度更贴合原测试，后者验证了另一条有意义的行为；不应据此认定前者总体测试质量或成功率更高。两者都以一次执行候选达到 state 3，无法从本次案例证明 RQ1 成功率提升。模型响应按日志中 `----Assistant` 统计，耗时包括模型服务、CPU 重排、Maven 等。

案例 102 的 SemAlign-Evo 将 `getQueryCriterion` 标为生产代码 diff 证据，但校验器指出该文本不在对应输入中；重试后同一证据错误持续出现，最终抛出 `Could not obtain a valid semantic alignment plan after three attempts`。本轮是方法执行中止，不是 Maven 测试失败。上一次配对中 SemAlign-Evo 首个候选通过、CommitUp 第三个候选通过；本次没有复现该候选次数优势，反而只有 CommitUp 产出结果。见 [先前记录](RQ1_DEEPSEEK_HARD_PILOT_CN.md)。

案例 3 两组都使用按方法名过滤的检索库；实际检索的共演化样例不含该案例开发者参考断言的精确文本。但库缺少完整来源信息，不能排除近重复或相关泄漏。结果是同项目同提交的探索性观察，测试通过也不等于语义完全正确。

## 数据

- [案例 3 CommitUp 结果](run_logs/rq1_advantage_probe_20261124_3_commitup/attempts/0003/001/output/3__3_dddlib_32f7a/result.json)、[交互日志](run_logs/rq1_advantage_probe_20261124_3_commitup/attempts/0003/001/output/3__3_dddlib_32f7a/tse.log)
- [案例 3 SemAlign-Evo 结果](run_logs/rq1_advantage_probe_20261124_3_semalign/attempts/0003/001/output/3__3_dddlib_32f7a/result.json)、[语义计划](run_logs/rq1_advantage_probe_20261124_3_semalign/attempts/0003/001/output/3__3_dddlib_32f7a/semantic_plan.json)、[交互日志](run_logs/rq1_advantage_probe_20261124_3_semalign/attempts/0003/001/output/3__3_dddlib_32f7a/tse.log)
- [案例 102 SemAlign-Evo 进度](run_logs/rq1_advantage_probe_20261124_102_semalign/progress.json)、[错误日志](run_logs/rq1_advantage_probe_20261124_102_semalign/attempts/0102/001/process.log)、[计划校验日志](run_logs/rq1_advantage_probe_20261124_102_semalign/attempts/0102/001/output/102__102_dddlib_32f7a/tse.log)
- [案例 102 CommitUp 结果](run_logs/rq1_advantage_probe_20261124_102_commitup/attempts/0102/001/output/102__102_dddlib_32f7a/result.json)

运行入口为 `uv run python experiments/resumable_benchmark.py --run-dir <目录> --method <commitup|semalign> --model deepseek-flash --start-index <索引> --end-index <索引+1> --temperature 0`；设置独立检出 `/tmp/commitup-rq1-hard-20261124`、过滤库 `/tmp/semalign-heldout/database-v2.json`、CPU 重排、Java/Maven 适配和官方 API 环境变量。未运行完整数据集、变异测试或统计检验。
