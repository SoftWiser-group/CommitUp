# 四方法试验记录：初步结果与检索污染审计

本记录不是完整方法比较。选择 CommitUp 基准中的案例 1、2：分别为 `testLeProp`、`testNotNull`，均来自 dddlib 同一提交。结果仅供检查流程和提出研究假设，不能推断总体成功率。

| 方法 | 案例 1 | 案例 2 | 限制 |
| --- | --- | --- | --- |
| LLM-Standalone，Qwen3 8B | 编译失败，候选沿用旧 `getQueryCriterions()` | 编译失败，候选沿用旧 `getQueryCriterions()` | 单次生成，无反馈；与其他方法的输入及调用次数不同是方法设计的一部分 |
| CommitUp，Qwen3 8B | 有运行记录；见下方污染说明 | 有运行记录；见下方污染说明 | 历史日志中检索样例包含目标参考断言 |
| SemAlign-Evo 原型，Qwen3 8B | 有运行记录；见下方污染说明 | 有运行记录；见下方污染说明 | 继承同一个检索环节，不能用这些记录支持泛化优越性 |
| REACCEPT 本地适配版 | 编译失败 | 编译失败 | 使用本地嵌入重建过滤索引并运行上游更新器；并非原 OpenAI 嵌入配置，详情见下文 |

LLM-Standalone 的提示只包含旧生产方法、新生产方法、旧测试和任务说明；开发者新测试仅用于验证阶段定位并替换测试，未输入模型。它使用独立 dddlib 克隆和此前的临时 Maven 适配。输出：[案例 1](run_logs/standalone__e3bca779-6e5a-4652-8375-bb4c696029db/1__1_dddlib_32f7a/result.json)、[案例 2](run_logs/standalone__1bd9010a-a23d-42fd-b791-1862d62c2b47/2__2_dddlib_32f7a/result.json)。`class_line_coverage` 在编译失败时为初始化值，不应解释为实际测量覆盖率。

## 检索污染发现

在 [SemAlign-Evo 案例 1 日志](run_logs/benchmark__fba2f60f-7c07-4877-997c-692d3c9c46cb/1__1_dddlib_32f7a/tse.log) 的 `Find Similar Co-evolution Pair` 中，检索到的测试 diff 的删除行包含目标案例开发者新测试中的完整断言：

```java
assertEquals(new LePropCriterion("id", "name"),
             instance.leProp("id", "name").getQueryCriterion());
```

该检索 diff 被放入测试生成提示，因此模型有机会看到目标参考断言。忽略空白对已保存日志进行简单文本核对，案例 2 和 3 的选中检索样例也包含各自目标参考断言；这只是针对这些日志的检查，不是对整个数据库无污染的证明。此前案例 1 的成功不能作为独立泛化或语义对齐因果收益的可靠证据。

REACCEPT 上游仓库 commit `a09be59374bb1e1f3453ea35b2146eefbff726f5` 的 `update/output/gpt-4-turbo-2024-04-09/log/dddlib-32f7a3d1d6d33c31e154fe893ab8ea3b73b32389-2.txt` 中，同样的检索测试 diff 含有该参考断言。该文件是上游历史日志，不是本次 Qwen3 运行结果；不可直接将其数值与本机结果作公平比较。

后续实验应固定检索库，按项目、提交或演化链建立严格隔离，并审计目标测试及近重复样例；只有检索策略和排除规则事先确定并同时用于可比较的方法时，结果才有解释力。当前库仅包含 diff 文本，缺少可直接使用的项目、提交等溯源字段，需先恢复或重新构建来源信息。排除过程使用的参考信息不得输入生成模型。

## 扩大排除后的案例 1 配对试验

