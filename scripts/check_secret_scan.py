"""Fail on potential secrets without echoing matched content."""

import json
import sys
from pathlib import Path

if __name__ == "__main__":
    result = json.loads(Path(sys.argv[1]).read_text())
    count = sum(len(v) for v in result["results"].values())
    print(f"Potential secret findings: {count}; inspect local scanner JSON privately.")
    raise SystemExit(1 if count else 0)
