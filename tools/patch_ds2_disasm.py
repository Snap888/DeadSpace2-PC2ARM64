#!/usr/bin/env python3
"""Apply the DS2 low-memory compatibility patch to the pinned pcrecomp disassembler.

The patch keeps every discovery pass and all function evidence. It replaces
per-instruction Python hash tables with a compact 32-bit owner map and streams
the catalog to disk rather than materializing a second copy of 104k+ records.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import sys


def replace_once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        raise SystemExit(
            f"{label}: expected exactly one upstream match, found {count}; "
            "the pcrecomp source changed and must be reviewed before patching"
        )
    return source.replace(old, new, 1)


def replace_count(source: str, old: str, new: str, expected: int, label: str) -> str:
    count = source.count(old)
    if count != expected:
        raise SystemExit(
            f"{label}: expected {expected} upstream matches, found {count}; "
            "the pcrecomp source changed and must be reviewed before patching"
        )
    return source.replace(old, new)


def patch(source: str) -> str:
    if "DS2 low-memory patch v2" in source:
        return source

    # Upgrade installations that already received v1 without reapplying its
    # memory-map and streaming transformations.
    if "DS2 low-memory patch v1" in source:
        source = source.removeprefix("# DS2 low-memory patch v1\\n")
        source = replace_once(
            source,
            """            try:
                code = read_va(addr, size)
            except Exception:
                continue
            end = addr + size
            for ins in md.disasm(code, addr):
""",
            """            try:
                code = read_va(addr, size)
                if not code:
                    continue
                # Bound native Capstone work to decode()'s small batches.
                # A full recovered function can be very large; md.disasm()
                # decodes it in one C call and can abort the native engine.
                code = bytes(code[:size])
            except Exception:
                continue
            if not code:
                continue
            end = addr + len(code)
            for ins in decode(md, code, addr):
""",
            "bounded Capstone dispatch-target decoding",
        )
        return "# DS2 low-memory patch v2\\n" + source

    source = replace_once(
        source,
        """            try:
                code = read_va(addr, size)
            except Exception:
                continue
            end = addr + size
            for ins in md.disasm(code, addr):
""",
        """            try:
                code = read_va(addr, size)
                if not code:
                    continue
                # Bound native Capstone work to decode()'s small batches.
                # A full recovered function can be very large; md.disasm()
                # decodes it in one C call and can abort the native engine.
                code = bytes(code[:size])
            except Exception:
                continue
            if not code:
                continue
            end = addr + len(code)
            for ins in decode(md, code, addr):
""",
        "bounded Capstone dispatch-target decoding",
    )

    source = replace_once(source, "import re\n",
                          "import re\nfrom array import array\n",
                          "compact owner map import")
    source = replace_once(
        source,
        "                                covered: set, queued: set,\n",
        "                                covered: array, queued: set,\n",
        "compact owner-map type annotation",
    )
    source = replace_once(source,
                          "                if va in covered:\n",
                          "                if covered[va - code_start]:\n",
                          "data-pointer covered lookup")
    source = replace_once(
        source,
        """        functions = {}
        covered = set()          # every instruction start address across all funcs
        interior = bytearray(max(0, code_end - code_start))   # ...and every byte within one
        owner = {}               # instruction address -> the function that decoded it
""",
        """        functions = {}
        # DS2 has over 100k functions. A Python set plus an owner dict for every
        # decoded instruction can consume gigabytes. Keep the same first-owner
        # semantics in one 32-bit slot per byte of the code address span,
        # rather than per instruction; memory stays bounded even when executable
        # sections are separated by gaps. The interior bitmap remains one byte
        # per address in the same span.
        # Zero means uncovered; every valid DS2 function VA is non-zero.
        owner = array("I", [0]) * max(0, code_end - code_start)
        interior = bytearray(max(0, code_end - code_start))
""",
        "compact instruction ownership",
    )
    source = replace_once(
        source,
        """                    covered.add(ins.address)
                    owner.setdefault(ins.address, addr)
""",
        """                    index = ins.address - code_start
                    if 0 <= index < len(owner) and not owner[index]:
                        owner[index] = addr
""",
        "compact owner assignment",
    )
    source = replace_once(
        source,
        "# (`tgt in functions`, `owner[tgt] == func.address`) never go from",
        "# (`tgt in functions`, `owner[tgt - code_start] == func.address`) never go from",
        "compact owner-map comment",
    )
    source = replace_count(source,
                           "                          if tgt in covered:\n",
                           "                          if owner[tgt - code_start]:\n",
                           2, "branch/callback target covered lookup")
    source = replace_once(
        source,
        "                              if tgt in functions or owner.get(tgt) == func.address:\n",
        "                              if tgt in functions or owner[tgt - code_start] == func.address:\n",
        "branch target owner lookup",
    )
    source = replace_once(
        source,
        """          ptrs = self.find_data_code_pointers(code_start, code_end, covered, queued,
                                              interior)
