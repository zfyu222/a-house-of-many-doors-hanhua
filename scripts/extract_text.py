"""Extract all player-visible text from A House of Many Doors (GameMaker: Studio 1.4 data.win).

Produces:
  - a-house-of-many-doors_text.csv            (single-column CSV via export_occurrences)
  - a-house-of-many-doors_text.mapping.json   (occurrence identity mapping)
  - a-house-of-many-doors_text.context.json   (per-ordinal group/speaker/resource/scene/note)
  - Analysis/data_win_patch_map.json          (exact bytecode patch instructions per resource locator)
"""
import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, r"D:\StaticHanHua\Tools\localization")

from gm_tools import GMDataWin
from analyze_strings import analyze_code_entry
from workflow_resource_occurrences import export_occurrences

PROJECT_DIR = Path(r"D:\StaticHanHua\Projects\a-house-of-many-doors")
HAS_LETTER_RE = re.compile(r"[A-Za-z]")

# Pure display CALL consumers (excluding split-heading calls handled separately)
DISPLAY_CALLS = {
    "CALL:DialogueText[0]": ("dialogue", "对话正文"),
    "CALL:DialogueButtonPressedNew[0]": ("choice_title", "选项标题"),
    "CALL:DialogueButtonPressedNew[1]": ("choice_desc", "选项描述"),
    "CALL:DialogueButtonPressedNew[2]": ("choice_mech", "选项机制提示/条件"),
    "CALL:ChallengeText[0]": ("notification", "结果/获得/失去提示"),
    "CALL:DialogueButtonPressedChallenge[0]": ("choice_title", "检定选项标题"),
    "CALL:DialogueButtonPressedChallenge[1]": ("choice_desc", "检定选项描述"),
    "CALL:CrewSpeechText[0]": ("speaker_label", "船员/NPC说话人名称"),
    "CALL:CrewSpeechText[2]": ("crew_speech", "船员/NPC对话台词"),
    "CALL:DialogueButtonPressedNewNeedsCargoItem[0]": ("choice_title", "需货物选项标题"),
    "CALL:DialogueButtonPressedNewNeedsCargoItem[1]": ("choice_desc", "需货物选项描述"),
    "CALL:DialogueButtonPressedNewNeedsCargoItem[2]": ("choice_mech", "需货物选项机制提示"),
    "CALL:DialogueButtonPressedNewNeedsMoney[0]": ("choice_title", "需金钱选项标题"),
    "CALL:DialogueButtonPressedNewNeedsMoney[1]": ("choice_desc", "需金钱选项描述"),
    "CALL:DialogueButtonPressedNewNeedsMoney[2]": ("choice_mech", "需金钱选项机制提示"),
    "CALL:DialogueButtonPressedNewNeedsInformationItem[0]": ("choice_title", "需情报选项标题"),
    "CALL:DialogueButtonPressedNewNeedsInformationItem[1]": ("choice_desc", "需情报选项描述"),
    "CALL:DialogueButtonPressedNewNeedsInformationItem[2]": ("choice_mech", "需情报选项机制提示"),
    "CALL:DialogueButtonPressedNewNeedsExperienceItem[0]": ("choice_title", "需经历选项标题"),
    "CALL:DialogueButtonPressedNewNeedsExperienceItem[1]": ("choice_desc", "需经历选项描述"),
    "CALL:DialogueButtonPressedNewNeedsExperienceItem[2]": ("choice_mech", "需经历选项机制提示"),
    "CALL:DialogueButtonPressedNewNeedsRelationshipsItem[0]": ("choice_title", "需关系选项标题"),
    "CALL:DialogueButtonPressedNewNeedsRelationshipsItem[1]": ("choice_desc", "需关系选项描述"),
    "CALL:DialogueButtonPressedNewNeedsRelationshipsItem[2]": ("choice_mech", "需关系选项机制提示"),
    "CALL:DialogueButtonPressedNewNeedsScrutinyItem[0]": ("choice_title", "需神明注视选项标题"),
    "CALL:DialogueButtonPressedNewNeedsScrutinyItem[1]": ("choice_desc", "需神明注视选项描述"),
    "CALL:DialogueButtonPressedNewNeedsScrutinyItem[2]": ("choice_mech", "需神明注视选项机制提示"),
    "CALL:DialogueButtonPressedNewNeedsDistinctionsItem[0]": ("choice_title", "需履历选项标题"),
    "CALL:DialogueButtonPressedNewNeedsDistinctionsItem[1]": ("choice_desc", "需履历选项描述"),
    "CALL:DialogueButtonPressedNewNeedsDistinctionsItem[2]": ("choice_mech", "需履历选项机制提示"),
    "CALL:DialogueButtonPressedChallengeAndMultipleItems[0]": ("choice_title", "多条件检定选项标题"),
    "CALL:DialogueButtonPressedChallengeAndMultipleItems[1]": ("choice_desc", "多条件检定选项描述"),
    "CALL:DialogueButtonPressedChallengeAndNeedsMoney[0]": ("choice_title", "金钱检定选项标题"),
    "CALL:DialogueButtonPressedChallengeAndNeedsMoney[1]": ("choice_desc", "金钱检定选项描述"),
    "CALL:DialogueButtonPressedChallengeAndMultipleItemsWithSecondSentence[0]": ("choice_title", "多条件检定选项标题"),
    "CALL:DialogueButtonPressedChallengeAndMultipleItemsWithSecondSentence[1]": ("choice_desc", "多条件检定选项描述"),
    "CALL:DialogueButtonPressedChallengeAndMultipleItemsWithSecondSentence[2]": ("choice_mech", "多条件检定选项机制提示"),
    "CALL:DialogueButtonPressedInMurmurholdAndSomethingScaryHappens[0]": ("choice_title", "选项标题"),
    "CALL:DialogueButtonPressedInMurmurholdAndSomethingScaryHappens[1]": ("choice_desc", "选项描述"),
    "CALL:DialogueButtonPressedInMurmurholdAndSomethingScaryHappens[2]": ("choice_mech", "选项机制提示"),
    "CALL:UpdateCombatLogWith[0]": ("combat_log", "战斗日志"),
    "CALL:ChangeConcernsDescription[1]": ("journal", "关注事项(Concerns)描述更新"),
    "CALL:ChangeConcerns2Description[1]": ("journal", "关注事项2描述更新"),
    "CALL:draw_text[2]": ("ui_text", "界面直接绘制文本"),
    "CALL:draw_text_ext[2]": ("ui_text", "界面换行绘制文本"),
    "CALL:draw_text_outline[2]": ("ui_text", "界面描边绘制文本"),
    "CALL:DisplayFirstItem[2]": ("shop_desc", "商店第1项描述"),
    "CALL:DisplaySecondItem[2]": ("shop_desc", "商店第2项描述"),
    "CALL:DisplayThirdItem[2]": ("shop_desc", "商店第3项描述"),
    "CALL:DisplayFourthItem[2]": ("shop_desc", "商店第4项描述"),
    "CALL:DisplayFifthItem[2]": ("shop_desc", "商店第5项描述"),
    "CALL:DisplaySixthItem[2]": ("shop_desc", "商店第6项描述"),
    "CALL:DisplayFuelItem[0]": ("shop_desc", "燃料商店描述"),
    "CALL:DisplaySixthBoxcarItem[0]": ("shop_desc", "车厢升级描述"),
    "CALL:DisplayEngineUpgradeItem[2]": ("shop_desc", "引擎/武装升级描述"),
    "CALL:DisplaySecondEngineUpgradeItem[2]": ("shop_desc", "引擎/武装升级描述"),
    "CALL:DisplayThirdEngineUpgradeItem[2]": ("shop_desc", "引擎/武装升级描述"),
    "CALL:DisplayFourthEngineUpgradeItem[2]": ("shop_desc", "引擎/武装升级描述"),
    "CALL:JournalText[0]": ("journal", "日志文本"),
    "CALL:DrawFirstShopButton[0]": ("shop_title", "商店名称"),
    "CALL:DrawFirstShopButton[1]": ("shop_desc", "商店简介"),
    "CALL:DrawSecondShopButton[0]": ("shop_title", "商店名称"),
    "CALL:DrawSecondShopButton[1]": ("shop_desc", "商店简介"),
    "CALL:DrawThirdShopButton[0]": ("shop_title", "商店名称"),
    "CALL:DrawThirdShopButton[1]": ("shop_desc", "商店简介"),
    "CALL:DrawFourthShopButton[0]": ("shop_title", "商店名称"),
    "CALL:DrawFourthShopButton[1]": ("shop_desc", "商店简介"),
    "CALL:DrawFifthShopButton[0]": ("shop_title", "商店名称"),
    "CALL:DrawFifthShopButton[1]": ("shop_desc", "商店简介"),
    "CALL:DialogueTextNextButton[0]": ("dialogue", "对话分页正文"),
    "CALL:EpitaphText[0]": ("epitaph", "墓志铭文本"),
    "CALL:RectangleButtonPressed[0]": ("ui_button", "菜单按钮文本"),
    "CALL:OptionsRectangleButtonPressed[0]": ("ui_button", "设置项按钮文本"),
    "CALL:KeyRebindingRectangleButtonPressed[0]": ("ui_button", "改键设置文本"),
    "CALL:TutorialTooltip[2]": ("tutorial", "新手教程提示"),
    "CALL:DialogueButtonPressedSidebar[0]": ("ui_button", "侧边栏按钮文本"),
    "CALL:DrawTextAndUpdateCurrentY[0]": ("ui_text", "界面文本"),
    "CALL:PoemExtractText[0]": ("poem", "诗作节选文本"),
    "CALL:CreateSceneryInteraction[0]": ("scenery", "场景互动物名称"),
}

