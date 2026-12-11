# RQ1：复合查询案例配对试验

## 案例选择与配置

在运行前，检查已具备运行环境且同属目标提交的 dddlib 旧测试和生产代码变化，选择同时构造多个条件对象的 AND、OR 场景：索引 93 `testAnd` 和索引 102 `testIsBlank`。两者旧测试均为 9 行，构造 3 个条件对象；上次试验的索引 1、2 旧测试均为 5 行。这是基于代码结构的复杂度选择，不能证明它们对所有方法或模型都更难。选择时未使用开发者更新后的测试或运行结果。

两个案例均来自提交 `32f7a3d1d6d33c31e154fe893ab8ea3b73b32389`。每种方法每例运行一次；顺序依次为 CommitUp/93、SemAlign-Evo/93、SemAlign-Evo/102、CommitUp/102。模型为官方 `deepseek-flash`、非思考模式、temperature 0；使用独立 dddlib 检出、同一 Maven 适配和过滤检索库。四组结果清单中的代码指纹相同：`27226fe0bb36f1fa650b401085567fa0e287e939f866c2fbd4bf8f6db88349bb`；数据集 SHA-256 为 `62818e1b03361b9cd1a9a088372a69d814296aff2ee6304bd69b0d180743c0bf`；检索库 SHA-256 为 `e881e4e68453c9753da053fced27cabdf9f1fbbb63554393e66e554e15064bf2`。

## 结果

| 方法 | 案例 | 结果 | 执行候选数 | 模型响应数 | 运行耗时（秒） | 生产类行覆盖率 | 测试报告 |
| --- | --- | --- | ---: | ---: | ---: | ---: | --- |
| CommitUp | 93 testAnd | 通过 | 1 | 3 | 67.1 | 100% | 42/42，目标方法执行 |
| SemAlign-Evo | 93 testAnd | 通过 | 1 | 4 | 68.6 | 100% | 42/42，目标方法执行 |
| CommitUp | 102 testIsBlank | 通过 | 3 | 9 | 87.5 | 100% | 42/42，目标方法执行 |
| SemAlign-Evo | 102 testIsBlank | 通过 | 1 | 5 | 76.0 | 100% | 42/42，目标方法执行 |

四次生成的目标测试均保留了旧测试的主要场景与相应相等断言，JUnit XML 确认目标方法运行且没有失败；其中 SemAlign-Evo 的 `testAnd` 将实际值赋给局部变量后再比较，与直接比较的写法不同。CommitUp 的 `testIsBlank` 还额外加入一个多个条件组合的断言。人工核对和执行通过不证明语义完全等价。

案例 102 中，CommitUp 的第一个候选调用旧接口而编译失败；第二个候选在额外组合场景中的断言失败；第三个候选通过。SemAlign-Evo 计划阶段经历 1 次格式/证据重试，首个实际执行候选通过。两组额外测试内容不同，不能把本例差异单独归因于语义对齐。案例 93 中两组都在首个执行候选通过。两例各运行一次，两组的观察通过数均为 2/2；不支持推断总体成功率或统计显著性。

候选数统计日志中的 `test update testcase`；模型响应数统计 `----Assistant`，包含意图分析、计划和错误分析，不能代替 token、费用或纯推理时间。耗时包含模型服务、项目编译、本地 CPU 重排及加载，易受运行顺序和环境影响。100% 是生产**类级别行覆盖率**，不是变更行覆盖率。未运行变异测试、计算 token 或费用。

事后检查四次实际检索片段和首次候选执行前的模型用户消息，均未发现对应开发者参考断言的精确文本（忽略空白）。方法名过滤和精确检查不能排除近重复、同提交或相关演化泄漏；两个案例来自同一提交，无法代表跨项目泛化。

## 结果文件

- [CommitUp / 93](run_logs/rq1_deepseek_hard_v2_commitup_93_20261124/progress.json)
- [SemAlign-Evo / 93](run_logs/rq1_deepseek_hard_v2_semalign_93_20261124/progress.json)
- [SemAlign-Evo / 102](run_logs/rq1_deepseek_hard_v2_semalign_102_20261124/progress.json)
- [CommitUp / 102](run_logs/rq1_deepseek_hard_v2_commitup_102_20261124/progress.json)

各目录包含配置清单、进度、模型交互日志、结果和 Surefire XML/TXT；`progress.json` 指向结果文件并记录哈希。初始四组尝试因数据缺少可选 `summary_commit` 字段而在模型调用前中止；修复后使用新运行目录重新执行。数据集中有 187/248 条缺少该字段。中止尝试保留于 `rq1_deepseek_hard_*`，未计为方法失败。

## 执行方式

从 `CommitUp/`，以独立检出 `/tmp/commitup-rq1-hard-20261124/dddlib`、`JAVA_REPO_PATH=/tmp/commitup-rq1-hard-20261124`、`COMMITUP_RAG_DATABASE=/tmp/semalign-heldout/database-v2.json`、`JAVA_HOME=/usr/lib/jvm/java-17-openjdk-amd64`、`PATH=/tmp/commitup-maven-bin:$PATH`、`RERANKER_DEVICE=cpu`、`LLM_INFERENCE_BASE_URL=https://api.deepseek.com` 和网关密钥环境变量，按上面的执行顺序运行：

```sh
uv run python experiments/resumable_benchmark.py --run-dir "run_logs/rq1_deepseek_hard_v2_${method}_${index}_20261124" --method "$method" --model deepseek-flash --start-index "$index" --end-index "$((index+1))" --temperature 0
```

实际 Maven 包装器选择 Java 8、裁剪无关模块并适配 JPA 依赖，环境并非原始项目完全未修改的环境。本轮没有运行数据集的其他案例。