""",
        """          ptrs = self.find_data_code_pointers(code_start, code_end, owner, queued,
                                              interior)
""",
        "data-pointer scan owner map",
    )

    source = replace_once(
        source,
        "    import argparse, json, os, sys\n",
        "    import argparse, faulthandler, json, os, sys\n    faulthandler.enable()\n",
        "fault diagnostics",
    )
    source = replace_once(
        source,
        """    funcs = [f for f in functions.values() if f.size >= args.min_size]
    funcs.sort(key=lambda x: x.address)

    thunks = sum(1 for f in funcs if f.is_thunk)
    leaves = sum(1 for f in funcs if not f.calls_to)
    total_insns = sum(f.num_instructions for f in funcs)
""",
        """    func_addrs = sorted(a for a, f in functions.items() if f.size >= args.min_size)

    thunks = sum(1 for a in func_addrs if functions[a].is_thunk)
    leaves = sum(1 for a in func_addrs if not functions[a].calls_to)
    total_insns = sum(functions[a].num_instructions for a in func_addrs)
""",
        "address-only catalog ordering",
    )
    source = replace_once(
        source,
        '    print(f"[*] Functions: {len(funcs)}  (thunks={thunks}, leaves={leaves})")\n',
        '    print(f"[*] Functions: {len(func_addrs)}  (thunks={thunks}, leaves={leaves})")\n',
        "function count summary",
    )
    source = replace_once(
        source,
        """    intervals = sorted((f.address, min(f.end, info.code_end)) for f in funcs
                       if f.end > f.address)
""",
        """    intervals = sorted((a, min(functions[a].end, info.code_end)) for a in func_addrs
                       if functions[a].end > a)
""",
        "address-only coverage intervals",
    )

    start = source.find("    if args.output:\n        out = {")
    end = source.find("\n    return 0\n", start)
    if start < 0 or end < 0:
        raise SystemExit("streaming JSON output: expected CLI output block was not found")
    old_block = source[start:end]
    if '"functions": [_func_to_dict(f, full=args.full) for f in funcs]' not in old_block:
        raise SystemExit("streaming JSON output: expected functions-list expression was not found")
    new_block = '''    if args.output:
        out = {
            "exe": os.path.basename(args.exe),
            "image_base": info.image_base,
            "code_start": info.code_start,
            "code_end": info.code_end,
            "iat_count": len(iat),
            "stats": {
                "functions": len(func_addrs),
                "thunks": thunks,
                "leaves": leaves,
                "instructions": total_insns,
                "covered_bytes": covered,
                "code_bytes": code_bytes,
                "coverage_pct": round(100.0 * covered / code_bytes, 2),
            },
        }
        # Write one function record at a time. The old list comprehension
        # built a second 100k+-element object graph before json.dump began.
        # A temporary file prevents a killed run leaving a truncated catalog.
        tmp_output = args.output + ".tmp"
        with open(tmp_output, "w", encoding="utf-8") as f:
            f.write("{")
            for index, (key, value) in enumerate(out.items()):
                if index:
                    f.write(",")
                f.write("\\n  ")
                json.dump(key, f)
                f.write(": ")
                json.dump(value, f)
            f.write(',\\n  "functions": [')
            for index, address in enumerate(func_addrs):
                if index:
                    f.write(",")
                json.dump(_func_to_dict(functions[address], full=args.full), f,
                          separators=(",", ":"))
            f.write("\\n  ]\\n}\\n")
        os.replace(tmp_output, args.output)
        print(f"[*] Wrote {args.output} ({os.path.getsize(args.output):,} bytes)")
'''
    source = source[:start] + new_block + source[end:]
    return "# DS2 low-memory patch v1\n" + source


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("disassembler", type=Path)
    args = parser.parse_args()
    path = args.disassembler
    if not path.is_file():
        parser.error(f"disassembler not found: {path}")
    original = path.read_text(encoding="utf-8")
    updated = patch(original)
    if updated != original:
        tmp = path.with_suffix(path.suffix + ".ds2tmp")
        tmp.write_text(updated, encoding="utf-8", newline="\n")
        tmp.replace(path)
        print(f"Applied DS2 low-memory patch to {path}")
    else:
        print(f"DS2 low-memory patch already present in {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
