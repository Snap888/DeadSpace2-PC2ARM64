#!/usr/bin/env python3
"""Regression tests for DS2 AOT patch discovery across generated module directories."""
from pathlib import Path
import subprocess
import sys
import tempfile

SCRIPT = Path(__file__).with_name("patch_android_severed.py")


def run(root: Path):
    return subprocess.run(
        [sys.executable, str(SCRIPT), str(root)],
        text=True, capture_output=True, check=False,
    )


def main():
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp) / "generated"
        (root / "module_a").mkdir(parents=True)
        (root / "module_b").mkdir()
        (root / "module_c").mkdir()
        episode = root / "module_a" / "functions_0999.c"
        intro_fe = root / "module_b" / "functions_0001.c"
        intro_logo = root / "module_b" / "functions_0002.c"
        controller = root / "module_c" / "functions_0003.c"

        episode.write_text(
            "void sub_00AA09E0(void) {\n"
            "    edi = POP32_VAL(esp); /* 0x00AA0CA7: pop edi */\n"
            "}\n", encoding="utf8"
        )
        intro_fe.write_text(
            "void sub_fe(void) {\n"
            "L_0071C500:\n"
            "    PUSH32(esp, esi); /* 0x0071C500: push esi */\n"
            "}\n", encoding="utf8"
        )
        intro_logo.write_text(
            "void sub_logo(void) {\n"
            "L_013C5960:\n"
            "    _flag_a = (uint32_t)(esp); _flag_b = (uint32_t)(0x10u);\n"
            "}\n", encoding="utf8"
        )
        controller.write_text(
            "void sub_controller(void) {\n"
            "    /* cmp edi, MEM32(eax + esi + 0x58) */ "
            "/* 0x0077E280: cmp edi, dword ptr [eax + esi + 0x58] */\n"
            "    /* 0x0077E292: add dword ptr [ecx + esi], edx */\n"
            "}\n", encoding="utf8"
        )

        result = run(root)
        assert result.returncode == 0, result.stdout + result.stderr
        a = episode.read_text(encoding="utf8")
        b = intro_fe.read_text(encoding="utf8")
        c = intro_logo.read_text(encoding="utf8")
        d = controller.read_text(encoding="utf8")
        assert a.index("ds2_episode_args") < a.index("0x00AA0CA7")
        assert b.index("L_0071C500:") < b.index("ds2_skip_intro") < b.index("PUSH32")
        assert c.index("L_013C5960:") < c.index("ds2_intro_movie") < c.index("_flag_a")
        assert d.index("ds2_fix_input_history") < d.index("0x0077E280")
        before = {p: p.read_bytes() for p in (episode, intro_fe, intro_logo, controller)}
        again = run(root)
        assert again.returncode == 0, again.stdout + again.stderr
        assert before == {p: p.read_bytes() for p in before}, "patcher must be idempotent"

    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp) / "generated"
        root.mkdir()
        result = run(root)
        assert result.returncode != 0
        assert "No lifted C translation units" in result.stderr

    print("patch_android_severed regression tests passed")


if __name__ == "__main__":
    main()
