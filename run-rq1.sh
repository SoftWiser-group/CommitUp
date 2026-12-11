#!/usr/bin/env bash
# Run or resume both methods on the same benchmark cases.
set -euo pipefail
root_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$root_dir"
repo_root="${COMMITUP_SUBJECTS_DIR:-/mnt/data1/ljh/commitup-rq1-subjects}"
rag_database="${COMMITUP_GLOBAL_RAG:-$root_dir/run_logs/global_heldout_20261124/database.json}"
run_dir="${COMMITUP_RUN_DIR:-$root_dir/run_logs/rq1_paired}"
java8_dir="${COMMITUP_JAVA8_HOME:-/mnt/data1/ljh/.sdkman/candidates/java/8.0.472-sem}"
if ! command -v uv >/dev/null || ! command -v git >/dev/null || [[ ! -x /usr/bin/mvn ]] || [[ ! -x "$java8_dir/bin/java" ]]; then
  printf '%s\n' 'Missing uv, git, /usr/bin/mvn, or Java 8. Set COMMITUP_JAVA8_HOME if needed.' >&2
  exit 1
fi
if [[ ! -d "$repo_root" ]]; then
  printf 'Subject checkout directory not found: %s\nSet COMMITUP_SUBJECTS_DIR to a disposable benchmark checkout directory.\n' "$repo_root" >&2
  exit 1
fi
if [[ ! -f "$rag_database" ]]; then
  uv run python experiments/prepare_global_heldout_rag.py --output "$rag_database"
fi
export COMMITUP_JAVA8_HOME="$java8_dir"
exec uv run python experiments/run_full_rq1.py \
  --run-dir "$run_dir" --repo-root "$repo_root" --database "$rag_database" \
  --maven-bin "$root_dir/experiments/maven/bin" --maven-settings "$root_dir/experiments/maven/settings.xml" "$@"
