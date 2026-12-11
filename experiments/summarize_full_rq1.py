"""Summarize case checkpoints without treating infrastructure errors as test failures."""
import argparse
from collections import Counter
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run_dir', type=Path)
    args = parser.parse_args()
    manifest = args.run_dir / 'full_manifest.json'
    config = json.loads(manifest.read_text(encoding='utf-8')) if manifest.exists() else {'cases': 248}
    start = config.get('start_index', 0)
    end = config.get('end_index', config['cases'])
    for method in ('commitup', 'semalign'):
        counts = Counter()
        for i in range(start, end):
            root = args.run_dir / method / f'{i:04d}'
            progress = root / 'progress.json'
            if not progress.exists():
                counts['not_started'] += 1
                continue
            entry = json.loads(progress.read_text(encoding='utf-8'))['cases'].get(str(i), {})
            status = entry.get('status', 'not_started')
            counts[status] += 1
            if status == 'completed':
                result = json.loads((root / entry['result']).read_text(encoding='utf-8'))
                counts[f"state_{result['generate_info']['state']}"] += 1
        print(method, json.dumps(counts, ensure_ascii=False, sort_keys=True))


if __name__ == '__main__':
    main()
