"""Check one benchmark's original test per project without calling an LLM."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import signal
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from experiments.resumable_benchmark import atomic_json, digest, fingerprint

CHILD = '''
import json
from pathlib import Path
from components import set_test_environment
from core.console import get_boxed_console
case=json.loads(Path("data/benchmark.json").read_text())[INDEX]
env=set_test_environment(case,get_boxed_console(debug_mode=False))
env.switch(); env.configure()
state,description,message=env.get_init_test_res()
print("PREFLIGHT_RESULT="+json.dumps({"state": state, "description": description, "message": str(message)[-4000:]}), flush=True)
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo-root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--timeout', type=int, default=240)
    parser.add_argument('--repos', nargs='+', help='Check only these repository names')
    parser.add_argument('--indices', nargs='+', type=int, help='Check these exact dataset case indices')
    args = parser.parse_args()
    root, output = args.repo_root.resolve(), args.output.resolve()
    cases = json.loads((ROOT / 'data/benchmark.json').read_text(encoding='utf-8'))
    first = {}
    for index, case in enumerate(cases):
        first.setdefault(case['repo'], index)
    if args.indices and args.repos:
        parser.error('choose --indices or --repos')
    if args.repos:
        unknown = sorted(set(args.repos) - first.keys())
        if unknown:
            parser.error('unknown repositories: ' + ', '.join(unknown))
        first = {repo: first[repo] for repo in args.repos}
    if args.indices:
        if any(i < 0 or i >= len(cases) for i in args.indices):
            parser.error('case index outside benchmark')
        first = {f'{cases[i]["repo"]}-{i}': i for i in args.indices}
    output.mkdir(parents=True, exist_ok=True)
    lock = (root / '.commitup-experiment.lock').open('a+')
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise SystemExit('These subject checkouts are in use by another experiment.')
    env = os.environ.copy()
    env.update({'JAVA_REPO_PATH': str(root), 'JAVA_HOME': '/usr/lib/jvm/java-17-openjdk-amd64',
                'PATH': str(ROOT / 'experiments/maven/bin') + ':' + env.get('PATH', '')})
    config = {'dataset_sha256': digest(ROOT / 'data/benchmark.json'), 'code_sha256': fingerprint(),
              'maven_wrapper_sha256': digest(ROOT / 'experiments/maven/bin/mvn'),
              'maven_settings_sha256': digest(ROOT / 'experiments/maven/settings.xml'),
              'repo_root': str(root), 'java8_home': env.get('COMMITUP_JAVA8_HOME',
                                                           '/mnt/data1/ljh/.sdkman/candidates/java/8.0.472-sem')}
    manifest = output / 'manifest.json'
    if manifest.exists() and json.loads(manifest.read_text(encoding='utf-8')) != config:
        raise SystemExit('Preflight configuration changed; use a new output directory.')
    if not manifest.exists():
        if (output / 'progress.json').exists():
            raise SystemExit('Preflight has no configuration manifest; use a new output directory.')
        atomic_json(manifest, config)
    state_path = output / 'progress.json'
    state = json.loads(state_path.read_text()) if state_path.exists() else {}
    for key, index in first.items():
        repo = cases[index]['repo']
        if state.get(key, {}).get('status') == 'passed':
            print(f'{key}: already passed', flush=True)
            continue
        print(f'{repo}: checking case {index}', flush=True)
        if not (root / repo / '.git').exists():
            state[key] = {'case_index': index, 'status': 'missing_checkout'}
            atomic_json(state_path, state)
            continue
        log = output / f'{index:04d}_{repo}.log'
        with log.open('w', encoding='utf-8') as out:
            proc = subprocess.Popen([sys.executable, '-u', '-c', CHILD.replace('INDEX', str(index))], cwd=ROOT,
                                    env=env, stdout=out, stderr=subprocess.STDOUT, start_new_session=True)
            try:
                code = proc.wait(timeout=args.timeout)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGTERM)
                proc.wait()
                state[key] = {'case_index': index, 'status': 'timeout', 'log': log.name}
                atomic_json(state_path, state)
                print(f'{repo}: timeout', flush=True)
                continue
        result_lines = [line for line in log.read_text(encoding='utf-8', errors='replace').splitlines()
                        if line.startswith('PREFLIGHT_RESULT=')]
        result = json.loads(result_lines[-1].split('=', 1)[1]) if result_lines else {}
        status = 'passed' if code == 0 and result.get('state') == 3 else 'failed'
        state[key] = {'case_index': index, 'status': status, 'exit_code': code, 'log': log.name, 'result': result}
        atomic_json(state_path, state)
        print(f'{repo}: {status}', flush=True)
    if any(state[repo]['status'] != 'passed' for repo in first):
        raise SystemExit('Some project preflights failed; inspect progress.json and logs.')


if __name__ == '__main__':
    main()
