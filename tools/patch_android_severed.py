"""Apply DS2-specific lifted-code patches using instruction addresses, not AOT file numbers."""
from pathlib import Path
import re
import sys

generated = Path(sys.argv[1]).resolve()
sources = sorted(generated.rglob("functions_*.c"))
if not sources:
    raise ValueError(f"No lifted C translation units found under {generated}")


def locate_unique(needle: str, label: str):
    hits = []
    for path in sources:
        text = path.read_text(encoding="utf8")
        count = text.count(needle)
        if count:
            hits.append((path, text, count))
    total = sum(item[2] for item in hits)
    if total != 1:
        sample = ", ".join(f"{p.relative_to(generated)}={n}" for p, _, n in hits[:8])
        raise ValueError(f"{label}: expected one instruction anchor, found {total}; {sample}")
    return hits[0][0], hits[0][1]


def insert_before(needle: str, insertion: str, label: str):
    existing = sum(path.read_text(encoding="utf8").count(insertion) for path in sources)
    if existing == 1:
        return
    if existing > 1:
        raise ValueError(f"{label}: duplicate patched instruction block ({existing})")
    path, text = locate_unique(needle, label)
    path.write_text(text.replace(needle, insertion + needle, 1), encoding="utf8", newline="")


# Register the optional episode immediately before the known POP EDI instruction.
episode_re = re.compile(
    r"^[ \t]*edi\s*=\s*POP32_VAL\(esp\);[^\n]*0x00AA0CA7[^\n]*$",
    re.MULTILINE,
)
episode_hits = []
for path in sources:
    text = path.read_text(encoding="utf8")
    matches = list(episode_re.finditer(text))
    episode_hits.extend((path, text, match.group(0)) for match in matches)
if len(episode_hits) != 1:
    raise ValueError(
        "DS2 episode registration: expected one POP EDI anchor at 0x00AA0CA7, "
        f"found {len(episode_hits)} across {len(sources)} lifted units"
    )
path, text, anchor = episode_hits[0]
episode = """    /* DS2 Android: original AddEpisode copies all five strings. */
    {
        extern int ds2_episode_args(uint32_t *args);
        extern void ds2_episode_done(uint32_t *args, uint32_t count);
        extern void sub_00A93520(void);
        uint32_t episode[5];
        if (MEM32(esi + 0x984) == 1 && ds2_episode_args(episode)) {
            PUSH32(esp, 0u);
            PUSH32(esp, 0u);
            PUSH32(esp, 0u);
            PUSH32(esp, episode[4]);
            PUSH32(esp, episode[3]);
            PUSH32(esp, episode[2]);
            PUSH32(esp, episode[1]);
            PUSH32(esp, episode[0]);
            ecx = esi;
            RECOMP_CALL(sub_00A93520);
            RECOMP_FLAGS_IN();
            ds2_episode_done(episode, MEM32(esi + 0x984));
        }
    }
"""
if episode not in text:
    text = text.replace(anchor, episode + anchor, 1)
    path.write_text(text, encoding="utf8", newline="")

# Only FE66 and the opening logo. Preserve the movie player's cleanup path.
for address, first, code in [
    ("0071C500", "    PUSH32(esp, esi); /* 0x0071C500: push esi */", """    {
        extern int ds2_skip_intro;
        if (ds2_skip_intro && SMEM32(esp + 4) == 0x46453636u) {
            eax = 0;
            RECOMP_FLAGS_OUT(); esp += 8; RECOMP_REGS_OUT(); return;
        }
    }
"""),
    ("013C5960", "    _flag_a = (uint32_t)(esp); _flag_b = (uint32_t)(0x10u);", """    {
        extern uint32_t ds2_intro_movie(uint32_t movie);
        SMEM32(esp + 4) = ds2_intro_movie(SMEM32(esp + 4));
    }
"""),
]:
    anchor = f"L_{address}:\n" + first
    patched = f"L_{address}:\n" + code + first
    hits = []
    patched_count = 0
    for source_path in sources:
        source_text = source_path.read_text(encoding="utf8")
        patched_count += source_text.count(patched)
        count = source_text.count(anchor)
        if count:
            hits.append((source_path, source_text, count))
    if patched_count == 1:
        continue
    if patched_count > 1:
        raise ValueError(f"DS2 intro patch {address}: duplicate patched instruction block")
    total = sum(item[2] for item in hits)
    if total != 1:
        sample = ", ".join(f"{p.relative_to(generated)}={n}" for p, _, n in hits[:8])
        raise ValueError(f"DS2 intro patch {address}: expected one anchor, found {total}; {sample}")
    source_path, source_text, _ = hits[0]
    source_path.write_text(source_text.replace(anchor, patched, 1), encoding="utf8", newline="")

# Preserve rapid direction changes in the current input-history time slot.
controller_anchor = (
    "    /* cmp edi, MEM32(eax + esi + 0x58) */ "
    "/* 0x0077E280: cmp edi, dword ptr [eax + esi + 0x58] */"
)
history = """    {
        extern int ds2_fix_input_history;
        if (ds2_fix_input_history && ecx < 16u &&
            MEM32(eax + esi + 0x5C) == ebx && MEM32(eax + esi + 0x60) < 33u)
            MEM32(eax + esi + 0x58) = edi;
    }
"""
insert_before(controller_anchor, history + controller_anchor, "DS2 controller input-history patch")
controller_path, controller_text = locate_unique(
    "0x0077E292: add dword ptr [ecx + esi], edx", "DS2 controller history continuation"
)
print(
    "DS2 lifted-code patches verified: "
    f"{len(sources)} translation units; episode, intro and controller anchors resolved"
)
