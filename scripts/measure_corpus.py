"""Measure exact translatable string counts by category and script."""
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from gm_tools import GMDataWin
from analyze_strings import analyze_code_entry

gm = GMDataWin()

# Classify every CALL bucket and VAR bucket
DISPLAY_CALLS = {
    "CALL:DialogueText[0]",
    "CALL:DialogueButtonPressedNew[0]",
    "CALL:DialogueButtonPressedNew[1]",
    "CALL:DialogueButtonPressedNew[2]",
    "CALL:ChallengeText[0]",
    "CALL:DialogueHeadingFirstLetter[0]",
    "CALL:DialogueHeadingRest[0]",
    "CALL:DialogueButtonPressedChallenge[0]",
    "CALL:DialogueButtonPressedChallenge[1]",
    "CALL:CrewSpeechText[0]",
    "CALL:CrewSpeechText[2]",
    "CALL:DialogueButtonPressedNewNeedsCargoItem[0]",
    "CALL:DialogueButtonPressedNewNeedsCargoItem[1]",
    "CALL:DialogueButtonPressedNewNeedsCargoItem[2]",
    "CALL:DialogueButtonPressedNewNeedsMoney[0]",
    "CALL:DialogueButtonPressedNewNeedsMoney[1]",
    "CALL:DialogueButtonPressedNewNeedsMoney[2]",
    "CALL:DialogueButtonPressedNewNeedsInformationItem[0]",
    "CALL:DialogueButtonPressedNewNeedsInformationItem[1]",
    "CALL:DialogueButtonPressedNewNeedsInformationItem[2]",
    "CALL:DialogueButtonPressedNewNeedsExperienceItem[0]",
    "CALL:DialogueButtonPressedNewNeedsExperienceItem[1]",
    "CALL:DialogueButtonPressedNewNeedsExperienceItem[2]",
    "CALL:DialogueButtonPressedNewNeedsRelationshipsItem[0]",
    "CALL:DialogueButtonPressedNewNeedsRelationshipsItem[1]",
    "CALL:DialogueButtonPressedNewNeedsRelationshipsItem[2]",
    "CALL:DialogueButtonPressedNewNeedsScrutinyItem[0]",
    "CALL:DialogueButtonPressedNewNeedsScrutinyItem[1]",
    "CALL:DialogueButtonPressedNewNeedsScrutinyItem[2]",
    "CALL:DialogueButtonPressedNewNeedsDistinctionsItem[0]",
    "CALL:DialogueButtonPressedNewNeedsDistinctionsItem[1]",
    "CALL:DialogueButtonPressedNewNeedsDistinctionsItem[2]",
    "CALL:DialogueButtonPressedChallengeAndMultipleItems[0]",
    "CALL:DialogueButtonPressedChallengeAndMultipleItems[1]",
    "CALL:DialogueButtonPressedChallengeAndNeedsMoney[0]",
    "CALL:DialogueButtonPressedChallengeAndNeedsMoney[1]",
    "CALL:DialogueButtonPressedChallengeAndMultipleItemsWithSecondSentence[0]",
    "CALL:DialogueButtonPressedChallengeAndMultipleItemsWithSecondSentence[1]",
    "CALL:DialogueButtonPressedChallengeAndMultipleItemsWithSecondSentence[2]",
    "CALL:DialogueButtonPressedInMurmurholdAndSomethingScaryHappens[0]",
    "CALL:DialogueButtonPressedInMurmurholdAndSomethingScaryHappens[1]",
    "CALL:DialogueButtonPressedInMurmurholdAndSomethingScaryHappens[2]",
    "CALL:UpdateCombatLogWith[0]",
    "CALL:ChangeConcernsDescription[1]",
    "CALL:ChangeConcerns2Description[1]",
    "CALL:draw_text[2]",
    "CALL:draw_text_ext[2]",
    "CALL:draw_text_outline[2]",
    "CALL:DisplayFirstItem[2]",
    "CALL:DisplaySecondItem[2]",
    "CALL:DisplayThirdItem[2]",
    "CALL:DisplayFourthItem[2]",
    "CALL:DisplayFifthItem[2]",
    "CALL:DisplaySixthItem[2]",
    "CALL:DisplayFuelItem[0]",
    "CALL:DisplaySixthBoxcarItem[0]",
    "CALL:DisplayEngineUpgradeItem[2]",
    "CALL:DisplaySecondEngineUpgradeItem[2]",
    "CALL:DisplayThirdEngineUpgradeItem[2]",
    "CALL:DisplayFourthEngineUpgradeItem[2]",
    "CALL:JournalText[0]",
    "CALL:DrawFirstShopButton[0]",
    "CALL:DrawFirstShopButton[1]",
    "CALL:DrawSecondShopButton[0]",
    "CALL:DrawSecondShopButton[1]",
    "CALL:DrawThirdShopButton[0]",
    "CALL:DrawThirdShopButton[1]",
    "CALL:DrawFourthShopButton[0]",
    "CALL:DrawFourthShopButton[1]",
    "CALL:DrawFifthShopButton[0]",
    "CALL:DrawFifthShopButton[1]",
    "CALL:DialogueTextNextButton[0]",
    "CALL:EpitaphText[0]",
    "CALL:RectangleButtonPressed[0]",
    "CALL:OptionsRectangleButtonPressed[0]",
    "CALL:KeyRebindingRectangleButtonPressed[0]",
    "CALL:TutorialTooltip[2]",
    "CALL:DialogueButtonPressedSidebar[0]",
    "CALL:DrawTextAndUpdateCurrentY[0]",
    "CALL:OldFriendEvent[0]",
    "CALL:OldFriendEvent[1]",
    "CALL:DreamProgressEvent[0]",
    "CALL:DreamProgressEvent[1]",
    "CALL:HighRepMycenaEvent[0]",
    "CALL:HighRepMycenaEvent[1]",
    "CALL:ElderMycenaVillage[0]",
    "CALL:ElderMycenaVillage[1]",
    "CALL:MothCityEvent[0]",
    "CALL:MothCityEvent[1]",
    "CALL:PoemExtractText[0]",
    "CALL:CreateSceneryInteraction[0]",
}

