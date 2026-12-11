# RQ1 小规模配对试验

## 范围与配置

选取 CommitUp 数据集索引 1、2（`testLeProp`、`testNotNull`），均来自 dddlib 同一提交 `32f7a3d1d6d33c31e154fe893ab8ea3b73b32389`。每个方法、案例各运行一次，顺序为 CommitUp 的两个案例，再运行 SemAlign-Evo 的两个案例。两组均使用 DeepSeek 官方 `deepseek-flash`、非思考模式、temperature 0，同一 Maven 适配和检索库，按案例重置独立的临时项目检出。

SemAlign-Evo 包含语义计划、结构检查及额外生产代码上下文；因此这是完整方法与 CommitUp 的对比，而不是语义对齐模块的消融。每组清单中的代码指纹相同（`6076466d57628caea6d8eb43f2ee7d3485592c2301154436dfd6e318d7e11198`），数据集 SHA-256 为 `62818e1b03361b9cd1a9a088372a69d814296aff2ee6304bd69b0d180743c0bf`，检索库 SHA-256 为 `e881e4e68453c9753da053fced27cabdf9f1fbbb63554393e66e554e15064bf2`。代码指纹的具体覆盖范围见运行器实现；它并未固定模型提供方的服务版本或全部依赖。

## 结果

| 方法 | 案例 | 状态 | 实际编译候选数 | 模型响应数 | 运行耗时（秒） | 生产类行覆盖率 | 测试类报告 |
| --- | --- | --- | ---: | ---: | ---: | ---: | --- |
| CommitUp | testLeProp | 通过 | 2 | 7 | 130.3 | 100% | 43/43 通过，目标方法执行 |
| CommitUp | testNotNull | 通过 | 1 | 3 | 64.4 | 100% | 42/42 通过，目标方法执行 |
| SemAlign-Evo | testLeProp | 通过 | 1 | 5 | 125.4 | 100% | 42/42 通过，目标方法执行 |
| SemAlign-Evo | testNotNull | 通过 | 1 | 5 | 70.7 | 100% | 42/42 通过，目标方法执行 |

候选数由日志中的 `test update testcase` 计数；模型响应数由 `----Assistant` 行计数，包含意图分析、语义计划和修复等调用，但不是 token 数或费用。耗时为运行器记录的每次子进程起止时间，包含 Maven、模型服务、CPU 重排模型加载及执行；单次耗时受机器和服务状态影响。覆盖率来自当前工具结果，是生产**类级别**行覆盖率，不是变更行覆盖率。

四个生成结果的目标测试都保留了与开发者参考相同的相等断言；JUnit XML 确认目标方法实际执行且没有失败。CommitUp 的 testLeProp 额外生成一个组合条件测试，报告中共 43 项。此检查只能说明这些具体断言与本次执行情况，不构成一般语义正确性的证明。两方法在这两个案例的观察通过数均为 2/2，不能据此推断总体成功率差异。

事后检查四次实际检索片段，以及首次候选执行前的模型用户消息，均未发现各案例开发者参考断言的精确文本（忽略空白）。检索库缺少完整来源信息，方法名过滤不能排除相关提交或近重复泄漏。没有运行变异测试，也没有计算变更行覆盖率、token 消耗或费用。

## 结果文件

- [CommitUp / testLeProp](run_logs/rq1_deepseek_pilot_commitup_1_20261123/progress.json)
- [CommitUp / testNotNull](run_logs/rq1_deepseek_pilot_commitup_2_20261123/progress.json)
- [SemAlign-Evo / testLeProp](run_logs/rq1_deepseek_pilot_semalign_1_20261123/progress.json)
- [SemAlign-Evo / testNotNull](run_logs/rq1_deepseek_pilot_semalign_2_20261123/progress.json)

每个目录包含 `manifest.json`、`progress.json`、`attempts/` 下的 `process.log`、模型交互日志与结果，以及成功时保存的 Surefire XML/TXT。`progress.json` 指向实际结果并记录其哈希。

## 执行方式

在 `CommitUp/` 中先准备独立检出 `/tmp/commitup-rq1-20261123/dddlib`；设置 `JAVA_REPO_PATH=/tmp/commitup-rq1-20261123`、`COMMITUP_RAG_DATABASE=/tmp/semalign-heldout/database-v2.json`、`JAVA_HOME=/usr/lib/jvm/java-17-openjdk-amd64`、`PATH=/tmp/commitup-maven-bin:$PATH`、`RERANKER_DEVICE=cpu`、`LLM_INFERENCE_BASE_URL=https://api.deepseek.com` 及网关密钥环境变量。分别对 `method` 为 `commitup`、`semalign`，`index` 为 1、2 执行：

```sh
uv run python experiments/resumable_benchmark.py --run-dir "run_logs/rq1_deepseek_pilot_${method}_${index}_20261123" --method "$method" --model deepseek-flash --start-index "$index" --end-index "$((index+1))" --temperature 0
```

实际使用的临时 Maven 包装器会选择 Java 8、裁剪无关模块并适配 JPA 依赖；环境与原始项目并非完全一致。未运行其余 246 个案例。
