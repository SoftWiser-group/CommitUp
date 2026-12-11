# DeepSeek Flash：CommitUp 与 SemAlign-Evo 配对运行

2026-11-24，在证据重试反馈优化后，预先选择 dddlib 提交 `32f7a3d1d6d33c31e154fe893ab8ea3b73b32389` 的三个案例：2 `testNotNull`、3 `testContainsText` 和 102 `testIsBlank`。每个案例顺序运行 CommitUp、SemAlign-Evo，各一次。二者使用相同代码版本、`deepseek-flash`、非思考模式、temperature 0、独立项目检出、CPU 重排、过滤检索库和 Java/Maven 适配；SemAlign-Evo 额外启用语义计划、断言保护和相关 API 源码上下文。六组 manifest 中代码指纹、数据集和检索库指纹一致。模型服务本身未固定版本；运行顺序也可能影响耗时。

| 案例 | 方法 | 工具状态 | 实际执行候选 | 模型响应 | 计划重试 | 耗时（秒） | 类级行覆盖率 |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| 2 testNotNull | CommitUp | 通过 | 1 | 3 | — | 63.9 | 100% |
| 2 testNotNull | SemAlign-Evo | 通过 | 1 | 5 | 1 | 71.8 | 100% |
| 3 testContainsText | CommitUp | 通过 | 2 | 6 | — | 130.7 | 100% |
| 3 testContainsText | SemAlign-Evo | 通过 | 1 | 5 | 1 | 128.6 | 100% |
| 102 testIsBlank | CommitUp | 通过 | 1 | 3 | — | 65.6 | 100% |
| 102 testIsBlank | SemAlign-Evo | 通过 | 1 | 5 | 1 | 73.4 | 100% |

候选数计 `test update testcase`，模型响应数计 `----Assistant`，计划重试计 `Invalid plan:`；耗时包含模型、CPU 重排、Maven 等。覆盖率为生产**类级**行覆盖率，不是变更行覆盖率。工具通过不等于语义完全正确。本轮结果目录没有保存每次最终 Surefire XML，因此不另行声称额外生成的方法已被独立 XML 报告确认。

两个方法在 3/3 个案例上获得工具通过；不能由每例一次的结果推断总体通过率。案例 2 两组生成相同的单条件相等断言。案例 3 两组均生成原单条件断言；CommitUp 候选还包含一个组合条件测试方法，首个候选失败后第二个通过；SemAlign-Evo 首个执行候选通过，但额外经过一次计划重试。案例 102 两组都保留原测试的 OR 条件断言；CommitUp 候选还包含一个链式组合条件测试方法。两组生成内容不同，因此不能把候选次数差异归因于语义对齐，也不能仅比较耗时或模型响应数判断质量。

按方法名过滤检索库并不能排除语义近重复及同提交泄漏；案例属于同一项目、同一提交，选择依据此前观察，不能代表整个基准。未运行变异测试或收集 token、费用。每个运行目录中的 `manifest.json`、`progress.json` 和 `attempts/` 保存配置、过程与结果，可以通过原运行命令恢复未完成的案例。

- [案例 2 CommitUp](run_logs/rq1_deepseek_pair_20261124_2_commitup/progress.json) / [SemAlign-Evo](run_logs/rq1_deepseek_pair_20261124_2_semalign/progress.json)
- [案例 3 CommitUp](run_logs/rq1_deepseek_pair_20261124_3_commitup/progress.json) / [SemAlign-Evo](run_logs/rq1_deepseek_pair_20261124_3_semalign/progress.json)
- [案例 102 CommitUp](run_logs/rq1_deepseek_pair_20261124_102_commitup/progress.json) / [SemAlign-Evo](run_logs/rq1_deepseek_pair_20261124_102_semalign/progress.json)

执行入口：`uv run python experiments/resumable_benchmark.py --run-dir <run_dir> --method <commitup|semalign> --model deepseek-flash --start-index <index> --end-index <index+1> --temperature 0`。设置 `JAVA_REPO_PATH=/tmp/commitup-rq1-hard-20261124`、`COMMITUP_RAG_DATABASE=/tmp/semalign-heldout/database-v2.json`、`RERANKER_DEVICE=cpu`、`JAVA_HOME=/usr/lib/jvm/java-17-openjdk-amd64`、`PATH=/tmp/commitup-maven-bin:$PATH`、DeepSeek API 地址及密钥环境变量。实际 Maven 包装器使用 Java 8、裁剪无关模块并适配 JPA 依赖。