SPLIT_HEADING_PAIRS = {
    ("DialogueHeadingFirstLetter", "DialogueHeadingRest"),
}
SPLIT_HEADING_CALLERS = {
    "OldFriendEvent": (0, 1),
    "DreamProgressEvent": (0, 1),
    "HighRepMycenaEvent": (0, 1),
    "ElderMycenaVillage": (0, 1),
    "MothCityEvent": (0, 1),
}

# Pure internal / logic-only variables (NEVER translate in bytecode)
INTERNAL_VARS = {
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
    "CurrentGuardCaptain", "CurrentChiefEngineer", "CurrentRecordkeeper",
    "CurrentNavigator", "CurrentPilot", "CurrentLightbearer",
    "CurrentSurgeon", "CurrentLookout",
    "LastVisitedForSavePurposes", "LastVisitedWithPet",
    "GhoulwatchCandidate", "ElectionVictor", "KnockReview", "ChosenWorld",
    "DredgerOwesYou", "PlayerObstacleIs", "ReportOrigin",
}

# Hybrid variables: compared in CMP or saved in SaveGame -> keep English in RAM,
# translate their display values via HYBRID_DISPLAY records compiled into scr_cn_tr()!
HYBRID_DISPLAY_GROUPS = {
    "crew_name": (
        {"Pilot", "Navigator", "Surgeon", "ChiefEngineer", "Lookout", "GuardCaptain",
         "Lightbearer", "Recordkeeper", "InfiltratorChoice", "SafeCrackerChoice",
         "OccultistChoice", "MuscleChoice", "SneakthiefChoice", "DistractionChoice",
         "CharmerChoice", "RandomlySelectedCrewName", "RandomlySelectedCrewName2",
         "RandomlySelectedCrewName3"},
        "船员姓名（运行时显示映射，保持内部/存档原值不变）",
    ),
    "location_name": (
        {"LastVisited", "FetchMirrorDestination", "ViolanteHiding", "DiscoveredLocationString"},
        "地点名称（运行时显示映射，保持内部/存档原值不变）",
    ),
    "stat_name": (
        {"ChallengeType"},
        "角色属性名（检定与状态显示映射）",
    ),
    "role_name": (
        {"InfiltratorChoiceRole", "SafeCrackerChoiceRole", "OccultistChoiceRole",
         "MuscleChoiceRole", "SneakthiefChoiceRole", "DistractionChoiceRole",
         "CharmerChoiceRole", "RelevantProfession", "ChosenSacrifice", "CharacterProfession"},
        "船员职位/职业名称（运行时显示映射）",
    ),
    "wound_state": (
        {"PlayerWounds", "PilotWounds", "NavigatorWounds", "SurgeonWounds",
         "ChiefEngineerWounds", "LookoutWounds", "GuardCaptainWounds",
         "LightbearerWounds", "RecordkeeperWounds"},
        "伤势状态名（运行时显示映射）",
    ),
    "dwelling_name": (
        {"PlayerDwelling"},
        "居所等级标题（运行时显示映射）",
    ),
    "ui_toggle_and_mode": (
        {"DifficultyMode", "DifficultyString", "FullscreenString", "VSyncString",
         "LinuxString", "SaveCitiesString", "SoundString", "TextSizeString",
         "TypeOfInsanity", "EngineComponentSelected", "WeaponType", "MonsterType",
         "PoeticForm", "TypeOfPoem", "MonthOfTheYear", "StormMonthOfTheYear",
         "PlayerFavourIs", "GodNameForMissionaryWork", "LowerCrewInventory",
         "CupString", "TypeOfPrisoner"},
        "游戏状态/选项/分类显示词（运行时显示映射）",
    ),
    "poem_title_base": (
        {"TitleNoun", "TitlePluralNoun", "TitleAdjective", "TitleConceptNoun", "TitleVerbing"},
        "诗歌生成核心词（运行时显示映射，保持 switch 同义词查找键不变）",
    ),
}