本轮用 [prepare_heldout_rag.py](experiments/prepare_heldout_rag.py) 提取基准中 dddlib 目标提交全部 24 个案例的旧生产和旧测试方法名，在检索库中排除包含这些方法名的记录：从 4,676 条排除 281 条，剩余 4,395 条。两组使用同一数据，SHA-256 为 `e881e4e68453c9753da053fced27cabdf9f1fbbb63554393e66e554e15064bf2`。该规则不依赖开发者新测试生成筛选条件；事后文本检查确认两组检索结果未出现目标参考断言。由于库缺少出处，方法名规则不能保证排除全部同提交、相关演化或语义近重复。

| 方法 | 执行状态 | 候选次数 | 结果检查 |
| --- | --- | --- | --- |
| LLM-Standalone | 编译失败 | 1 | 仍使用旧接口 `getQueryCriterions()` |
| CommitUp | 返回状态 3 | 2 | 生成方法只有调用、没有断言；工具通过不代表测试意图保留 |
| SemAlign-Evo 原型 | 返回状态 0（编译失败） | 6 | 保存的候选保留旧断言，但仍引用不存在的旧接口 |
| REACCEPT 本地适配版 | 编译失败 | 8（前 6 次也均失败） | 使用 MiniLM 重建索引，未使用原 OpenAI 嵌入及其预建索引；保留上游更新循环的 8 次上限 |

此试验不支持 SemAlign-Evo 在案例 1 上比 CommitUp 更易编译或更可靠。它没有像基线那样返回无断言的成功测试，但也未得到可编译的正确测试，不能把断言保留视为任务成功。以上仅为单次观察。

[CommitUp 结果](run_logs/benchmark__422bf80d-39af-4fc2-8cea-5bf9279ca5e2/1__1_dddlib_32f7a/result.json)、[日志](run_logs/benchmark__422bf80d-39af-4fc2-8cea-5bf9279ca5e2/1__1_dddlib_32f7a/tse.log)、[SemAlign-Evo 结果](run_logs/benchmark__abb2172e-d140-439e-8ee1-cb76bf1584a9/1__1_dddlib_32f7a/result.json)、[日志](run_logs/benchmark__abb2172e-d140-439e-8ee1-cb76bf1584a9/1__1_dddlib_32f7a/tse.log)、[过滤清单](run_logs/benchmark__abb2172e-d140-439e-8ee1-cb76bf1584a9/1__1_dddlib_32f7a/rag-manifest.json)。

### REACCEPT 本地适配

使用上游 `a09be59374bb1e1f3453ea35b2146eefbff726f5` 的 `Updater` 循环和提示模板，替换模型为 Ollama Qwen3、检索为本地 `sentence-transformers/all-MiniLM-L6-v2` 的余弦相似度、验证为相同的 CommitUp Maven 环境适配。检索库使用上述相同过滤数据，选中样例未含目标参考断言；这一精确文本检查不能排除所有泄漏。该结果是**本地适配版**，不是上游 GPT/OpenAI 嵌入配置的复现。

案例 1 的八次候选均编译失败，保存的最佳候选仍调用旧接口 `getQueryCriterions()`。原上游实现最多八次，而本地 CommitUp 最多六次；前六次也均失败，所以不同上限不会改变该案例截至第六次的失败事实。开发者参考测试由上游更新器用于记录和结果对照，没有输入模型提示。

[REACCEPT 本地适配结果](run_logs/reaccept-local__b1ddef92-0dad-4f3b-a833-9482a5fceddc/1__1_dddlib_32f7a/result.json)、[模型交互及验证日志](run_logs/reaccept-local__b1ddef92-0dad-4f3b-a833-9482a5fceddc/1__1_dddlib_32f7a/tse.log)、[嵌入索引清单](run_logs/reaccept-local__b1ddef92-0dad-4f3b-a833-9482a5fceddc/1__1_dddlib_32f7a/embedding-manifest.json)。索引生成脚本为 [prepare_local_embeddings.py](experiments/prepare_local_embeddings.py)，运行适配入口为 [reaccept_local_pilot.py](experiments/reaccept_local_pilot.py)。

