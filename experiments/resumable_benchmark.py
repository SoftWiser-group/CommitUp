"""Run CommitUp or SemAlign-Evo with case-level checkpoints on Unix."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from data.load_data import load_data


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fingerprint():
    paths = [ROOT / 'main.py', ROOT / 'components.py', ROOT / 'uv.lock', ROOT / 'run-local.sh']
    paths += sorted(p for p in (ROOT / 'core').rglob('*') if p.is_file() and p.suffix in {'.py', '.toml', '.yaml', '.yml'})
    h = hashlib.sha256()
    for p in paths:
        h.update(str(p.relative_to(ROOT)).encode() + b'\0' + p.read_bytes() + b'\0')
    return h.hexdigest()


def atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix='.tmp-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as out:
            json.dump(value, out, ensure_ascii=False, indent=2)
            out.flush()
            os.fsync(out.fileno())
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def alive(pid):
    if not pid:
        return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-dir', required=True, type=Path)
    parser.add_argument('--method', required=True, choices=['commitup', 'semalign'])
    parser.add_argument('--model', default='qwen3-8b-ollama')
    parser.add_argument('--temperature', type=float, default=0)
    parser.add_argument('--start-index', required=True, type=int)
    parser.add_argument('--end-index', required=True, type=int)
    args = parser.parse_args()
    cases = load_data()
    if not 0 <= args.start_index < args.end_index <= len(cases):
        parser.error('invalid case index range')
    repo_root = os.getenv('JAVA_REPO_PATH')
    database = os.getenv('COMMITUP_RAG_DATABASE')
    dataset = os.getenv('DATASET_PATH')
    if not repo_root or not database or not dataset:
        parser.error('JAVA_REPO_PATH, DATASET_PATH and COMMITUP_RAG_DATABASE must be set')
    repo_root, database = Path(repo_root).resolve(), Path(database).resolve()
    missing = sorted({c['repo'] for c in cases[args.start_index:args.end_index] if not (repo_root / c['repo'] / '.git').exists()})
    if missing:
        parser.error('missing Git checkouts: ' + ', '.join(missing))
    config = {'version': 1, 'method': args.method, 'model': args.model, 'temperature': args.temperature,
              'start_index': args.start_index, 'end_index': args.end_index,
              'case_ids': [c['instance_id'] for c in cases[args.start_index:args.end_index]],
              'dataset_sha256': digest(Path(dataset).resolve()),
              'database_sha256': digest(database), 'database_path': str(database),
              'repo_root': str(repo_root), 'code_sha256': fingerprint()}
    if args.model in {'deepseek-v4.1-flash-1017', 'deepseek-flash'}:
        from urllib.parse import urlsplit
        endpoint = os.environ.get('LLM_INFERENCE_BASE_URL', '').strip()
        parsed = urlsplit(endpoint)
        if parsed.scheme not in {'http', 'https'} or not parsed.netloc or parsed.username or parsed.password or parsed.query or parsed.fragment:
            parser.error('set LLM_INFERENCE_BASE_URL to an HTTP(S) URL without credentials or query')
        if not os.environ.get('LLM_INFERENCE_API_KEY', '').strip():
            parser.error('set LLM_INFERENCE_API_KEY')
        config['inference_base_url'] = endpoint
    run_dir = args.run_dir.resolve()
    run_dir.mkdir(parents=True, exist_ok=True)
    with (run_dir / '.lock').open('a+') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit('This run directory is already in use.')
        manifest_path = run_dir / 'manifest.json'
        if manifest_path.exists():
            if json.loads(manifest_path.read_text(encoding='utf-8')) != config:
                raise SystemExit('Run configuration or input fingerprint differs; use a new run directory.')
        else:
            atomic_json(manifest_path, config)
        state_path = run_dir / 'progress.json'
        state = json.loads(state_path.read_text(encoding='utf-8')) if state_path.exists() else {'cases': {}}
        for index in range(args.start_index, args.end_index):
            key = str(index)
            item = state['cases'].setdefault(key, {'case_id': cases[index]['instance_id'], 'attempts': []})
            if item.get('status') == 'completed':
                result = run_dir / item['result']
                if result.is_file() and digest(result) == item.get('result_sha256'):
                    print(f'{index}: already completed', flush=True)
                    continue
                raise SystemExit(f'{index}: completed result is missing or changed; inspect manually.')
            if item.get('status') == 'running' and alive(item.get('pid')):
                raise SystemExit(f"{index}: previous worker PID {item['pid']} is still alive; inspect before resuming.")
            number = len(item['attempts']) + 1
            attempt_dir = run_dir / 'attempts' / f'{index:04d}' / f'{number:03d}'
            attempt_dir.mkdir(parents=True, exist_ok=False)
            cmd = [str(ROOT / 'run-local.sh'), '--model', args.model, '--temperature', str(args.temperature),
                   '--start-index', str(index), '--end-index', str(index + 1), '--output-dir', str(attempt_dir / 'output')]
            if args.method == 'semalign':
                cmd.append('--semantic-alignment')
            print(f'{index}: attempt {number}', flush=True)
            with (attempt_dir / 'process.log').open('w', encoding='utf-8') as output:
                proc = subprocess.Popen(cmd, cwd=ROOT, stdout=output, stderr=subprocess.STDOUT, start_new_session=True)
                item.update(status='running', pid=proc.pid)
                item['attempts'].append({'number': number, 'directory': str(attempt_dir.relative_to(run_dir)), 'started_at': time.time()})
                atomic_json(state_path, state)
                try:
                    code = proc.wait()
                except KeyboardInterrupt:
                    os.killpg(proc.pid, signal.SIGTERM)
                    proc.wait()
                    item.update(status='interrupted', pid=None)
                    atomic_json(state_path, state)
                    raise
            result = attempt_dir / 'output' / f"{index}__{cases[index]['instance_id']}" / 'result.json'
            item['attempts'][-1].update(exit_code=code, finished_at=time.time())
            item['pid'] = None
            if code == 0 and result.is_file():
                try:
                    data = json.loads(result.read_text(encoding='utf-8'))
                    valid = data.get('instance_id') == cases[index]['instance_id'] and 'state' in data.get('generate_info', {})
                except (ValueError, OSError):
                    valid = False
                if valid:
                    item.update(status='completed', result=str(result.relative_to(run_dir)), result_sha256=digest(result))
                else:
                    item['status'] = 'error'
            else:
                item['status'] = 'error'
            atomic_json(state_path, state)
        print(f'Progress: {state_path}', flush=True)
        if any(x.get('status') != 'completed' for x in state['cases'].values()):
            raise SystemExit(1)


if __name__ == '__main__':
    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))
    main()
