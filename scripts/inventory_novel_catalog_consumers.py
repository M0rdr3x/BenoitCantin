#!/usr/bin/env python3
"""Inventory tracked catalogue references for manual compatibility review.
No network, no secrets, no source lines in output. Not a proof of completeness:
dynamic identifiers, indirect RPC and external consumers require separate review.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PATTERN = (
    "sinjira_novels|list_sinjira_novel_comments|private_storage_bucket|"
    "private_storage_path|file_sha256"
)


def inventory() -> list[dict]:
    result = subprocess.run(
        ["git", "grep", "-n", "-z", "-I", "-i", "-E", PATTERN, "--"],
        cwd=ROOT, capture_output=True, check=False,
    )
    if result.returncode != 0:
        raise SystemExit("Catalogue inventory failed or unexpectedly empty")
    # git grep -n -z emits path NUL line NUL matching text LF.
    entries: dict[str, set[int]] = {}
    for record in result.stdout.splitlines():
        fields = record.split(b"\0", 2)
        if len(fields) != 3:
            # A tracked path with a newline or unexpected output must fail closed.
            raise SystemExit("Unexpected git grep output")
        path, line, _ = fields
        key = path.decode("utf-8", errors="strict")
        if not line.isdigit():
            raise SystemExit("Invalid inventory line number")
        entries.setdefault(key, set()).add(int(line))
    for known in ("assets/js/sinjira-reader.js",
                  "assets/js/sinjira-reads-v24-4-61.js",
                  "assets/js/sinjira-liseuse-v26.js",
                  "supabase/functions/get-novel-file-url/index.ts"):
        if known not in entries:
            raise SystemExit("Known catalogue consumer missing from inventory")
    return [{"path": path, "lines": sorted(lines)}
            for path, lines in sorted(entries.items())]


if __name__ == "__main__":
    rows = inventory()
    print("Catalogue reference inventory; manual review required.")
    for row in rows:
        print(json.dumps(row, ensure_ascii=True))
    print(f"Inventory: {len(rows)} tracked files. No source values emitted.")