## 相同过滤库下的案例 2：testNotNull

本轮对案例 2 补充 REACCEPT 本地适配、CommitUp 和 SemAlign-Evo；LLM-Standalone 使用先前的单次运行，未使用检索库。其余三组使用与案例 1 相同的 4,395 条过滤库（REACCEPT 用 MiniLM 本地嵌入，CommitUp 系列用原有 BM25 和重排序）。模型为 Qwen3 8B、temperature 0，Maven 使用同一临时适配。下面是结果状态，不是对语义正确性的自动证明：

| 方法 | 结果 | 执行候选数 | 观察 |
| --- | --- | --- | --- |
| LLM-Standalone | 编译失败 | 1 | 保留旧接口 |
| REACCEPT 本地适配 | 编译失败 | 8 | 八次均失败，保存候选仍使用旧接口 |
| CommitUp | 状态 1（测试失败） | 6 | 保存候选中的断言执行失败 |
| SemAlign-Evo | 状态 0（编译失败） | 2 | 另有 4 个候选被结构检查拒绝；保存候选仍使用旧接口，计划阶段有 1 次格式重试 |

检索结果的精确文本检查未发现该案例开发者参考断言；由于数据没有完整溯源，仍不能排除相关或近重复样例。语义对齐本轮未得到可运行且正确的测试，没有体现出成功率提升。0.0 在编译或运行失败时可能只是初始化值，不报告为有效覆盖率。

[LLM-Standalone](run_logs/standalone__1bd9010a-a23d-42fd-b791-1862d62c2b47/2__2_dddlib_32f7a/result.json)、[REACCEPT 适配版](run_logs/reaccept-local__67075839-9a0a-42e4-91cd-461563b590cb/2__2_dddlib_32f7a/result.json)、[CommitUp](run_logs/benchmark__3bf26502-3670-4591-90dc-dba2a21bca4d/2__2_dddlib_32f7a/result.json)、[SemAlign-Evo](run_logs/benchmark__b0a34d62-6eae-4e83-a8b8-8f6644233186/2__2_dddlib_32f7a/result.json)、[SemAlign-Evo 详细日志](run_logs/benchmark__b0a34d62-6eae-4e83-a8b8-8f6644233186/2__2_dddlib_32f7a/tse.log)。

### 编译诊断修复后的单次验证

复查实际 Maven 输出发现，原提取逻辑丢失 `[ERROR] symbol:` 及不带前缀的 `location:` 等行。修改诊断提取后，使用相同过滤库重跑案例 2 的语义对齐原型，日志中已能看到缺失符号及所属类，但 6 个执行候选仍均编译失败，状态为 0，保存候选仍调用旧接口。此修复同时作用于基线与实验组，旧版基线不能作为严格的同版本配对。诊断未直接输入其他方法的既有结果；本次不支持宣称性能提升。

[结果](run_logs/benchmark__1bda95bc-13c8-483f-81f6-4682ae36d027/2__2_dddlib_32f7a/result.json)、[完整交互日志](run_logs/benchmark__1bda95bc-13c8-483f-81f6-4682ae36d027/2__2_dddlib_32f7a/tse.log)。

### 补充公开 API 名称后的探索

在不改变现有阶段顺序的情况下，实验组额外读取新生产类的公开方法名，将与旧测试调用名称相近的候选提供给模型；不读取开发者更新后的测试。名称相近不能证明方法行为等价。案例 2 的提示中出现了 `getQueryCriterion`，但本次仍返回状态 0：两个候选编译失败，另四个被结构检查拒绝。这个单次结果未显示改进，也不能单独证明语义对齐本身的效果。

[结果](run_logs/benchmark__d9e2e226-c936-4334-ad96-4084b6ab35a8/2__2_dddlib_32f7a/result.json)、[完整交互日志](run_logs/benchmark__d9e2e226-c936-4334-ad96-4084b6ab35a8/2__2_dddlib_32f7a/tse.log)。

