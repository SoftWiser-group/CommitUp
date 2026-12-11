"""Make a benchmark-wide approximate method-name holdout, with provenance limits."""
import argparse
import hashlib
import json
import re
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    dataset = (root / 'data/benchmark.json').read_bytes()
    source = (root / 'core/rag/database.json').read_bytes()
    cases, db = json.loads(dataset), json.loads(source)
    names = set()
    for case in cases:
        for code in (case['test_info']['old_code'], case['product_info']['old_code']):
            match = re.search(r'\b(?:void|[\w<>\[\]]+)\s+(\w+)\s*\(', code)
            if not match:
                raise ValueError(f"Cannot extract method name in {case['instance_id']}")
            names.add(match.group(1))
    expression = re.compile(r'\b(?:' + '|'.join(map(re.escape, sorted(names))) + r')\s*\(')
    kept = [entry for entry in db if not expression.search(entry.get('product_diff', '') + '\n' + entry.get('test_diff', ''))]
    data = json.dumps(kept, ensure_ascii=False).encode('utf-8')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(data)
    manifest = {'dataset_sha256': hashlib.sha256(dataset).hexdigest(), 'cases': len(cases),
                'excluded_method_names': sorted(names), 'source_sha256': hashlib.sha256(source).hexdigest(),
                'source_count': len(db), 'removed_count': len(db)-len(kept), 'remaining_count': len(kept),
                'sha256': hashlib.sha256(data).hexdigest(),
                'limitation': 'Name-based filtering cannot rule out related samples or near duplicates.'}
    args.output.with_suffix(args.output.suffix + '.manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    print(f"source={len(db)}, removed={len(db)-len(kept)}, retained={len(kept)}, sha256={manifest['sha256']}")


if __name__ == '__main__':
    main()
