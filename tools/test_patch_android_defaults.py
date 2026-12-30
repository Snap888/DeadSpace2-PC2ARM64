#!/usr/bin/env python3
"""Regression tests for the verified DS2 AOT Android-default patch sites."""
from pathlib import Path
import subprocess
import sys
import tempfile

SCRIPT = Path(__file__).with_name("patch_android_defaults.py")


def run(root: Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(SCRIPT), str(root)], text=True, capture_output=True)


def write_unit(root: Path, name: str, rows: list[tuple[str, str, str]]) -> Path:
    target = root / "deadspace2"
    target.mkdir(parents=True, exist_ok=True)
    chunks = []
    for address, operand, key in rows:
        chunks.append(f"    PUSH32(esp, {operand}); /* 0x{address}: push {operand} */\n")
        chunks.append(f"    PUSH32(esp, 0x{key}u);\n")
    path = target / f"functions_{name}.c"
    path.write_text("".join(chunks), encoding="utf8")
    return path


def main() -> None:
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        first = write_unit(root, "0420", [
            ("00A3337D", "0x400u", "01AACB40"),
            ("00A33392", "0x300u", "01AACB30"),
            # Dynamic setters are intentionally not patched.
            ("00A339D5", "eax", "01AACB40"),
        ])
        second = write_unit(root, "0598", [
            ("010B4E04", "0", "01B75D64"),
            ("010975A5", "eax", "01B75D64"),
        ])

        result = run(root)
        assert result.returncode == 0, result.stdout + result.stderr
        a = first.read_text(encoding="utf8")
        b = second.read_text(encoding="utf8")
        assert "PUSH32(esp, 1280); /* Android fallback at 00A3337D:" in a
        assert "PUSH32(esp, 720); /* Android fallback at 00A33392:" in a
        assert "PUSH32(esp, eax); /* 0x00A339D5:" in a
        # Accept equivalent hexadecimal formatting with omitted leading zeroes.
        a = a.replace("0x01AACB40u", "0x1AACB40u")
        first.write_text(a, encoding="utf8")
        assert run(root).returncode == 0, "key matching must be numeric and idempotent"
        a = first.read_text(encoding="utf8")
        assert "PUSH32(esp, 1); /* Android fallback at 010B4E04:" in b
        assert "PUSH32(esp, eax); /* 0x010975A5:" in b
        assert run(root).returncode == 0, "patch must be idempotent"

    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        path = write_unit(root, "0420", [
            ("00A3337D", "0x400u", "DEADBEEF"),
            ("00A33392", "0x300u", "01AACB30"),
        ])
        before = path.read_bytes()
        result = run(root)
        assert result.returncode != 0, "wrong settings key must fail closed"
        assert path.read_bytes() == before, "failed validation must not partially modify files"

    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        write_unit(root, "0420", [
            ("00A3337D", "0x400u", "01AACB40"),
        ])
        result = run(root)
        assert result.returncode != 0
        assert "expected 1 marker(s)" in result.stderr

    print("patch_android_defaults regression tests passed")


if __name__ == "__main__":
    main()
