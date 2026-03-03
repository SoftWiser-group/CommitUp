# CommitUp

CommitUp，一个面向 Java 项目的基于 LLM 的测试套件演化工具。

## 目录
- [安装与配置](#安装与配置)
- [项目结构](#项目结构)
- [使用方式](#使用方式)
- [示例](#示例)
- [注意事项](#注意事项)
- [贡献](#贡献)

## 安装与配置

### 前置要求
- Python `3.11+`
- Java `1.8`
- 调用图生成功能（`java-callgraph-1.0-SNAPSHOT-jar-with-dependencies.jar`）需要 Java `15+`
- Maven `3.2.5+`
- Git
- `uv`

可选（取决于模型后端）：
- `qwen7b`：本地 vLLM（`http://localhost:8000/v1`）
- `qwen7b-ollama`：本地 Ollama + `qwen2.5-coder:latest`

### 安装依赖
```bash
uv python install 3.11
uv sync
```

### 克隆基准仓库
```bash
mkdir -p exp_repos
bash exp_repos/clone_repos.sh
```

### 准备 reranker 模型
准备本地 `bge-reranker-v2-gemma` 模型目录，例如：
```text
<repo_root>/models/bge-reranker-v2-gemma
```

### 配置环境
```bash
cp .env.template .env
```

推荐 `.env`（使用绝对路径）：
```env
ROOT_PATH="/absolute/path/to/CommitUp"
JAVA_REPO_PATH="/absolute/path/to/CommitUp/exp_repos"
RERANKER_PATH="/absolute/path/to/CommitUp/models/bge-reranker-v2-gemma"
DATASET_PATH="/absolute/path/to/CommitUp/data/benchmark.json"
DEEPSEEK_API_KEY="your_deepseek_api_key"
OPENAI_API_URL="https://your-openai-compatible-endpoint/v1"
OPENAI_API_KEY="your_openai_api_key"
POM_PATH=""
```

## 项目结构

```text
CommitUp/
│
├── README.md
├── README_EN.md
├── main.py
├── components.py
├── data/
│   ├── benchmark.json
│   └── load_data.py
├── core/
│   ├── agents/
│   ├── env/
│   ├── llms/
│   ├── prompts/
│   └── rag/
├── exp_repos/
│   └── clone_repos.sh
└── run_logs/
```

## 使用方式

支持模型：
- `deepseek-chat`
- `gpt-4o`
- `qwen7b`
- `qwen7b-ollama`

运行单个样本：
```bash
uv run -m main --model deepseek-chat --start-index 0 --end-index 1 --temperature 0
```

运行完整基准：
```bash
uv run -m main --model deepseek-chat --start-index 0 --end-index 248 --temperature 0
```

## 示例

使用 OpenAI 兼容后端：
```bash
uv run -m main --model gpt-4o --start-index 0 --end-index 248 --temperature 0
```

使用本地 vLLM：
```bash
vllm serve Qwen/Qwen2.5-Coder-7B-Instruct --port 8000
uv run -m main --model qwen7b --start-index 0 --end-index 248 --temperature 0
```

输出文件：
```text
run_logs/benchmark__<uuid>/<case_index>__<instance_id>/result.json
```

## 注意事项

1. 运行过程会在 `exp_repos` 内执行 `git reset --hard` 和 `git checkout -f <commit>`。
2. 不要在 `exp_repos` 下仓库保留未提交改动。
3. `JAVA_REPO_PATH`、`DATASET_PATH`、`RERANKER_PATH` 建议使用绝对路径。
4. 建议先跑 1 个样本再跑全量。
5. 全量运行耗时较长，建议分段执行。