同样使用修复后的诊断、相同过滤库及模型重跑 CommitUp，第四个候选返回状态 3，保留了 `NotNullCriterion` 的相等断言；该次测试类运行 42 个测试，均通过。与上面的 SemAlign-Evo 单次结果相比，基础方法在本案例成功，而实验组没有成功；不能据此推断总体成功率。REACCEPT 先前结果使用修复前的诊断，不能与这两次作为严格同版本比较。

[CommitUp 结果](run_logs/benchmark__15654130-1cc3-45e1-8700-cdefe03e114c/2__2_dddlib_32f7a/result.json)、[日志](run_logs/benchmark__15654130-1cc3-45e1-8700-cdefe03e114c/2__2_dddlib_32f7a/tse.log)、[Surefire 报告](run_logs/benchmark__15654130-1cc3-45e1-8700-cdefe03e114c/2__2_dddlib_32f7a/surefire-report.txt)。

### REACCEPT 使用更新后验证器的补充运行

案例 2 在修复诊断提取后的同一验证器、同一过滤库和 Qwen3 模型下重新运行 REACCEPT 本地适配版。8 次均编译失败，前 6 次也均失败，保存候选仍引用旧接口。**实际提供给 REACCEPT 的日志只含 `cannot find symbol` 而不含具体符号和位置详情**；即便验证器代码相同，也不能据此假定各方法收到的反馈内容完全一致。REACCEPT 使用的本地 MiniLM 检索、8 次上限以及原有反馈流程仍与 CommitUp 不同，因此该结果是探索性方法比较，不是受控消融。

[结果及全部尝试](run_logs/reaccept-local__3b93e01e-6b3d-403a-a956-3f19a5b20987/2__2_dddlib_32f7a/result.json)、[完整日志](run_logs/reaccept-local__3b93e01e-6b3d-403a-a956-3f19a5b20987/2__2_dddlib_32f7a/tse.log)。

运行目录为 `CommitUp/`，使用独立的 `/tmp/semalign-reaccept-newdiag/dddlib` 检出；执行命令（依赖既有的本地模型、索引和 Maven 配置）：

```sh
JAVA_REPO_PATH=/tmp/semalign-reaccept-newdiag JAVA_HOME=/usr/lib/jvm/java-17-openjdk-amd64 PATH=/tmp/commitup-maven-bin:/usr/lib/jvm/java-17-openjdk-amd64/bin:$PATH PYTHONUNBUFFERED=1 PYTHONPATH=. NO_PROXY=localhost,127.0.0.1 no_proxy=localhost,127.0.0.1 uv run python experiments/reaccept_local_pilot.py --index 2 --database /tmp/semalign-heldout/database-v2.json --vectors /tmp/semalign-heldout/minilm-vectors.npy --embedding-model /tmp/semalign-local-embeddings/all-MiniLM-L6-v2
```

### 提供相关公开方法源码后的探索

在语义对齐组的生成提示中加入名称相关的公开方法声明和方法体（最多四个方法、最多 5,000 字符），来源为旧测试和新生产类，不读取开发者新测试。保持原有阶段顺序。案例 2 实际提示中包含 `notNull` 和 `getQueryCriterion` 源码，第 2 个执行候选通过，保留 `NotNullCriterion("name")` 相等断言，测试类 42 项全部通过。此前相同案例的 CommitUp 在第 4 个执行候选通过，生成的候选与这次相同；提供名称但不提供方法体的语义对齐运行失败。

这是一次探索性观察：方法体上下文和语义对齐同时存在，不能将第 2 次成功归因于其中任一部分；模型调用成本还包括语义计划等环节，候选次数不等于总成本。运行之间存在随机性和执行环境变化，不能由单次结果宣称性能优势。检索库缺少完整来源，按方法名过滤及精确参考断言检查仍无法保证排除近重复。成功只证明本次测试类通过，不能证明行为语义完全正确。

