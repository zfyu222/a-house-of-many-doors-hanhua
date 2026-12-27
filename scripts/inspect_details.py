"""Inspect DialogueButtonPressedChallenge, SaveGame, oInventories_Create_0, and concatenation templates."""
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from gm_tools import GMDataWin

gm = GMDataWin()

def dump_strings(cname, limit=40):
    e = gm.code_by_name[cname]
    print(f"\n=== {cname} (len={e['length']}) ===")
    cnt = 0
    insns = list(gm.iter_instructions(e))
    for i, ins in enumerate(insns):
        if ins["op"] == 0xC0 and ins["t1"] == 6:
            nxt = gm.format_ins(insns[i+1]) if i+1 < len(insns) else ""
            nxt2 = gm.format_ins(insns[i+2]) if i+2 < len(insns) else ""
            if cnt < limit:
                print(f"  +{ins['rel']:04X}: {ins['val']!r:55s} -> {nxt} | {nxt2}")
            cnt += 1
    print(f"  (total strings: {cnt})")

dump_strings("gml_Script_DialogueButtonPressedChallenge", 35)
dump_strings("gml_Object_oInventories_Create_0", 35)
dump_strings("gml_Script_WrittenPoemEvent", 40)

# Check what SaveGame writes (actual variable names written via file_text_write_string)
print("\n=== SaveGame: variables written via file_text_write_string ===")
e = gm.code_by_name["gml_Script_SaveGame"]
insns = list(gm.iter_instructions(e))
# file_text_write_string(file, str) -> arg1 pushed first, then arg0 (SaveFile), then Call
written_non_lit = Counter()
for i, ins in enumerate(insns):
    if ins["op"] == 0xD9 and ins["func"] == "file_text_write_string":
        # look back past SaveFile push
        if i >= 2:
            # Find the instruction right before pushing SaveFile (which is i-1)
            prev = insns[i-2]
            if prev["op"] == 0x07 and i >= 3:
                prev = insns[i-3]
            if prev["op"] != 0xC0 or prev["t1"] != 6:
                written_non_lit[gm.format_ins(prev).split(": ", 1)[1]] += 1
for k, v in written_non_lit.most_common(40):
    print(f"  {k:55s}: {v}")
