"""Check CMP values per variable (empty-only vs keyword), plus oInventories_Create_0 and hybrid display counts."""
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from gm_tools import GMDataWin
from analyze_strings import analyze_code_entry

gm = GMDataWin()

# Collect exact string literals compared against each variable
cmp_values = defaultdict(set)
for entry in gm.code_entries:
    for r in analyze_code_entry(gm, entry):
        for c in r["consumers"]:
            if c.startswith("CMP(") and ":var:" in c:
                vname = c.split(":var:", 1)[1]
                cmp_values[vname].add(r["text"])

empty_only = []
keyword_cmp = []
for v, vals in sorted(cmp_values.items()):
    non_empty = {x for x in vals if x != ""}
    if not non_empty:
        empty_only.append(v)
    else:
        keyword_cmp.append((v, sorted(non_empty)[:6], len(non_empty)))

print(f"CMP vars compared ONLY to empty string ({len(empty_only)}):")
print(" ", empty_only)
print(f"\nCMP vars compared to non-empty keywords ({len(keyword_cmp)}):")
for v, samp, cnt in keyword_cmp:
    print(f"  {v:35s} ({cnt:3d} vals): {samp}")

# Check oInventories_Create_0 array string samples
print("\n=== oInventories_Create_0 VAR_ARR buckets ===")
e = gm.code_by_name["gml_Object_oInventories_Create_0"]
inv_vars = defaultdict(list)
for r in analyze_code_entry(gm, e):
    for c in r["consumers"]:
        if c.startswith("VAR_ARR:"):
            inv_vars[c].append(r["text"])
for k, vals in sorted(inv_vars.items()):
    non_e = [x for x in vals if x.strip()]
    print(f"  {k:35s}: total={len(vals):4d}, non_empty={len(non_e):4d}, samples={non_e[:4]}")