HYBRID_VAR_TO_GROUP = {}
for grp, (vset, _) in HYBRID_DISPLAY_GROUPS.items():
    for v in vset:
        HYBRID_VAR_TO_GROUP[v] = grp

# Structural clone scripts where identical Push.s repeats in the same switch/branch
CLONE_VAR_FAMILIES = {
    "gml_Script_GenerateTitleSingularNounSynonym": "TitleNounSynonym",
    "gml_Script_GenerateTitlePluralNounSynonym": "TitlePluralNounSynonym",
    "gml_Script_GenerateTitleAdjectiveSynonym": "TitleAdjectiveSynonym",
    "gml_Script_GenerateTitleAbstractNounSynonym": "TitleConceptNounSynonym",
    "gml_Script_GenerateTitleVerbingSynonym": "TitleVerbSynonym",
    "gml_Script_RhymeWordDatabase": "RhymeWord",
    "gml_Script_DecideTitleWords": "TitleWordPool",
    "gml_Script_ChooseLowerCrewName": "LowerCrewNamePool",
    "gml_Script_CreateNewBounties": "BountyNamePool",
    "gml_Script_RandomlySelectedNewCrewmember": "RandomlySelectedCrew",
    "gml_Script_FactoryHeist": "HeistPronoun",
}


def scene_from_code_name(code_name: str) -> str:
    s = code_name
    for prefix in ("gml_Object_", "gml_Script_"):
        if s.startswith(prefix):
            s = s[len(prefix):]
    for suffix in ("_Draw_64", "_Draw_0", "_Step_0", "_Create_0", "DialogueBox"):
        s = s.replace(suffix, "")
    if s.startswith("o") and len(s) > 1 and s[1].isupper():
        s = s[1:]
    return s


