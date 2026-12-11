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

### One-command paired RQ1 on this workspace

From `CommitUp/`, run both CommitUp and SemAlign-Evo sequentially on all 248
benchmark cases using the official DeepSeek Flash API:

```sh
./run-rq1.sh
```

This is a paid, long-running experiment (up to 496 case runs). The script uses
the `DEEPSEEK_API_KEY` already stored in `.env`, or an existing
`LLM_INFERENCE_API_KEY` environment variable. It uses disposable subject
checkouts under `/mnt/data1/ljh/commitup-rq1-subjects`; they are forcibly reset
by the benchmark. The workspace Maven wrapper and settings use
Java 8 for Maven and the local mirror settings; the Java 17 environment is used
for the call graph. Override paths with `COMMITUP_SUBJECTS_DIR`,
`COMMITUP_JAVA8_HOME`, `COMMITUP_JAVA17_HOME`, `COMMITUP_GLOBAL_RAG`, or
`COMMITUP_RUN_DIR` if necessary. All required subject Git checkouts must exist.

To exercise just one case in a separate run directory:

```sh
COMMITUP_RUN_DIR=run_logs/rq1_example ./run-rq1.sh --start-index 0 --end-index 1
```

Use the same command and run directory to resume. A finished result is skipped
only if its checksum matches; interrupted or orchestration-error attempts are
retried. The run directory's manifest pins the dataset, retrieval database,
code, Maven wrapper and settings, Java paths, and case range. It refuses to
resume with different configuration. One driver at a time can use a given
subject checkout root. Do not run the older direct benchmark commands against
those checkouts concurrently, as they do not acquire that driver lock.

To continue with cases that have not run yet while retaining previous errors
and timeouts for later inspection, use:

```sh
./run-rq1.sh --pending-only --continue-after-timeout
```

This leaves existing `error` and `interrupted` entries unchanged, and proceeds
after a case timeout once the worker has stopped. It does not retry those
entries or mark the full benchmark complete. Authentication and balance errors
still stop the driver. Running without `--pending-only` later retries unfinished
cases using the same manifest and preserves their prior attempts.

Monitor the default run with:

```sh
uv run python experiments/summarize_full_rq1.py run_logs/rq1_paired
```

Per-case `progress.json`, result JSON and model logs are in
`run_logs/rq1_paired/<method>/<index>/`. `completed` means a result was saved,
not necessarily that the test passed. Inspect `state_0`/`1`/`2`/`3` separately;
an environment error or interrupted attempt is not a test generation failure.
In runs using the recovery version, state `-2` with
`failure_reason: semantic_plan_invalid` is a SemAlign-Evo method failure: no
valid plan was produced after the permitted retries. Count it in the method's
denominator; do not exclude it as a build failure.
When a benchmark's reference test differs from the checked-out test, the
runner only falls back to a uniquely identified `@Test` method in the target
class with the same signature. The result records `reference_test_match`,
including a mismatch flag and hashes of both method texts. Such cases need
separate interpretation; signature matching does not prove semantic equivalence.
The name-filtered retrieval corpus still may contain related or near-duplicate
examples. Only previously checked projects and commits are known to build;
historical Java builds can need project-specific dependencies. To check one
original test per project without API calls, see `experiments/preflight_projects.py`.
Use `tmux` or `nohup` to keep a long run alive after disconnecting.

Inspect the bundled benchmark without installing dependencies or running models:

```bash
python3 inspect_benchmark.py
python3 inspect_benchmark.py --index 0
```

The local Ollama backend `qwen3-8b-ollama` uses the installed
`qwen3:latest` model and requests non-thinking output. For example:
`./run-local.sh --model qwen3-8b-ollama --start-index 0 --end-index 1`.

The lockfile uses PyTorch 2.7.1 with CUDA 11.8 for the local Pascal GPUs.
Run `uv sync` after changing dependencies. `./run-local.sh` selects Java 17
by default (override `JAVA_HOME` if needed). The reranker falls back to CPU
when the installed PyTorch does not support the GPU; `RERANKER_DEVICE` can
explicitly select a device such as `cpu` or `cuda:0`.

