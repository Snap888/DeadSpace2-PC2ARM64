"""Restore the native continuation around the DS2 protected Lua call after lifting."""
from pathlib import Path
import re
import sys

root = Path(__file__).resolve().parents[1]
generated = Path(sys.argv[1]) if len(sys.argv) > 1 else root / "generated"
paths = [f for f in (generated / "deadspace2").glob("functions_*.c")
         if f.name == "functions_0629.c"]
if len(paths) != 1:
    raise SystemExit(f"expected one protected-call unit functions_0629.c, found {len(paths)}")
path = paths[0]
source = path.read_text(encoding="utf8")

header = r"""
/* DS2 Lua has a single guest _setjmp3/longjmp pair. The x86 CRT already
 * restores nonvolatile guest registers and ESP, but its jump to RECOMP_RETADDR
 * unwinds only the lifted CRT function. Pair it with the C continuation on
 * the current native stack. Never unwind to a different guest or thread. */
struct ds2_lua_scope {
    struct ds2_lua_scope *prev;
    uint32_t buf;
    jmp_buf resume;
};
static __thread struct ds2_lua_scope *ds2_lua_top;
extern void void_log(const char *, ...);
extern int void_vm_readable(uint32_t, uint32_t);
extern _Noreturn void void_fatal(const char *, ...);

static void ds2_lua_report(uint32_t buf) {
    static __thread unsigned count;
    if (++count > 12) return;
    uint32_t state = MEM32(buf + 0x4c);
    uint32_t top = MEM32(state + 8);
    const char *msg = "";
    if (top >= 8 && void_vm_readable(top - 8, 8) && MEM32(top - 8) == 4) {
        uint32_t str = MEM32(top - 4);
        if (str && str < 0x7fffff00 && void_vm_readable(str, 192))
            msg = (const char *)GPTR(str + 16);
    }
    void_log("[ds2-lua] protected return #%u status=%u state=%08x %.160s", count,
             MEM32(buf + 0x40), state, msg);
}
"""

saved_code = r"""
    /* DS2_LUA_SCOPE_BEGIN: protected Lua call continuation */
    struct ds2_lua_scope scope = { .prev = ds2_lua_top, .buf = ebp - 0x44u };
    ds2_lua_top = &scope;
    if (setjmp(scope.resume)) {
        ds2_lua_top = scope.prev;
        RECOMP_REGS_IN();
        ds2_lua_report(scope.buf);
    }"""

icall_code = """
    /* DS2_LUA_SCOPE_END: normal return from protected Lua call */
    ds2_lua_top = scope.prev;"""

jump_code = r"""
    /* DS2_LUA_LONGJMP: return through the native continuation */
    if (!ds2_lua_top || ds2_lua_top->buf != edx || !eax ||
        MEM32(edx) != ebp || MEM32(edx + 16) + 4 != esp ||
        MEM32(edx + 20) != RECOMP_RETADDR)
        void_fatal("unmatched DS2 Lua continuation buf=%08x fp=%08x sp=%08x", edx, ebp, esp);
    RECOMP_REGS_OUT();
    longjmp(ds2_lua_top->resume, 1);"""

def replace_once(text, pattern, replacement, label):
    matches = list(re.finditer(pattern, text, re.MULTILINE | re.IGNORECASE))
    if len(matches) != 1:
        raise SystemExit(f"Lua continuation patch: expected one {label} marker, found {len(matches)}")
    match = matches[0]
    return text[:match.end()] + replacement + text[match.end():]

if "DS2_LUA_SCOPE_BEGIN" in source:
    required = ("DS2_LUA_SCOPE_BEGIN", "DS2_LUA_SCOPE_END", "DS2_LUA_LONGJMP")
    if not all(marker in source for marker in required):
        raise SystemExit("partial/stale Lua continuation patch; regenerate functions_0629.c")
    print("Lua continuation already installed")
else:
    include = '#include "functions.h"'
    if source.count(include) != 1:
        raise SystemExit(f"Lua continuation patch: expected one functions.h include, found {source.count(include)}")
    source = source.replace(include, '#include <setjmp.h>\n' + include + '\n' + header, 1)

    # Match the stable guest instruction-address comments, not the lifter's
    # C expression spelling (RECOMP_CALL, direct call, or protocol variant).
    source = replace_once(
        source,
        r'^[ \t]*[^\r\n]*?/\*\s*0x013ED523:\s*call\s+0x143b5b4\s*\*/[ \\t]*\\r?,
        saved_code,
        "guest call 0x013ED523",
    )
    source = replace_once(
        source,
        r'^[ \t]*[^\r\n]*?/\*\s*0x013ED537:\s*call\s+dword ptr\s*\[ebp\s*\+\s*0xc\]\s*\*/[ \t]*$',
        icall_code,
        "guest indirect call 0x013ED537",
    )
    source = replace_once(
        source,
        r'^[ \t]*[^\r\n]*?/\*\s*0x013ED4DB:\s*call\s+0x143b500\s*\*/[ \t]*$',
        jump_code,
        "guest longjmp call 0x013ED4DB",
    )
    path.write_bytes(source.encode("utf8"))
    print("Lua continuation installed using guest instruction-address markers")
,
        saved_code,
        "guest call 0x013ED523",
    )
    source = replace_once(
        source,
        r'^[ \t]*[^\r\n]*?/\*\s*0x013ED537:\s*call\s+dword ptr\s*\[ebp\s*\+\s*0xc\]\s*\*/[ \\t]*\\r?,
        icall_code,
        "guest indirect call 0x013ED537",
    )
    source = replace_once(
        source,
        r'^[ \t]*[^\r\n]*?/\*\s*0x013ED4DB:\s*call\s+0x143b500\s*\*/[ \t]*$',
        jump_code,
        "guest longjmp call 0x013ED4DB",
    )
    path.write_bytes(source.encode("utf8"))
    print("Lua continuation installed using guest instruction-address markers")
,
        icall_code,
        "guest indirect call 0x013ED537",
    )
    source = replace_once(
        source,
        r'^[ \t]*[^\r\n]*?/\*\s*0x013ED4DB:\s*call\s+0x143b500\s*\*/[ \\t]*\\r?,
        jump_code,
        "guest longjmp call 0x013ED4DB",
    )
    path.write_bytes(source.encode("utf8"))
    print("Lua continuation installed using guest instruction-address markers")
,
        jump_code,
        "guest longjmp call 0x013ED4DB",
    )
    path.write_bytes(source.encode("utf8"))
    print("Lua continuation installed using guest instruction-address markers")
