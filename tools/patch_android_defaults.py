"""Apply Android defaults to generated DS2 settings pushes, preserving user values."""
from pathlib import Path
import re
import sys

root = Path(sys.argv[1]) / "deadspace2"
updates = [
    ("00434CB3", "1280", "01AACB40", 4),
    ("00434CC4", "720", "01AACB30", 4),
    ("010B4E04", "1", "01B75D64", 1),
]
MARKER = re.compile(
    r"/\\*\\s*(?:0x(?P<address>[0-9A-F]{8}):|Android fallback at (?P<patched>[0-9A-F]{8}):)",
    re.IGNORECASE,
)
PUSH = re.compile(r"(PUSH32\\(esp,\\s*)([^)]+)(\\);)")


def read_units():
    if not root.is_dir():
        raise FileNotFoundError(f"generated module directory is missing: {root}")
    units = sorted(root.glob("functions_*.c"))
    if not units:
        raise FileNotFoundError(f"no generated C translation units found in {root}")
    return {path: path.read_text(encoding="utf8") for path in units}


def patch_all(units):
    edits = {path: text.splitlines(keepends=True) for path, text in units.items()}
    for address, value, key, expected in updates:
        matches = []
        raw_hits = []
        for path, lines in edits.items():
            for index, line in enumerate(lines):
                if address.lower() in line.lower():
                    raw_hits.append((path.name, index + 1, line.rstrip()))
                marker = MARKER.search(line)
                if marker and (marker.group("address") or marker.group("patched")).lower() == address.lower():
                    matches.append((path, index, marker.group("patched") is not None))
        if len(matches) != expected:
            context = "\\n".join(
                f"{name}:{line}: {source}" for name, line, source in raw_hits[:12]
            ) or "<no raw address hits in any generated translation unit>"
            raise ValueError(
                f"expected {expected} marker(s) for {address} across generated C units, "
                f"found {len(matches)}; raw address hits={len(raw_hits)}\\n{context}"
            )

        for path, index, already_patched in matches:
            lines = edits[path]
            line = lines[index]
            calls = list(PUSH.finditer(line))
            if len(calls) != 1:
                raise ValueError(
                    f"expected one PUSH32 on {path.name}:{index + 1} for {address}: {line.rstrip()}"
                )
            following = next(
                (item for item in lines[index + 1:index + 5] if item.strip()), ""
            )
            if not re.search(
                rf"PUSH32\\(esp,\\s*0x{re.escape(key)}u?\\s*\\)",
                following,
                re.IGNORECASE,
            ):
                raise ValueError(
                    f"settings key mismatch after {address} in {path.name}:{index + 1}"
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

    # Write only after every target and settings key has passed validation.
    for path, lines in edits.items():
        updated = "".join(lines)
        if updated != units[path]:
            path.write_text(updated, encoding="utf8", newline="")


def main():
    patch_all(read_units())
    print("Android settings fallbacks verified across generated translation units")


if __name__ == "__main__":
    main()
