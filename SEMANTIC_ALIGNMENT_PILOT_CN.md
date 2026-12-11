# 语义对齐试验记录

> **检索污染修正：** 后续审计发现案例 1、2、3 的已保存检索样例包含对应开发者参考断言。因此本文档中的生成结果不能用于证明语义对齐的独立泛化或因果优势。审计证据与四方法准备情况见 [四方法试验记录](FOUR_METHOD_PILOT_CN.md)。

本记录是探索性试验，不代表总体性能。两个案例均来自 dddlib 同一提交，每种配置只记录了一次结果；案例 1 的语义计划提示版本早于案例 3。模型为本地 Qwen3 8B，temperature 为 0，重排序在 CPU 上运行。项目使用独立克隆、Java 8 执行 Maven，并使用临时 Maven 适配排除无关模块及替换 JPA 依赖。两组共享此适配。

| 样例 | 原始 CommitUp | 语义对齐原型 | 观察 |
| --- | --- | --- | --- |
| 1 `testLeProp` | 返回成功，但删除原有断言；2 次执行候选 | 返回成功，保留与开发者测试核心一致的相等断言；5 次执行候选 | 单次观察中避免了基线的断言缺失；增加了候选次数 |
| 3 `testContainsText` | 返回成功，但断言全部被注释；6 次执行候选 | 返回状态 1（测试失败）；5 次执行候选，另有 1 次候选被结构检查拒绝 | 没有得到有效更新；不能把保留断言等同于成功 |

案例 1：[基线结果](run_logs/benchmark__2c1281b4-e1ee-4677-91bd-1a16616b6997/1__1_dddlib_32f7a/result.json)、[语义对齐结果](run_logs/benchmark__5f0dce08-bba6-44d0-8242-255395f8d555/1__1_dddlib_32f7a/result.json)、[语义计划](run_logs/benchmark__5f0dce08-bba6-44d0-8242-255395f8d555/1__1_dddlib_32f7a/semantic_plan.json)。

案例 3：[基线结果](run_logs/benchmark__d05d5bea-720a-42df-8eaa-2b127296dbf6/3__3_dddlib_32f7a/result.json)、[语义对齐结果](run_logs/benchmark__da02e337-6719-4b02-90ad-c750876eef4a/3__3_dddlib_32f7a/result.json)、[语义对齐日志](run_logs/benchmark__da02e337-6719-4b02-90ad-c750876eef4a/3__3_dddlib_32f7a/tse.log)。

## 具体案例：testLeProp

旧测试验证 `leProp("id", "name")` 生成的查询条件集合包含 `LePropCriterion`。基线最终只调用 `instance.leProp("id", "name")`，没有执行任何断言。语义对齐版本生成了：

```java
assertEquals(new LePropCriterion("id", "name"),
    instance.leProp("id", "name").getQueryCriterion());
```

它保留了对查询条件的检查，并在该次执行中通过项目测试；这只是一个具体样例，不能证明所有语义均被保留。当前语义计划和断言保护同时启用，不能从这次比较中判断哪一部分造成差异。类级覆盖率也不能证明变更行被全部覆盖。

下一轮需要固定实现版本、独立保存每次 Maven 报告，预先选择多个项目及案例并重复运行；统计计划中止、执行失败和断言质量，且不可排除未成功生成结果的案例。

## 案例 1：当前版本的额外配对运行

2026-11-15 使用同一代码版本及相同模型、温度、克隆和 Maven 适配，先后运行两组。基线执行 6 个候选，返回状态 2，保存的最佳候选没有有效断言；语义对齐版本执行 3 个候选，返回状态 3，生成 `assertEquals(new LePropCriterion("id", "name"), instance.leProp("id", "name").getQueryCriterion())`。语义对齐版本最终的 `CriteriaQueryTest` 报告为 42 个测试、0 个失败和 0 个错误。

[基线结果](run_logs/benchmark__3ff30651-e263-47c7-a178-5d1390118f38/1__1_dddlib_32f7a/result.json)、[语义对齐结果](run_logs/benchmark__fba2f60f-7c07-4877-997c-692d3c9c46cb/1__1_dddlib_32f7a/result.json)、[语义对齐日志](run_logs/benchmark__fba2f60f-7c07-4877-997c-692d3c9c46cb/1__1_dddlib_32f7a/tse.log)和 [Maven 报告](run_logs/benchmark__fba2f60f-7c07-4877-997c-692d3c9c46cb/1__1_dddlib_32f7a/surefire-report.txt)。这是同一案例的单次额外配对，不能作为整体成功率或稳定性的估计。

## 案例 0：原本容易通过的样例

基线与语义对齐均在第一个执行候选中生成与开发者核心断言一致的测试，状态均为 3，类级行覆盖率均为 1.0。语义对齐的计划先有一次 JSON 格式错误，再成功进入生成；它增加了额外模型工作，但本次未观察到质量改善。基线记录早于提示调整，不属于同时间的严格重复配对。

