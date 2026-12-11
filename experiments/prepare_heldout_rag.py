"""Build an approximate same-commit method-name holdout for pilot studies.

The source RAG database lacks provenance; this does not guarantee absence of
related or near-duplicate examples. Never supply benchmark references to an LLM.
"""
import argparse
import hashlib
import json
import re
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case-index', type=int, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    cases = json.loads((root / 'data/benchmark.json').read_text(encoding='utf-8'))
    source_bytes = (root / 'core/rag/database.json').read_bytes()
    db = json.loads(source_bytes)
    if not 0 <= args.case_index < len(cases):
        parser.error('case index outside benchmark')
    case = cases[args.case_index]
    names = set()
    group = [c for c in cases if c['repo'] == case['repo'] and c['commit'] == case['commit']]
    for item in group:
        for source in (item['test_info']['old_code'], item['product_info']['old_code']):
            match = re.search(r'\b(?:void|[\w<>\[\]]+)\s+(\w+)\s*\(', source)
            if not match:
                raise ValueError(f"Cannot extract method name in {item['instance_id']}")
            names.add(match.group(1))
    expression = re.compile(r'\b(?:' + '|'.join(map(re.escape, sorted(names))) + r')\s*\(')
    kept = [entry for entry in db if not expression.search(entry.get('product_diff', '') + '\n' + entry.get('test_diff', ''))]
    data = json.dumps(kept, ensure_ascii=False).encode('utf-8')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(data)
    manifest = {'case_id': case['instance_id'], 'repository': case['repo'], 'commit': case['commit'],
                'same_commit_cases': len(group), 'excluded_method_names': sorted(names),
                'source_count': len(db), 'source_sha256': hashlib.sha256(source_bytes).hexdigest(),
                'removed_count': len(db)-len(kept), 'remaining_count': len(kept),
                'sha256': hashlib.sha256(data).hexdigest(),
                'limitation': 'Method-name filtering is not provenance or semantic-near-duplicate isolation.'}
    args.output.with_suffix(args.output.suffix + '.manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    print(json.dumps(manifest, indent=2))


if __name__ == '__main__':
    main()
