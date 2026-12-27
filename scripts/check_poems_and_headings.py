"""Check poem generator structure, split-heading pairing, and oInventories_Create_0 columns."""
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from gm_tools import GMDataWin

gm = GMDataWin()

for name in ["gml_Script_GenerateTitleSingularNounSynonym", "gml_Script_RhymeWordDatabase", "gml_Script_OldFriendEvent"]:
    e = gm.code_by_name[name]
    print(f"\n=== {name} (len={e['length']}) ===")
    for i, ins in enumerate(gm.iter_instructions(e)):
        if i >= 55:
            break
        print("  " + gm.format_ins(ins))

# Verify pairing of DialogueHeadingFirstLetter and DialogueHeadingRest
print("\n=== HEADING PAIRING CHECK ===")
paired = 0
unpaired_first = 0
unpaired_rest = 0
weird_examples = []
for e in gm.code_entries:
    insns = list(gm.iter_instructions(e))
    calls = []
    for idx, ins in enumerate(insns):
        if ins["op"] == 0xD9 and ins["func"] in ("DialogueHeadingFirstLetter", "DialogueHeadingRest"):
            # find preceding Push.s within 6 insns
            ps = None
            for back in range(1, 8):
                if idx - back >= 0 and insns[idx - back]["op"] == 0xC0 and insns[idx - back]["t1"] == 6:
                    ps = insns[idx - back]
                    break
            calls.append((idx, ins["func"], ps))
    i = 0
    while i < len(calls):
        idx, fn, ps = calls[i]
        if fn == "DialogueHeadingFirstLetter" and i + 1 < len(calls) and calls[i + 1][1] == "DialogueHeadingRest":
            ps2 = calls[i + 1][2]
            if ps is not None and ps2 is not None:
                paired += 1
            else:
                if len(weird_examples) < 10:
                    weird_examples.append((e["name"], ps["val"] if ps else None, ps2["val"] if ps2 else None))
            i += 2
        else:
            if fn == "DialogueHeadingFirstLetter":
                unpaired_first += 1
            else:
                unpaired_rest += 1
            if len(weird_examples) < 10:
                weird_examples.append((e["name"], fn, ps["val"] if ps else None))
            i += 1

print(f"Paired literal headings: {paired}, unpaired_first: {unpaired_first}, unpaired_rest: {unpaired_rest}")
print(f"Weird examples: {weird_examples[:10]}")