def extract_all(dry_run: bool = False):
    gm = GMDataWin()

    # Build set of all CMP-compared variables with non-empty keywords
    cmp_keyword_vars = set()
    cmp_values_by_var = defaultdict(set)
    for entry in gm.code_entries:
        for r in analyze_code_entry(gm, entry):
            for c in r["consumers"]:
                if c.startswith("CMP(") and ":var:" in c:
                    vname = c.split(":var:", 1)[1]
                    if r["text"]:
                        cmp_keyword_vars.add(vname)
                        cmp_values_by_var[vname].add(r["text"])

    rows = []          # list of {resource, source}
    contexts = {}      # ordinal_str -> context dict
    patch_map = {}     # resource -> patch instructions

    # Track hybrid display values collected across assignments and CMPs
    hybrid_values = defaultdict(set)  # grp -> set[str]
    # Also seed ChallengeType stats from CMP
    for v in ("ChallengeType",):
        for val in cmp_values_by_var.get(v, set()):
            if HAS_LETTER_RE.search(val):
                hybrid_values["stat_name"].add(val)

    # Track per-script heading dedup (same script, same heading banner repeated across screens)
    heading_groups = defaultdict(list)  # (code_name, full_text) -> list of (first_addr, rest_addr, first_sid, rest_sid)
    # Track structural clone groups (same script, same clone family, same text)
    clone_groups = defaultdict(list)    # (code_name, family, text) -> list of (addr, str_id, var_name)

    stats = Counter()

    for entry in gm.code_entries:
        cname = entry["name"]
        scene = scene_from_code_name(cname)
        insns = list(gm.iter_instructions(entry))
        recs = analyze_code_entry(gm, entry)
        rec_by_idx = {r["ins_idx"]: r for r in recs}

        # 1. Identify paired DialogueHeadingFirstLetter + DialogueHeadingRest
        consumed_ins_indices = set()
        heading_calls = []
        for idx, ins in enumerate(insns):
            if ins["op"] == 0xD9 and ins["func"] in ("DialogueHeadingFirstLetter", "DialogueHeadingRest"):
                # find the Push.s feeding arg0
                ps_idx = None
                for back in range(1, 8):
                    if idx - back in rec_by_idx:
                        r = rec_by_idx[idx - back]
                        if f"CALL:{ins['func']}[0]" in r["consumers"]:
                            ps_idx = idx - back
                            break
                heading_calls.append((idx, ins["func"], ps_idx))

        i = 0
        while i < len(heading_calls):
            _, fn, ps1 = heading_calls[i]
            if fn == "DialogueHeadingFirstLetter" and i + 1 < len(heading_calls) and heading_calls[i + 1][1] == "DialogueHeadingRest":
                ps2 = heading_calls[i + 1][2]
                if ps1 is not None and ps2 is not None:
                    r1, r2 = rec_by_idx[ps1], rec_by_idx[ps2]
                    full_heading = r1["text"] + r2["text"]
                    consumed_ins_indices.add(ps1)
                    consumed_ins_indices.add(ps2)
                    if HAS_LETTER_RE.search(full_heading):
                        heading_groups[(cname, full_heading)].append({
                            "first_addr": r1["addr"],
                            "first_str_id": r1["str_id"],
                            "rest_addr": r2["addr"],
                            "rest_str_id": r2["str_id"],
                        })
                i += 2
            else:
                i += 1

        # 2. Identify 5 wrapper split-heading callers (OldFriendEvent, DreamProgressEvent, etc.)
        for idx, ins in enumerate(insns):
            if ins["op"] == 0xD9 and ins["func"] in SPLIT_HEADING_CALLERS:
                fn = ins["func"]
                ps1 = ps2 = None
                for r in recs:
                    if r["ins_idx"] < idx and idx - r["ins_idx"] <= 20:
                        if f"CALL:{fn}[0]" in r["consumers"]:
                            ps1 = r["ins_idx"]
                        elif f"CALL:{fn}[1]" in r["consumers"]:
                            ps2 = r["ins_idx"]
                if ps1 is not None and ps2 is not None:
                    r1, r2 = rec_by_idx[ps1], rec_by_idx[ps2]
                    full_heading = r1["text"] + r2["text"]
                    consumed_ins_indices.add(ps1)
                    consumed_ins_indices.add(ps2)
                    if HAS_LETTER_RE.search(full_heading):
                        heading_groups[(cname, full_heading)].append({
                            "first_addr": r1["addr"],
                            "first_str_id": r1["str_id"],
                            "rest_addr": r2["addr"],
                            "rest_str_id": r2["str_id"],
                        })

        # 3. Process remaining Push.s records
        for r in recs:
            if r["ins_idx"] in consumed_ins_indices:
                continue
            txt = r["text"]
            if not txt or not HAS_LETTER_RE.search(txt):
                continue

            cs = r["consumers"]
            # Skip pure CMP / internal CALLs (ini_*, file_*, sprite_add, shader_*, string_pos, steam_*, etc.)
            disp_calls = [c for c in cs if c in DISPLAY_CALLS]
            if disp_calls:
                c = disp_calls[0]
                text_type, note_base = DISPLAY_CALLS[c]
                # Skip single-word internal keys that happen to go to draw_text? Check: all DISPLAY_CALLS are verified display!
                # Exception: skip pure format fragments like 'x' if any? Wait: check len==1 non-words
                if txt.strip() in ("x", "m", "G", "h") and r["in_concat"]:
                    stats["skipped_tiny_unit"] += 1
                    continue
                res_key = f"CODE/{cname}#0x{r['rel']:X}"
                note = f"{note_base}（调用 {c}）"
                if r["in_concat"]:
                    note += "；此段为字符串拼接片段，请保留前后空格与语序衔接"
                if "#" in txt:
                    note += "；保留原文中的 # / ## 换行符"
                rows.append({"resource": res_key, "source": txt})
                contexts[str(len(rows))] = {
                    "group": f"CODE/{scene}",
                    "resource": res_key,
                    "scene": scene,
                    "text_type": text_type,
                    "note": note,
                }
                patch_map[res_key] = {
                    "kind": "push_s",
                    "code_name": cname,
                    "patches": [{"addr": r["addr"], "str_id": r["str_id"]}],
                }
                stats[f"call:{text_type}"] += 1
                continue

            # Check VAR / VAR_ARR consumers
            var_cs = [c for c in cs if c.startswith(("VAR:", "VAR_ARR:"))]
            if not var_cs:
                stats["skipped_non_display"] += 1
                continue

            vname = var_cs[0].split(":", 1)[1]
            if vname in INTERNAL_VARS:
                stats["skipped_internal_var"] += 1
                continue

            # Hybrid variables: collect for HYBRID_DISPLAY table, DO NOT patch bytecode in-place!
            if vname in HYBRID_VAR_TO_GROUP:
                grp = HYBRID_VAR_TO_GROUP[vname]
                # Skip internal sentinel words like 'Dead', 'Gone', 'None', 'All'
                if txt not in ("Dead", "Gone", "None", "ICanOnlyBuy", "ICanOnlySell", "ICanBuyAndSell"):
                    hybrid_values[grp].add(txt)
                stats["hybrid_collected"] += 1
                continue

            # Any other variable compared against non-empty keywords in CMP: DO NOT patch in-place!
            if vname in cmp_keyword_vars:
                stats["skipped_other_cmp_var"] += 1
                continue

            # Structural clone families (poem synonym 4x clones, rhyme 8x clones, crew desc 3x clones, heist pronoun clones)
            if cname in CLONE_VAR_FAMILIES:
                fam = CLONE_VAR_FAMILIES[cname]
                clone_groups[(cname, fam, txt)].append({
                    "addr": r["addr"],
                    "str_id": r["str_id"],
                    "var": vname,
                })
                stats[f"clone_raw:{fam}"] += 1
                continue

            # Pure display variable!
            res_key = f"CODE/{cname}#0x{r['rel']:X}"
            note = f"显示变量 {vname}"
            if r["in_concat"]:
                note += "；此段为字符串拼接片段，请保留前后空格与衔接"
            if "#" in txt:
                note += "；保留原文中的 # / ## 换行符"
            rows.append({"resource": res_key, "source": txt})
            contexts[str(len(rows))] = {
                "group": f"VAR/{scene}",
                "resource": res_key,
                "scene": scene,
                "text_type": "inventory" if "Items" in vname else "var_text",
                "note": note,
            }
            patch_map[res_key] = {
                "kind": "push_s",
                "code_name": cname,
                "patches": [{"addr": r["addr"], "str_id": r["str_id"]}],
            }
            stats["var_display"] += 1

    # Emit grouped headings (per script + heading text)
    for (cname, full_heading), pairs in sorted(heading_groups.items()):
        scene = scene_from_code_name(cname)
        # Create safe unique suffix using first pair offset
        first_addr = pairs[0]["first_addr"]
        res_key = f"HEADING/{cname}#0x{first_addr:X}"
        rows.append({"resource": res_key, "source": full_heading})
        contexts[str(len(rows))] = {
            "group": f"HEADING/{scene}",
            "resource": res_key,
            "scene": scene,
            "text_type": "heading",
            "note": f"对话/事件大标题（原代码中拆为首字母+余下部分，回填时自动按中文首字拆分；本脚本共出现 {len(pairs)} 处）",
        }
        patch_map[res_key] = {
            "kind": "heading_pair",
            "code_name": cname,
            "pairs": pairs,
        }
        stats["heading_records"] += 1

    # Emit grouped structural clones (per script + family + text)
    for (cname, fam, txt), patches in sorted(clone_groups.items()):
        scene = scene_from_code_name(cname)
        first_addr = patches[0]["addr"]
        res_key = f"CLONE/{cname}/{fam}#0x{first_addr:X}"
        rows.append({"resource": res_key, "source": txt})
        contexts[str(len(rows))] = {
            "group": f"CLONE/{fam}",
            "resource": res_key,
            "scene": scene,
            "text_type": "poem_or_template",
            "note": f"模板/词库项 {fam}（同脚本同分支共 {len(patches)} 处镜像赋值）",
        }
        patch_map[res_key] = {
            "kind": "push_s",
            "code_name": cname,
            "patches": [{"addr": p["addr"], "str_id": p["str_id"]} for p in patches],
        }
        stats["clone_records"] += 1

    # Emit HYBRID_DISPLAY records (sorted deterministically)
    for grp in sorted(hybrid_values.keys()):
        _, desc = HYBRID_DISPLAY_GROUPS[grp]
        for idx, val in enumerate(sorted(hybrid_values[grp])):
            res_key = f"HYBRID/{grp}#{idx:04d}"
            rows.append({"resource": res_key, "source": val})
            contexts[str(len(rows))] = {
                "group": f"HYBRID/{grp}",
                "resource": res_key,
                "scene": grp,
                "text_type": "hybrid_display",
                "note": desc,
            }
            patch_map[res_key] = {
                "kind": "hybrid_display",
                "hybrid_group": grp,
                "original": val,
            }
            stats["hybrid_records"] += 1

    uniq_texts = len(set(r["source"] for r in rows))
    total_words = sum(len(r["source"].split()) for r in rows)
    total_chars = sum(len(r["source"]) for r in rows)
    print(f"=== EXTRACTION SUMMARY (dry_run={dry_run}) ===")
    print(f"Total CSV records: {len(rows):,}")
    print(f"Unique source strings: {uniq_texts:,}")
    print(f"Total words: {total_words:,}, total chars: {total_chars:,}")
    for k, v in sorted(stats.items()):
        print(f"  {k:30s}: {v:,}")

    if not dry_run:
        source_csv = PROJECT_DIR / "a-house-of-many-doors_text.csv"
        mapping_path = source_csv.with_suffix(".mapping.json")
        context_path = source_csv.with_suffix(".context.json")
        patch_map_path = PROJECT_DIR / "Analysis" / "data_win_patch_map.json"

        count = export_occurrences(rows, source_csv, mapping_path)
        context_path.write_text(json.dumps(contexts, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        patch_map_path.write_text(json.dumps(patch_map, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"\n[OK] Wrote {count:,} records to {source_csv}")
        print(f"[OK] Wrote mapping to {mapping_path}")
        print(f"[OK] Wrote context to {context_path}")
        print(f"[OK] Wrote patch map to {patch_map_path}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    extract_all(dry_run=args.dry_run)
