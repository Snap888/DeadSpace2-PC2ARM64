"""Apply Android defaults to generated DS2 settings pushes, preserving user values."""
from pathlib import Path
import re
import sys

root = Path(sys.argv[1]) / "deadspace2"
updates = [
    # Verified from the exact AOT archive: only these literal defaults are patched.
    # Dynamic setters at 00A339D5/00A339E6 and 0107BA66/0107BA75 remain untouched.
    ("00A3337D", "1280", "01AACB40", 1),
    ("00A33392", "720", "01AACB30", 1),
    ("010B4E04", "1", "01B75D64", 1),
]
MARKER = re.compile(
    r"/\*\s*(?:0x(?P<address>[0-9A-F]{8}):|Android fallback at (?P<patched>[0-9A-F]{8}):)",
    re.IGNORECASE,
)
PUSH = re.compile(r"(PUSH32\(esp,\s*)([^)]+)(\);)")


def scan_units():
    if not root.is_dir():
        raise FileNotFoundError(f"generated module directory is missing: {root}")
    units = sorted(root.glob("functions_*.c"))
    if not units:
        raise FileNotFoundError(f"no generated C translation units found in {root}")

    expected = {address: count for address, _, _, count in updates}
    matches = {address: [] for address in expected}
    raw_hits = {address: [] for address in expected}
    for path in units:
        with path.open("r", encoding="utf8", newline="") as stream:
            for line_number, line in enumerate(stream, 1):
                for address in expected:
                    if address.lower() in line.lower() and len(raw_hits[address]) < 12:
                        raw_hits[address].append((path.name, line_number, line.rstrip()))
                marker = MARKER.search(line)
                if marker:
                    address = (marker.group("address") or marker.group("patched")).upper()
                    if address in matches:
                        matches[address].append((path, line_number - 1, marker.group("patched") is not None))

    for address, count in expected.items():
        if len(matches[address]) != count:
            context = "\n".join(
                f"{name}:{line}: {source}" for name, line, source in raw_hits[address]
            ) or "<no raw address hits in any generated translation unit>"
            raise ValueError(
                f"expected {count} marker(s) for {address} across generated C units, "
                f"found {len(matches[address])}; raw address hits={len(raw_hits[address])}\n{context}"
            )
    return matches


def patch_all(matches):
    # Load only translation units that contain target instructions. Generated AOT trees
    # can be very large; never keep every C source in memory during this post-processing.
    candidate_paths = sorted({item[0] for entries in matches.values() for item in entries})
    staged = {}
    for path in candidate_paths:
        with path.open("r", encoding="utf8", newline="") as stream:
            lines = stream.readlines()
        original = "".join(lines)
        for address, value, key, _ in updates:
            for target_path, index, already_patched in matches[address]:
                if target_path != path:
                    continue
                line = lines[index]
                calls = list(PUSH.finditer(line))
                if len(calls) != 1:
                    raise ValueError(
                        f"expected one PUSH32 on {path.name}:{index + 1} for {address}: {line.rstrip()}"
                    )
                # AOT emits instruction comments and occasional bookkeeping lines
                # between the literal value push and its settings-key push. Stop at
                # the first matching key so later dynamic setters are not conflated.
                # Validate
                # the numeric key, not its textual zero-padding, in a bounded window.
                key_value = int(key, 16)
                key_pushes = []
                context = lines[index + 1:index + 17]
                for offset, candidate in enumerate(context, index + 2):
                    for pushed in PUSH.finditer(candidate):
                        operand_text = pushed.group(2).strip()
                        try:
                            numeric = int(operand_text.rstrip("uUlL"), 0)
                        except ValueError:
                            continue
                        if numeric == key_value:
                            key_pushes.append((offset, candidate.rstrip()))
                            break
                    if key_pushes:
                        break
                if len(key_pushes) != 1:
                    nearby = "\\n".join(
                        f"{index + n + 2}: {row.rstrip()}"
                        for n, row in enumerate(context)
                    )
                    raise ValueError(
                        f"expected exactly one settings key 0x{key} after {address} "
                        f"in {path.name}:{index + 1}; found {len(key_pushes)}\\n{nearby}"
                    )
                call = calls[0]
                operand = call.group(2).strip()
                if already_patched:
                    if operand != value:
                        raise ValueError(
                            f"stale Android fallback for {address} in {path.name}:{index + 1}: "
                            f"expected {value}, found {operand}"
                        )
                    continue
                lines[index] = (
                    line[:call.start(2)] + value + line[call.end(2):]
                ).replace(
                    f"0x{address}:", f"Android fallback at {address}:", 1
                )
        staged[path] = (original, "".join(lines))

    # Write only after every target and settings key has passed validation.
    for path, (original, updated) in staged.items():
        if updated != original:
            path.write_text(updated, encoding="utf8", newline="")


def main():
    patch_all(scan_units())
    print("Android settings fallbacks verified across generated translation units")


if __name__ == "__main__":
    main()
