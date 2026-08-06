"""CLI smoke runner for the Local Business Intelligence API core."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .api import EnrichRequest, enrich_payload


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--input-file', required=True)
    parser.add_argument('--output-file', required=True)
    args = parser.parse_args()
    items = json.loads(Path(args.input_file).read_text())
    if isinstance(items, dict):
        items = [items]
    results = []
    for item in items:
        results.append(enrich_payload(EnrichRequest(**item)))
    Path(args.output_file).parent.mkdir(parents=True, exist_ok=True)
    Path(args.output_file).write_text(json.dumps(results, indent=2, ensure_ascii=False))
    print(json.dumps({
        'ok': True,
        'items': len(results),
        'output_file': args.output_file,
        'scores': [r.get('opportunityScore') for r in results],
        'fetchIssueTypes': [r.get('signals', {}).get('fetchIssueType') for r in results],
    }, indent=2))


if __name__ == '__main__':
    main()
