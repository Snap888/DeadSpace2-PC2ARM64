#!/usr/bin/env python3
"""Regression tests for patch_android_defaults.py."""
from pathlib import Path
import subprocess
import sys
import tempfile

SCRIPT = Path(__file__).with_name("patch_android_defaults.py")


def run(root: Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(SCRIPT), str(root)], text=True, capture_output=True)


def write_unit(root: Path, name: str, rows: list[tuple[str, str, str, int]]) -> None:
    target = root / "deadspace2"
    target.mkdir(parents=True, exist_ok=True)
    chunks = []
    for address, operand, key, copies in rows:
        for _ in range(copies):
            chunks.append(f"    PUSH32(esp, {operand}); /* 0x{address}: push {operand} */\n")
            chunks.append(f"    PUSH32(esp, 0x{key}u);\n")
    (target / f"functions_{name}.c").write_text("".join(chunks), encoding="utf8")


def main() -> None:
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        write_unit(root, "0034", [
            ("00434CB3", "eax", "01AACB40", 1),
            ("00434CC4", "ecx", "01AACB30", 1),
        ])
        write_unit(root, "0076", [
            ("00434CB3", "eax", "01AACB40", 3),
            ("00434CC4", "ecx", "01AACB30", 3),
        ])
        write_unit(root, "0549", [("010B4E04", "0", "01B75D64", 1)])
        first = run(root)
        assert first.returncode == 0, first.stdout + first.stderr
        content = (root / "deadspace2/functions_0034.c").read_text()
        assert "PUSH32(esp, 1280); /* Android fallback at 00434CB3:" in content
        assert "PUSH32(esp, 720); /* Android fallback at 00434CC4:" in content
        assert run(root).returncode == 0, "patch must be idempotent"

    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        write_unit(root, "0034", [("00434CB3", "eax", "DEADBEEF", 1)])
        result = run(root)
        assert result.returncode != 0, "wrong settings key must fail closed"

    print("patch_android_defaults regression tests passed")


if __name__ == "__main__":
    main()
