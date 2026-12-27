"""Inspect SaveGame string writes, DialogueButtonPressedChallenge, DecideTitleWords, and CargoItems."""
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from gm_tools import GMDataWin

gm = GMDataWin()

# 1. What variables are written to save file in SaveGame?
print("=== SaveGame: variables passed to file_text_write_string ===")
sg = gm.code_by_name["gml_Script_SaveGame"]
insns = list(gm.iter_instructions(sg))
written_vars = Counter()
for i, ins in enumerate(insns):
    if ins["op"] == 0xD9 and ins["func"] == "file_text_write_string":
        # arg1 is value written, arg0 is file handle; check previous few instructions for var push
        prev_vars = [insns[j]["var"][0] for j in range(max(0, i-6), i) if "var" in insns[j]]
        if prev_vars:
            written_vars[prev_vars[-1]] += 1
for k, v in written_vars.most_common(40):
    print(f"  {k:40s}: {v}")

# 2. Check DialogueButtonPressedChallenge first 65 insns
print("\n=== DialogueButtonPressedChallenge (first 65 insns) ===")
e = gm.code_by_name["gml_Script_DialogueButtonPressedChallenge"]
for i, ins in enumerate(gm.iter_instructions(e)):
    if i >= 65:
        break
    print("  " + gm.format_ins(ins))

# 3. Check DecideTitleWords first 65 insns
print("\n=== DecideTitleWords (first 65 insns) ===")
e = gm.code_by_name["gml_Script_DecideTitleWords"]
for i, ins in enumerate(gm.iter_instructions(e)):
    if i >= 65:
        break
    print("  " + gm.format_ins(ins))

# 4. Check where CargoItems / RelationshipsItems / InformationItems are read
print("\n=== Scripts referencing CargoItems or RelationshipsItems ===")
for arr_name in ["CargoItems", "RelationshipsItems", "DistinctionsItems", "ConcernsItems", "InformationItems", "ExperiencesItems", "ReputationItems", "ScrutinyItems"]:
    refs = []
    for e in gm.code_entries:
        for ins in gm.iter_instructions(e):
            if "var" in ins and ins["var"][0] == arr_name:
                refs.append(e["name"])
                break
    print(f"  {arr_name:25s}: {refs[:10]} (total {len(refs)})")
