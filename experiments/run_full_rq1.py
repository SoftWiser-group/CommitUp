"""Run paired RQ1 cases serially with case checkpoints in a detachable session."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import subprocess
import sys

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from experiments.resumable_benchmark import atomic_json, digest, fingerprint


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-dir', type=Path, required=True)
    parser.add_argument('--repo-root', type=Path, required=True)
    parser.add_argument('--database', type=Path, required=True)
    parser.add_argument('--maven-bin', type=Path, required=True)
    parser.add_argument('--maven-settings', type=Path, required=True)
    parser.add_argument('--case-timeout', type=int, default=1800)
    parser.add_argument('--start-index', type=int, default=0)
    parser.add_argument('--end-index', type=int)
    parser.add_argument('--priority-list', type=Path,
                        help='JSON list of case indices to run first, followed by remaining cases')
    parser.add_argument('--pending-only', action='store_true',
                        help='Leave previously errored or interrupted attempts unchanged and run unvisited cases')
    parser.add_argument('--continue-after-timeout', action='store_true',
                        help='Record a timeout and continue with the next method/case')
    parser.add_argument('--missing-from', type=Path,
                        help='Run only method/case pairs without an intact completed result in this earlier batch')
    args = parser.parse_args()
    args.run_dir, args.repo_root, args.database = (x.resolve() for x in (args.run_dir, args.repo_root, args.database))
    args.maven_bin, args.maven_settings = args.maven_bin.resolve(), args.maven_settings.resolve()
    if args.case_timeout <= 0:
        parser.error('case timeout must be positive')
    dataset = ROOT / 'data/benchmark.json'
    cases = json.loads(dataset.read_text(encoding='utf-8'))
    end_index = len(cases) if args.end_index is None else args.end_index
    if not 0 <= args.start_index < end_index <= len(cases):
        parser.error('invalid case index range')
    priority = []
    if args.priority_list:
        priority = json.loads(args.priority_list.read_text(encoding='utf-8'))
        if (not isinstance(priority, list) or any(type(i) is not int or not args.start_index <= i < end_index for i in priority)
                or len(priority) != len(set(priority))):
            parser.error('priority list must contain unique integer case indices in the selected range')
    missing = sorted({c['repo'] for c in cases[args.start_index:end_index] if not (args.repo_root / c['repo'] / '.git').exists()})
    if missing:
        parser.error('missing Git checkouts: ' + ', '.join(missing))
    env = os.environ.copy()
    java8_home = Path(env.get('COMMITUP_JAVA8_HOME', '/mnt/data1/ljh/.sdkman/candidates/java/8.0.472-sem')).resolve()
    java17_home = Path(env.get('COMMITUP_JAVA17_HOME', '/usr/lib/jvm/java-17-openjdk-amd64')).resolve()
    if not (java8_home / 'bin/java').is_file() or not (java17_home / 'bin/java').is_file():
        parser.error('Java 8 or Java 17 executable is missing')
    env['LLM_INFERENCE_API_KEY'] = env.get('LLM_INFERENCE_API_KEY') or dotenv_values(ROOT / '.env').get('DEEPSEEK_API_KEY', '')
    if not env['LLM_INFERENCE_API_KEY']:
        parser.error('DeepSeek API key is not configured')
    env.update({'LLM_INFERENCE_BASE_URL': 'https://api.deepseek.com', 'JAVA_REPO_PATH': str(args.repo_root),
                'DATASET_PATH': str(dataset), 'COMMITUP_RAG_DATABASE': str(args.database),
                'JAVA_HOME': str(java17_home), 'COMMITUP_JAVA8_HOME': str(java8_home), 'RERANKER_DEVICE': 'cpu',
                'PATH': str(args.maven_bin) + ':' + env.get('PATH', '')})
    config = {'dataset_sha256': digest(dataset), 'database_sha256': digest(args.database),
              'code_sha256': fingerprint(), 'dataset': str(dataset), 'database': str(args.database),
              'repo_root': str(args.repo_root), 'model': 'deepseek-flash', 'temperature': 0,
              'cases': len(cases), 'start_index': args.start_index, 'end_index': end_index,
              'methods': ['commitup', 'semalign'], 'case_timeout': args.case_timeout,
              'maven_bin': str(args.maven_bin), 'maven_wrapper_sha256': digest(args.maven_bin / 'mvn'),
              'maven_settings': str(args.maven_settings), 'maven_settings_sha256': digest(args.maven_settings),
              'java8_home': str(java8_home), 'java17_home': str(java17_home)}
    config['candidate_timeout_seconds'] = int(env.get('COMMITUP_CANDIDATE_TIMEOUT', '120'))
    if config['candidate_timeout_seconds'] <= 0:
        parser.error('COMMITUP_CANDIDATE_TIMEOUT must be positive')
    if args.priority_list:
        config['priority_indices'] = priority
    missing_pairs = None
    if args.missing_from:
        previous = args.missing_from.resolve()
        old_manifest = json.loads((previous / 'full_manifest.json').read_text(encoding='utf-8'))
        if old_manifest['dataset_sha256'] != config['dataset_sha256'] or old_manifest['database_sha256'] != config['database_sha256']:
            raise SystemExit('Earlier batch has different dataset or retrieval database.')
        missing_pairs = []
        previous_pairs = old_manifest.get('selected_pairs')
        candidates = previous_pairs if previous_pairs is not None else [
            [index, method] for index in range(args.start_index, end_index)
            for method in ('commitup', 'semalign')]
        for index, method in candidates:
            if args.start_index <= index < end_index:
                old_dir = previous / method / f'{index:04d}'
                progress = old_dir / 'progress.json'
                entry = json.loads(progress.read_text(encoding='utf-8')).get('cases', {}).get(str(index), {}) if progress.exists() else {}
                result = old_dir / entry.get('result', '')
                valid = (entry.get('status') == 'completed' and result.is_file()
                         and digest(result) == entry.get('result_sha256'))
                if not valid:
                    missing_pairs.append([index, method])
        config['missing_from'] = str(previous)
        config['previous_manifest_sha256'] = digest(previous / 'full_manifest.json')
        config['selected_pairs'] = missing_pairs
    args.run_dir.mkdir(parents=True, exist_ok=True)
    lock = (args.run_dir / '.driver.lock').open('a+')
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise SystemExit('Full-run driver is already running.')
    repo_lock = (args.repo_root / '.commitup-experiment.lock').open('a+')
    try:
        fcntl.flock(repo_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise SystemExit('These subject checkouts are in use by another experiment.')
    manifest = args.run_dir / 'full_manifest.json'
    if manifest.exists() and json.loads(manifest.read_text(encoding='utf-8')) != config:
        raise SystemExit('Full-run input or code fingerprint changed; use a new run directory.')
    if not manifest.exists():
        atomic_json(manifest, config)
    errors = 0
    order = priority + [i for i in range(args.start_index, end_index) if i not in set(priority)]
    for index in order:
        for method in ('commitup', 'semalign'):
            if missing_pairs is not None and [index, method] not in missing_pairs:
                continue
            if (fingerprint() != config['code_sha256'] or digest(args.database) != config['database_sha256']
                    or digest(dataset) != config['dataset_sha256']
                    or digest(args.maven_bin / 'mvn') != config['maven_wrapper_sha256']
                    or digest(args.maven_settings) != config['maven_settings_sha256']):
                raise SystemExit('Input or code changed during the run; stopped before the next case.')
            run_dir = args.run_dir / method / f'{index:04d}'
            progress = run_dir / 'progress.json'
            if args.pending_only and progress.exists():
                entry = json.loads(progress.read_text(encoding='utf-8'))['cases'].get(str(index), {})
                if entry.get('status') in {'error', 'interrupted'}:
                    errors += 1
                    print(f'SKIP case={index} method={method} status={entry["status"]}; retained for later inspection', flush=True)
                    continue
            cmd = [sys.executable, 'experiments/resumable_benchmark.py', '--run-dir', str(run_dir),
                   '--method', method, '--model', 'deepseek-flash', '--start-index', str(index),
                   '--end-index', str(index + 1), '--temperature', '0']
            print(f'START case={index} method={method}', flush=True)
            proc = subprocess.Popen(cmd, cwd=ROOT, env=env)
            try:
                returncode = proc.wait(timeout=args.case_timeout)
            except subprocess.TimeoutExpired:
                print(f'TIMEOUT case={index} method={method}; interrupting the case', flush=True)
                proc.terminate()
                try:
                    proc.wait(timeout=30)
                except subprocess.TimeoutExpired:
                    raise SystemExit('Timed-out case did not terminate; inspect worker before resuming.')
                errors += 1
                if args.continue_after_timeout:
                    print(f'CONTINUE after timeout case={index} method={method}', flush=True)
                    continue
                raise SystemExit('Case timed out; inspect before resuming.')
            print(f'END case={index} method={method} exit={returncode}', flush=True)
            if returncode:
                errors += 1
                progress = run_dir / 'progress.json'
                if progress.exists():
                    entry = json.loads(progress.read_text(encoding='utf-8'))['cases'].get(str(index), {})
                    if entry.get('attempts'):
                        log = run_dir / entry['attempts'][-1]['directory'] / 'process.log'
                        if log.exists():
                            text = log.read_text(encoding='utf-8', errors='replace').lower()
                            if any(word in text for word in ('authenticationerror', 'insufficient balance', 'insufficient_balance', 'invalid api key', 'permissiondeniederror')):
                                raise SystemExit('API authentication, permission, or balance error; stopped for inspection.')
    print(f'All cases visited; {errors} case runs ended without a valid result. '
          'Inspect progress files for details.', flush=True)
    if errors:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