[基线结果](run_logs/benchmark__1f2e891d-00b8-4ad5-9327-45a711e92c04/0__0_dddlib_32f7a/result.json)、[语义对齐结果](run_logs/benchmark__f17a665c-4541-4feb-bb6d-7cf4530b8b60/0__0_dddlib_32f7a/result.json)、[语义对齐日志](run_logs/benchmark__f17a665c-4541-4feb-bb6d-7cf4530b8b60/0__0_dddlib_32f7a/tse.log)和 [Maven 报告](run_logs/benchmark__f17a665c-4541-4feb-bb6d-7cf4530b8b60/0__0_dddlib_32f7a/surefire-report.txt)。
# 逐项对齐计划验证

使用 `qwen3-8b-ollama` 在 dddlib 案例 2 `testNotNull` 上运行更新后的逐项计划，模型提取 1 个语义并给出 1 条 `modify` 决策；计划通过结构和引用检查。六个执行候选均未通过编译，最终状态为 0，保存候选仍使用旧接口。模型提取的语义数量由实际测试决定，此例只有一个单元不代表算法会将所有测试压缩成一个单元；也不能由结构检查证明提取完整或决策正确。

[计划](run_logs/benchmark__2baa0edb-1272-4b2a-bcfb-e13570d6db27/2__2_dddlib_32f7a/semantic_plan.json)、[结果](run_logs/benchmark__2baa0edb-1272-4b2a-bcfb-e13570d6db27/2__2_dddlib_32f7a/result.json)、[交互日志](run_logs/benchmark__2baa0edb-1272-4b2a-bcfb-e13570d6db27/2__2_dddlib_32f7a/tse.log)。运行目录为 `CommitUp/`，独立检出为 `/tmp/semalign-itemized-pilot/dddlib`，使用过滤库 `/tmp/semalign-heldout/database-v2.json`、CPU 重排、Java 17 Maven 适配，执行 `./run-local.sh --model qwen3-8b-ollama --start-index 2 --end-index 3 --temperature 0 --semantic-alignment`。过滤方法不能保证无近重复泄漏。

# 失败修复与复测

针对案例 2 `testNotNull` 的 Qwen3 失败，补充了编译诊断兜底：当 Maven 只输出 `cannot find symbol` 且根 pom 明确启用 fork 编译时，暂时关闭 fork 重试诊断并恢复 pom，仍以首次编译结果为准。隔离测试确认该案例可恢复缺失符号 `getQueryCriterions()`；这不是对所有构建配置的保证。还增加了重复候选检测、修复阶段的 API 证据、旧测试初始化与候选依赖实现、模型格式问题的有限修正，以及嵌套 Java 代码块解析。候选依赖实现不证明运行时采用哪个实现。

Qwen3 的一次中间复测 [结果](run_logs/benchmark__f5437aad-4757-4056-9e52-a2034570ee0e/2__2_dddlib_32f7a/result.json) 仍编译失败，但日志显示详细诊断被送入模型，重复候选被识别；另一次 [日志](run_logs/benchmark__16f0a611-6c0c-49f9-b97c-a4b577039224/2__2_dddlib_32f7a/tse.log) 在计划校验后停止，未产生测试结果。进一步的 Qwen3 调试也未得到成功候选，不能宣称已解决所有模型的推理失败。

最终使用官方 `deepseek-flash`（关闭思考模式、temperature 0）、过滤检索库和独立 dddlib 检出执行案例 2：计划阶段曾重试，首个执行候选通过，生成的相等断言与开发者参考一致，测试类 42 个测试通过。[结果](run_logs/benchmark__6b43525a-edcc-4b59-b25f-7e89e5ae3c0b/2__2_dddlib_32f7a/result.json)、[日志](run_logs/benchmark__6b43525a-edcc-4b59-b25f-7e89e5ae3c0b/2__2_dddlib_32f7a/tse.log)、[测试报告](run_logs/benchmark__6b43525a-edcc-4b59-b25f-7e89e5ae3c0b/2__2_dddlib_32f7a/surefire-report.txt)。此次使用的是之前已通过的较强模型，不能证明上述修改造成性能提升；单案例也不能代表整体可靠性。

从 `CommitUp/` 使用 `JAVA_REPO_PATH=/tmp/semalign-repair-deepseek`、`COMMITUP_RAG_DATABASE=/tmp/semalign-heldout/database-v2.json`、`JAVA_HOME=/usr/lib/jvm/java-17-openjdk-amd64`、`PATH=/tmp/commitup-maven-bin:$PATH`、`RERANKER_DEVICE=cpu`、官方 API 地址及密钥环境变量，执行 `./run-local.sh --model deepseek-flash --start-index 2 --end-index 3 --temperature 0 --semantic-alignment`。未运行完整基准。

# Qwen3 最后一次复测

补充依赖实现证据、格式修复及更明确的计划重试提示后，Qwen3 案例 2 的计划经过一次重试后通过校验，但最终仍为编译失败；2 次候选实际执行，4 次重复候选被拦截。模型尝试引入新的 `isNull` 条件并构造 AND 场景，未能正确保留原始单条件测试。详见[结果](run_logs/benchmark__1fae87c3-69d2-4d92-abf9-2c2cda3f0078/2__2_dddlib_32f7a/result.json)和[日志](run_logs/benchmark__1fae87c3-69d2-4d92-abf9-2c2cda3f0078/2__2_dddlib_32f7a/tse.log)。这说明本次程序层面的修复未解决 Qwen3 的语义推理失败，不应报告为通过。