# Check all records
cat_counts = Counter()
cat_uniques = defaultdict(set)
cat_words = Counter()

POEM_SCRIPTS = {"gml_Script_DecideTitleWords", "gml_Script_DecidePoemTitle", "gml_Script_RhymeWordDatabase"}
NAMEGEN_SCRIPTS = {"gml_Script_RandomlySelectedNewCrewmember"}  # let's check which scripts have ManFirstName etc.

namegen_scripts = set()
for entry in gm.code_entries:
    recs = analyze_code_entry(gm, entry)
    for r in recs:
        txt = r["text"]
        if not txt or not txt.strip():
            continue
        cs = r["consumers"]
        # Check if any consumer is display call
        disp_call = [c for c in cs if c in DISPLAY_CALLS]
        if disp_call:
            k = disp_call[0]
            if "HeadingFirstLetter" in k or "HeadingRest" in k:
                grp = "headings_raw"
            else:
                grp = "display_calls"
            cat_counts[grp] += 1
            cat_uniques[grp].add(txt)
            cat_words[grp] += len(txt.split())
        elif entry["name"] in POEM_SCRIPTS:
            if any(c.startswith("VAR") for c in cs):
                cat_counts["poem_tables"] += 1
                cat_uniques["poem_tables"].add(txt)
                cat_words["poem_tables"] += len(txt.split())
        elif any(c.startswith("VAR") for c in cs):
            # Check if namegen var
            v = [c for c in cs if c.startswith("VAR")][0]
            if any(p in v for p in ["FirstName", "LastName", "MycenaSyllable", "CarcharNickname", "AdjectiveName", "LocationName", "NickName", "NounName"]):
                namegen_scripts.add(entry["name"])
                cat_counts["namegen_tables"] += 1
                cat_uniques["namegen_tables"].add(txt)
                cat_words["namegen_tables"] += len(txt.split())
            else:
                cat_counts["other_vars"] += 1
                cat_uniques["other_vars"].add(txt)
                cat_words["other_vars"] += len(txt.split())

print("=== CATEGORY STATS (non-empty strings) ===")
for grp in ["display_calls", "headings_raw", "other_vars", "poem_tables", "namegen_tables"]:
    print(f"  {grp:18s}: occ={cat_counts[grp]:7,}  unique={len(cat_uniques[grp]):6,}  words(occ)={cat_words[grp]:9,}  words(uniq)={sum(len(s.split()) for s in cat_uniques[grp]):8,}")
print(f"Namegen scripts: {sorted(namegen_scripts)}")
