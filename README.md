# CommitUp

CommitUp, an LLM-based test suite evolution tool for Java projects.

## Table of Contents
- [Installation and Setup](#installation-and-setup)
- [Project Structure](#project-structure)
- [Usage](#usage)
- [Example](#example)
- [Notes](#notes)
- [Contributing](#contributing)

## Installation and Setup

### Prerequisites
- Python `3.11+`
- Java `1.8`
- Java `15+` is required for call graph generation (`java-callgraph-1.0-SNAPSHOT-jar-with-dependencies.jar`)
- Maven `3.2.5+`
- Git
- `uv`

Optional (model backend):
- `qwen7b`: local vLLM (`http://localhost:8000/v1`)
- `qwen7b-ollama`: local Ollama + `qwen2.5-coder:latest`

### Install dependencies
```bash
uv python install 3.11
uv sync
```

### Clone benchmark repositories
```bash
mkdir -p exp_repos
bash exp_repos/clone_repos.sh
```

### Prepare reranker model
Place a local `bge-reranker-v2-gemma` model directory, for example:
```text
<repo_root>/models/bge-reranker-v2-gemma
```

### Configure environment
```bash
cp .env.template .env
```

Recommended `.env` (absolute paths):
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

## Project Structure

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

## Usage

Supported models:
- `deepseek-chat`
- `gpt-4o`
- `qwen7b`
- `qwen7b-ollama`

Run one sample:
```bash
uv run -m main --model deepseek-chat --start-index 0 --end-index 1 --temperature 0
```

Run full benchmark:
```bash
uv run -m main --model deepseek-chat --start-index 0 --end-index 248 --temperature 0
```

## Example

Use OpenAI-compatible backend:
```bash
uv run -m main --model gpt-4o --start-index 0 --end-index 248 --temperature 0
```

Use local vLLM:
```bash
vllm serve Qwen/Qwen2.5-Coder-7B-Instruct --port 8000
uv run -m main --model qwen7b --start-index 0 --end-index 248 --temperature 0
```

Output files:
```text
run_logs/benchmark__<uuid>/<case_index>__<instance_id>/result.json
```

## Notes

1. The run process executes `git reset --hard` and `git checkout -f <commit>` inside `exp_repos`.
2. Do not keep uncommitted work in repositories under `exp_repos`.
3. Use absolute paths for `JAVA_REPO_PATH`, `DATASET_PATH`, and `RERANKER_PATH`.
4. Always run one sample first before full benchmark.
5. Full runs are long; chunked execution is recommended.
