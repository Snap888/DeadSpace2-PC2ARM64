"""Apply Android defaults to generated DS2 settings pushes, preserving user values."""
from pathlib import Path
import re
import sys

root = Path(sys.argv[1]) / "deadspace2"
updates = [
    ("0034", "00434CB3", "1280", "01AACB40", 1),
    ("0034", "00434CC4", "720", "01AACB30", 1),
    ("0076", "00434CB3", "1280", "01AACB40", 3),
    ("0076", "00434CC4", "720", "01AACB30", 3),
    ("0549", "010B4E04", "1", "01B75D64", 1),
]


def patch_unit(path: Path, address: str, value: str, key: str, expected: int) -> None:
    # newline="" keeps the generated file's original LF/CRLF convention.
    with path.open("r", encoding="utf8", newline="") as stream:
        source = stream.read()
    lines = source.splitlines(keepends=True)
    matches = [i for i, line in enumerate(lines)
               if re.search(rf"/\*\s*(?:0x{re.escape(address)}:|Android fallback at {re.escape(address)}:)", line, re.IGNORECASE)]
    if len(matches) != expected:
        # Generated recomp output can spell instruction annotations differently.
        # Emit bounded context for the target guest address so format drift is diagnosable.
        hits = [i for i, line in enumerate(lines)
                if address.lower() in line.lower()]
        context = "\\n".join(
            f"{i + 1}: {lines[i].rstrip()}" for i in hits[:8]
        ) or "<guest address not present in this translation unit>"
        raise ValueError(
            f"expected {expected} instruction marker(s) for {address} in {path}, "
            f"found {len(matches)}; raw address hits={len(hits)}\\n{context}"
        )

    changed = False
    for index in matches:
        line = lines[index]
        if "Android fallback at " in line:
            continue
        call = re.compile(r"(PUSH32\(esp,\s*)([^)]+)(\);)")
        found = list(call.finditer(line))
        if len(found) != 1:
            raise ValueError(f"expected one PUSH32 on instruction {address} in {path}: {line.rstrip()}")
        # Confirm the following stack push still references the expected settings key.
        following = next((item for item in lines[index + 1:index + 4] if item.strip()), "")
        if not re.search(rf"PUSH32\(esp,\s*0x{re.escape(key)}u\s*\)", following, re.IGNORECASE):
            raise ValueError(f"settings key mismatch after instruction {address} in {path}")
        match = found[0]
        lines[index] = line[:match.start(2)] + value + line[match.end(2):]
        lines[index] = lines[index].replace(
            f"0x{address}:",
            f"Android fallback at {address}:",
            1,
        )
        changed = True

    if changed:
        with path.open("w", encoding="utf8", newline="") as stream:
            stream.write("".join(lines))


for unit, address, value, key, copies in updates:
    file = root / f"functions_{unit}.c"
    if not file.is_file():
        raise FileNotFoundError(f"required generated translation unit is missing: {file}")
    patch_unit(file, address, value, key, copies)

print("Android settings fallbacks verified")
