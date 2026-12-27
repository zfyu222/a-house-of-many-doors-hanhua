import json
from pathlib import Path

d = json.loads(Path(r"D:\StaticHanHua\Projects\a-house-of-many-doors\Analysis\string_consumers.json").read_text(encoding="utf-8"))
u = d.get("UNCONSUMED", {})
print(f"UNCONSUMED: count={u.get('count', 0)}, samples={u.get('samples', [])[:5]}")

print("\n=== ALL CALL BUCKETS ===")
for k, v in d.items():
    if k.startswith("CALL:"):
        ex = [s[:60] for s in v["samples"][:2]]
        print(f"{v['count']:6d} {v['unique']:5d}  {k:58s} {ex}")

print("\n=== ALL VAR BUCKETS (count >= 5) ===")
for k, v in d.items():
    if k.startswith("VAR") and v["count"] >= 5:
        ex = [s[:60] for s in v["samples"][:2]]
        print(f"{v['count']:6d} {v['unique']:5d}  {k:58s} {ex}")

print("\n=== OTHER BUCKETS (not CALL/VAR/CMP) ===")
for k, v in d.items():
    if not k.startswith(("CALL:", "VAR", "CMP")):
        ex = [s[:60] for s in v["samples"][:2]]
        print(f"{v['count']:6d} {v['unique']:5d}  {k:58s} {ex}")
