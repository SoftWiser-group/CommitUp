"""Inspect the published benchmark without model calls or modifying repositories."""

import argparse
from collections import Counter
import json
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=Path(__file__).parent / "data/benchmark.json")
    parser.add_argument("--index", type=int, help="Show identifying information for one case")
    args = parser.parse_args()
    with args.dataset.open(encoding="utf-8") as source:
        cases = json.load(source)
    if not isinstance(cases, list):
        parser.error("dataset must contain a JSON array")
    if args.index is not None:
        if not 0 <= args.index < len(cases):
            parser.error(f"index must be between 0 and {len(cases) - 1}")
        case = cases[args.index]
        print(json.dumps({key: case[key] for key in ("instance_id", "project", "repo", "commit")}, indent=2))
    else:
        print(f"Cases: {len(cases)}")
        for repo, count in sorted(Counter(case["repo"] for case in cases).items()):
            print(f"{repo}: {count}")


if __name__ == "__main__":
    main()