[SemAlign-Evo 结果](run_logs/benchmark__7b39baa8-4822-46fe-9a24-a4b6ca44c523/2__2_dddlib_32f7a/result.json)、[交互日志](run_logs/benchmark__7b39baa8-4822-46fe-9a24-a4b6ca44c523/2__2_dddlib_32f7a/tse.log)、[Surefire 报告](run_logs/benchmark__7b39baa8-4822-46fe-9a24-a4b6ca44c523/2__2_dddlib_32f7a/surefire-report.txt)。

在 `CommitUp/` 目录执行：

```sh
JAVA_REPO_PATH=/tmp/semalign-api-source COMMITUP_RAG_DATABASE=/tmp/semalign-heldout/database-v2.json JAVA_HOME=/usr/lib/jvm/java-17-openjdk-amd64 PATH=/tmp/commitup-maven-bin:$PATH PYTHONUNBUFFERED=1 RERANKER_DEVICE=cpu ./run-local.sh --model qwen3-8b-ollama --start-index 2 --end-index 3 --temperature 0 --semantic-alignment
```

### 案例 2 的重复观察（2026-11-23）

使用与上述改进版本相同的代码、过滤库和模型，再各运行一次，顺序为 SemAlign-Evo、CommitUp；两次分别使用独立检出。表中候选数为日志中送入测试环境的次数，模型响应数为日志中 `----Assistant` 行数，后者包含计划、生成和错误分析，不代表 token 数或时间。

| 方法 | 原运行 | 重复运行 | 模型响应数（原 / 重复） |
| --- | --- | --- | --- |
| SemAlign-Evo（含相关 API 源码） | 第 2 个候选通过，42 个测试通过 | 第 2 个候选通过，42 个测试通过；语义计划曾重试一次 | 8 / 8 |
| CommitUp | 第 4 个候选通过，42 个测试通过 | 6 个候选后状态 1（测试失败） | 12 / 20 |

这一案例中实验组两次均通过、对照组一次通过一次失败，构成值得继续研究的观察，并不证明总体优势。两次都使用 temperature 0、未显式固定随机种子，不能视为代表性独立随机样本；语义对齐与额外 API 源码同时存在，无法分离各自贡献。过滤库没有完整来源，仍有泄漏风险。两组成功候选的断言相同；测试通过不证明语义完全正确。

[SemAlign-Evo 重复结果](run_logs/benchmark__bce1d072-653b-48c2-9683-fdb32f32c34b/2__2_dddlib_32f7a/result.json)、[交互日志](run_logs/benchmark__bce1d072-653b-48c2-9683-fdb32f32c34b/2__2_dddlib_32f7a/tse.log)、[测试报告](run_logs/benchmark__bce1d072-653b-48c2-9683-fdb32f32c34b/2__2_dddlib_32f7a/surefire-report.txt)、[CommitUp 重复结果](run_logs/benchmark__ed2112d0-a95e-4481-ac61-960aaf4d4b8c/2__2_dddlib_32f7a/result.json)、[交互日志](run_logs/benchmark__ed2112d0-a95e-4481-ac61-960aaf4d4b8c/2__2_dddlib_32f7a/tse.log)。

命令在 `CommitUp/` 执行：

```sh
JAVA_REPO_PATH=/tmp/semalign-repeat-20261123 COMMITUP_RAG_DATABASE=/tmp/semalign-heldout/database-v2.json JAVA_HOME=/usr/lib/jvm/java-17-openjdk-amd64 PATH=/tmp/commitup-maven-bin:$PATH PYTHONUNBUFFERED=1 RERANKER_DEVICE=cpu ./run-local.sh --model qwen3-8b-ollama --start-index 2 --end-index 3 --temperature 0 --semantic-alignment
JAVA_REPO_PATH=/tmp/commitup-repeat-20261123 COMMITUP_RAG_DATABASE=/tmp/semalign-heldout/database-v2.json JAVA_HOME=/usr/lib/jvm/java-17-openjdk-amd64 PATH=/tmp/commitup-maven-bin:$PATH PYTHONUNBUFFERED=1 RERANKER_DEVICE=cpu ./run-local.sh --model qwen3-8b-ollama --start-index 2 --end-index 3 --temperature 0
```

