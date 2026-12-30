#!/usr/bin/env python3
"""Regression tests for the DS2 Lua continuation patch against generated-C-shaped fixtures."""
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PATCHER = ROOT / "tools/patch_lua_unwind.py"
FIXTURE = """#include "functions.h"
void sub_01000000(void) {
    RECOMP_CALL(sub_0143B5B4); /* 0x013ED523: call 0x143b5b4 */
    RECOMP_ICALL(ebp + 0xc); /* 0x013ED537: call dword ptr [ebp + 0xc] */
}
void sub_01000001(void) {
    RECOMP_CALL(sub_0143B00); /* 0x013ED4DB: call 0x143b500 */
}
"""

def run(generated):
    return subprocess.run(
        [sys.executable, str(PATCHER), str(generated)],
        text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False,
    )

def main():
    with tempfile.TemporaryDirectory(prefix="ds2-lua-patch-") as temporary:
        generated = Path(temporary) / "deadspace2"
        source_dir = generated / "deadspace2"
        source_dir.mkdir(parents=True)
        target = source_dir / "functions_0042.c"
        target.write_bytes(FIXTURE.replace("\n", "\r\n").encode("utf8"))
        first = run(generated)
        assert first.returncode == 0, first.stdout
        patched = target.read_text(encoding="utf8")
        for marker in (
            "DS2_LUA_SCOPE_BEGIN", "DS2_LUA_SCOPE_END", "DS2_LUA_LONGJMP",
            "#include <setjmp.h>", "setjmp(scope.resume)", "longjmp(ds2_lua_top->resume, 1)",
        ):
            assert marker in patched, f"missing patched marker: {marker}"
        second = run(generated)
        assert second.returncode == 0, second.stdout
        assert "already installed" in second.stdout
        target.write_text(patched.replace("DS2_LUA_SCOPE_END", "BROKEN_SCOPE_END"), encoding="utf8")
        third = run(generated)
        assert third.returncode != 0
        assert "partial/stale" in third.stdout
    print("DS2 Lua continuation patch regression tests passed")

if __name__ == "__main__":
    main()
