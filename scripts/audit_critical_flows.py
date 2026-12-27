"""Audit critical data flows: CMP variables, string_pos, small VARs, and inventory/poem structures."""
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from gm_tools import GMDataWin
from analyze_strings import analyze_code_entry

gm = GMDataWin()
d = json.loads(Path(r"D:\StaticHanHua\Projects\a-house-of-many-doors\Analysis\string_consumers.json").read_text(encoding="utf-8"))

# 1. All CMP variables
cmp_vars = Counter()
for k, v in d.items():
    if k.startswith("CMP("):
        # e.g. CMP(==):var:DialogueScreen
        parts = k.split(":", 2)
        target = parts[2] if len(parts) == 3 else k
        cmp_vars[target] += v["count"]

print("=== ALL CMP TARGETS (compared with string literals) ===")
for k, cnt in cmp_vars.most_common():
    var_bucket = d.get(f"VAR:{k}") or d.get(f"VAR_ARR:{k}")
    vcnt = var_bucket["count"] if var_bucket else 0
    vsamp = var_bucket["samples"][:3] if var_bucket else []
    print(f"  {k:40s} cmp={cnt:5d} assign={vcnt:5d} ex={vsamp}")

# 2. Check string_pos callers
print("\n=== string_pos[0] CALLERS ===")
sp = d.get("CALL:string_pos[0]", {})
print(f"  count={sp.get('count')}, unique={sp.get('unique')}, scripts={sp.get('scripts')}")
print(f"  samples={sp.get('samples')}")

# 3. Check ALL small VAR buckets (count < 5) that look like UI/text
small_vars = [(k, v) for k, v in d.items() if k.startswith("VAR") and v["count"] < 5]
print(f"\n=== SMALL VAR BUCKETS (<5): total={len(small_vars)}, Push.s={sum(v['count'] for _, v in small_vars)} ===")
for k, v in sorted(small_vars, key=lambda kv: -kv[1]["count"]):
    samps = v["samples"]
    # Print everything that isn't empty string
    if any(s.strip() for s in samps):
        ex = [s[:65] for s in samps[:2]]
        print(f"  {v['count']:2d} {k:48s} {ex}")