## DeepSeek 官方 Flash 两案例试验

使用 DeepSeek 官方 `deepseek-flash` 接口（官方当时说明其服务版本为 DeepSeek-V4.1-Flash-1017），关闭思考模式，temperature 0。两组使用同一过滤检索库（SHA-256 `e881e4e68453c9753da053fced27cabdf9f1fbbb63554393e66e554e15064bf2`）、相同验证环境、独立的 dddlib 检出；SemAlign-Evo 同时启用语义计划、断言结构检查及公开 API 源码上下文。此处是每个配置单次运行：

| 案例 | CommitUp | SemAlign-Evo |
| --- | --- | --- |
| 1 `testLeProp` | 第 1 个候选通过；3 次模型响应 | 第 1 个候选通过；4 次模型响应 |
| 2 `testNotNull` | 第 1 个候选通过；3 次模型响应 | 第 1 个候选通过；4 次模型响应 |

每次均保留与开发者参考一致的相等断言，42 个测试全部通过。响应次数统计日志中的 `----Assistant`，不是 token 量或费用；这四次均未统计 token。对所选检索样例做忽略空白的精确断言检查，未发现对应参考断言，但该过滤库缺少来源信息，不能排除近重复或其他泄漏。这两个案例来自同一项目同一提交，不支持总体效果推断；在这两个案例上没有观察到 SemAlign-Evo 相比 CommitUp 的成功率或候选次数优势。

首次 CommitUp 案例 2 运行在测试上下文提取阶段异常，原因是模型注释干扰了方法名识别；修复为从原始旧测试识别方法名后，才启动上表四次试验。首次失败日志保留于 `run_logs/benchmark__96bf2b69-acb9-419e-8191-3aad85d4c5f4/`，未纳入结果表。

[案例 1 CommitUp](run_logs/benchmark__213f2566-1a36-4f17-8f06-208e3c1f941b/1__1_dddlib_32f7a/result.json)、[案例 1 SemAlign-Evo](run_logs/benchmark__159e6976-62e9-4184-aff3-ce2a158c0dfd/1__1_dddlib_32f7a/result.json)、[案例 2 CommitUp](run_logs/benchmark__87339222-1351-42c0-8937-52db9eaa597c/2__2_dddlib_32f7a/result.json)、[案例 2 SemAlign-Evo](run_logs/benchmark__7d9b44d1-58e2-4a06-9f86-0bb1d2347571/2__2_dddlib_32f7a/result.json)。每个结果同目录保存 `tse.log` 和 `surefire-report.txt`。

在 `CommitUp/` 分别设置隔离检出路径 `JAVA_REPO_PATH` 为 `/tmp/commitup-dsflash-pilot` 或 `/tmp/semalign-dsflash-pilot`，设置 `COMMITUP_RAG_DATABASE=/tmp/semalign-heldout/database-v2.json`、`JAVA_HOME=/usr/lib/jvm/java-17-openjdk-amd64`、`PATH=/tmp/commitup-maven-bin:$PATH`、`RERANKER_DEVICE=cpu`、`LLM_INFERENCE_BASE_URL=https://api.deepseek.com` 和网关密钥环境变量，分别运行 `./run-local.sh --model deepseek-flash --start-index 1 --end-index 2 --temperature 0` 和索引 2 到 3；SemAlign-Evo 额外传 `--semantic-alignment`。密钥未写入实验记录。