For an experiment, `--no-debug` disables verbose debug output while still saving
the result JSON. Experiment repositories are modified and forcibly reset; use
dedicated disposable clones. The bundled call-graph tool requires Java 15 or newer.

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

Use an OpenAI-compatible `llm-inference` gateway (the gateway must support the
exact model ID; its endpoint and API key are provided by the gateway operator):

```bash
export LLM_INFERENCE_BASE_URL="https://your-gateway.example/v1"
export LLM_INFERENCE_API_KEY="<gateway-key>"
uv run -m main --model deepseek-v4.1-flash-1017 --start-index 1 --end-index 2 --temperature 0
```

For resumable runs pass `--model deepseek-v4.1-flash-1017` to
`experiments/resumable_benchmark.py`. The endpoint URL is recorded in the run
manifest, but the API key is never stored there. The gateway credential is
separate from `DEEPSEEK_API_KEY`; it is not substituted automatically. Verify
the endpoint, authentication and model availability with the operator before
running an experiment.

For the official DeepSeek API, use `LLM_INFERENCE_BASE_URL=https://api.deepseek.com`
and `--model deepseek-flash`; this adapter sends `thinking.type=disabled` so
that the configured temperature applies. The official API model alias can be
updated by its provider; record the model version and date for experiments.

Output files:
```text
run_logs/benchmark__<uuid>/<case_index>__<instance_id>/result.json
```

### Resumable case-level runs

`experiments/resumable_benchmark.py` runs CommitUp or SemAlign-Evo one case at
a time and records a manifest, progress and separate attempt directories. Use
a **dedicated disposable clone** in `JAVA_REPO_PATH`: the benchmark executes
`git reset --hard` and `git checkout -f` inside subject repositories. Do not
point it at a checkout containing work you need to keep. Do not run two
experiments against the same subject checkout concurrently.

For example, after setting `JAVA_REPO_PATH`, `DATASET_PATH`,
`COMMITUP_RAG_DATABASE`, Java and Maven as for a normal run:

```sh
uv run python experiments/resumable_benchmark.py --run-dir run_logs/rq1-commitup --method commitup --model qwen3-8b-ollama --start-index 1 --end-index 3
uv run python experiments/resumable_benchmark.py --run-dir run_logs/rq1-semalign --method semalign --model qwen3-8b-ollama --start-index 1 --end-index 3
```

Reissue the identical command to resume. A completed case is skipped only if
its result still matches the recorded hash. A failed or interrupted case is
rerun as a new attempt; a valid experimental failure (for example, compilation
failure recorded in `result.json`) is a **completed case**, not an orchestration
error. `progress.json` records status and each attempt; `manifest.json` records
configuration and hashes of the dataset, retrieval database and selected code.
`attempts/<case>/<attempt>/process.log` and the nested `output/` retain logs and
results. Changing checked configuration or hashes requires a new run directory.

This is case-level recovery: an interrupted model conversation or candidate
iteration is restarted, not resumed. If the previous worker is still alive,
the runner refuses to restart it; inspect the process before proceeding. A
terminal disconnection can terminate the process: use `tmux` or `nohup` if it
must continue while disconnected. The manifest does not fingerprint the actual
Ollama model weights, reranker weights, Java/Maven installations or all system
dependencies; record and keep these fixed separately. The filtered retrieval
database does not establish freedom from data leakage. The standalone and
REACCEPT pilot scripts do not yet use this runner.

## Notes

1. The run process executes `git reset --hard` and `git checkout -f <commit>` inside `exp_repos`.
2. Do not keep uncommitted work in repositories under `exp_repos`.
3. Use absolute paths for `JAVA_REPO_PATH`, `DATASET_PATH`, and `RERANKER_PATH`.
4. Always run one sample first before full benchmark.
5. Full runs are long; chunked execution is recommended.
