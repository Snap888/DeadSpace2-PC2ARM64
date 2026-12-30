#!/usr/bin/env python3
"""Inspect generated DS2 settings-key pushes without modifying game code."""
from pathlib import Path
import re
import sys

root = Path(sys.argv[1]) / "deadspace2"
targets = {
    "01AACB40": "Android width fallback (1280)",
    "01AACB30": "Android height fallback (720)",
    "01B75D64": "Android subtitle fallback (1)",
}
push = re.compile(r"PUSH32\s*\(\s*esp\s*,\s*([^)]+)\)", re.IGNORECASE)
raw = {key: [] for key in targets}
candidates = {key: [] for key in targets}
files = sorted(root.glob("functions_*.c"))
if not files:
    raise SystemExit(f"no generated translation units in {root}")

for path in files:
    with path.open("r", encoding="utf8", newline="") as stream:
        lines = stream.readlines()
    for i, line in enumerate(lines):
        for key in targets:
            if key.lower() not in line.lower():
                continue
            raw[key].append((path.name, i + 1, line.rstrip()))
            previous = []
            for j in range(i - 1, max(-1, i - 5), -1):
                if lines[j].strip():
                    previous.append((j, lines[j]))
                if len(previous) == 2:
                    break
            value_line = next((row for _, row in reversed(previous)
                               if push.search(row)), None)
            address = None
            for _, row in previous:
                m = re.search(r"/\*\s*(0x[0-9a-f]{8})\s*:", row, re.IGNORECASE)
                if m:
                    address = m.group(1).upper()
                    break
            candidates[key].append((path.name, i + 1, address,
                                    value_line.rstrip() if value_line else "<no preceding PUSH32>",
                                    line.rstrip()))

print(f"Generated translation units scanned: {len(files)}")
for key, label in targets.items():
    print(f"\n[{key}] {label}: raw references={len(raw[key])}")
    for name, line, address, value, keyline in candidates[key][:80]:
        print(f"  {name}:{line} guest_marker={address or 'none'}")
        print(f"    value: {value}")
        print(f"    key:   {keyline}")
    if len(candidates[key]) > 80:
        print(f"  ... {len(candidates[key]) - 80} more references omitted")
