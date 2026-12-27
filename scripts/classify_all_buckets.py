"""Exhaustive classification check of every CALL and VAR bucket, plus ROOM/OBJT/external text check."""
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from gm_tools import GMDataWin
from analyze_strings import analyze_code_entry

gm = GMDataWin()
d = json.loads(Path(r"D:\StaticHanHua\Projects\a-house-of-many-doors\Analysis\string_consumers.json").read_text(encoding="utf-8"))

# Build set of all variables ever compared in CMP
cmp_vars = set()
for k in d:
    if k.startswith("CMP("):
        parts = k.split(":", 2)
        if len(parts) == 3 and parts[1] == "var":
            cmp_vars.add(parts[2])

print(f"Total CMP-compared variables: {len(cmp_vars)}")

# Check which VAR buckets have NO CMP and have letters in their samples
# Also check which VAR buckets HAVE CMP and might ALSO be displayed!
pure_display_vars = []
hybrid_vars = []
pure_internal_vars = []

# Known internal-only patterns (filenames, states, flags, keys)
INTERNAL_VAR_EXACT = {
    "DialogueScreen", "MiscellaneousScreen", "PreviousScreen", "BoxMode", "Mode",
    "FileSelected", "RoomToLoad", "RoomType", "PlayerSpawn", "NeutralSpawn",
    "SideOfCityEntered", "TeleportTo", "Region", "MissileState", "TurnType",
    "DamageType", "TypeOfExplosion", "TypeOfEnemy", "TypeOfScenery",
    "TypeOfCombatNPC", "CombatNPC", "OSType", "LinuxMode", "LastClicked",
    "ReturningExpeditionStory", "CrewNumbersAndAppearanceArray",
    "FlashingUnderscore", "keyboard_string", "file", "_key", "type",
    "SavingTestString", "message_draw", "PlayerNameInput", "NameArgumentArray",
    "EnemySpecies", "IconCategory", "ChallengeType", "AffectedPerson",
    "CrewChoice", "RelevantGod", "AttackingPlayerName",
    # These are compared AND used in logic/saves -> hybrid (keep English in RAM, translate at display!)
}

for k, v in sorted(d.items(), key=lambda kv: -kv[1]["count"]):
    if not k.startswith("VAR"):
        continue
    vname = k.split(":", 1)[1]
    has_letters = any(re.search(r"[A-Za-z]", s) for s in v["samples"])
    if not has_letters:
        continue
    if vname in INTERNAL_VAR_EXACT:
        pure_internal_vars.append((k, v))
    elif vname in cmp_vars:
        hybrid_vars.append((k, v))
    else:
        pure_display_vars.append((k, v))

print(f"\nPure display VAR buckets (not in CMP): {len(pure_display_vars)}, total Push.s={sum(v['count'] for _, v in pure_display_vars):,}")
print(f"Hybrid VAR buckets (in CMP, not pure internal): {len(hybrid_vars)}, total Push.s={sum(v['count'] for _, v in hybrid_vars):,}")
print("\n=== ALL HYBRID VAR BUCKETS (need display-time map or careful handling) ===")
for k, v in hybrid_vars:
    print(f"  {v['count']:5d} {v['unique']:4d}  {k:45s} {v['samples'][:3]}")

# Check if any pure_display_vars look internal (e.g. CamelCase identifiers without spaces)
print("\n=== SUSPICIOUS PURE DISPLAY VARS (no spaces in any sample) ===")
for k, v in pure_display_vars:
    if not any(" " in s for s in v["samples"]):
        if not any(p in k for p in ["FirstName", "LastName", "MycenaSyllable", "CarcharNickname", "Synonym", "RhymeWord", "Title", "NickName", "NounName", "AdjectiveName", "LocationName", "Name"]):
            print(f"  {v['count']:5d} {v['unique']:4d}  {k:45s} {v['samples'][:4]}")
