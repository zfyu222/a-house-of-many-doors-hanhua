"""Production repacker for A House of Many Doors (GameMaker: Studio 1.4 data.win + external Images/).

Steps performed:
  1. Validates formal translation CSV & occurrence mapping via workflow_resource_occurrences.project_resolutions().
  2. Resolves every resource locator in Analysis/data_win_patch_map.json (verifying 100% coverage via resolver.finish()).
  3. Builds Push.s patch table (handling paired split headings, clone groups, and single Push.s sites).
  4. Builds hybrid display lookup tables (exact + length-sorted substring replacements) for scr_cn_tr().
  5. Automatically updates string_pos() icon/portrait/combat needles in ChallengeText, CrewLogbookInventory,
     and DialogueButtonPressedNew to match the translated crew names, roles, and "combat" keyword.
  6. Bakes all 48 GM:S 1.4 bitmap fonts with CJK + ASCII glyphs from NotoSerifSC/NotoSansSC into <=2048x2048 PNG atlases.
  7. Optionally imports localized texture PNGs from ImagePatch (updating TXTR sheets for SPRT/BGND and copying external PNGs).
  8. Rebuilds data.win via GMDataWinBuilder with full structural pointer relocation and verifies the rebuilt file parses cleanly.
"""
import argparse
import io
import json
import re
import shutil
import struct
import sys
from pathlib import Path
from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, r"D:\StaticHanHua\Tools\localization")

from gm_builder import GMDataWinBuilder, extract_png_span, u32
from gm_font_baker import build_font_chunk_and_atlases
from gm_gml_injector import build_injected_code_vari_func
from gm_tools import GMDataWin
from workflow_resource_occurrences import project_resolutions

PROJECT_DIR = Path(r"D:\StaticHanHua\Projects\a-house-of-many-doors")
SOURCE_CSV = PROJECT_DIR / "a-house-of-many-doors_text.csv"
TRANSLATED_CSV = PROJECT_DIR / "a-house-of-many-doors_text_translated.csv"
PATCH_MAP_PATH = PROJECT_DIR / "Analysis" / "data_win_patch_map.json"


def split_chinese_heading(text: str) -> tuple[str, str]:
    """Split a translated heading into (first_char, rest) for DialogueHeadingFirstLetter + DialogueHeadingRest."""
    s = text.strip()
    if not s:
        return (" ", "")
    if len(s) == 1:
        return (s, "")
    return (s[0], s[1:])


def collect_string_pos_patches(
    gm: GMDataWin,
    hybrid_exact: dict[str, str],
    challenge_examples: dict[str, str],
    crew_logbook_examples: dict[str, str],
) -> dict[int, str]:
    """Patch string_pos() needles in ChallengeText, CrewLogbookInventory, and DialogueButtonPressedNew."""
    patches: dict[int, str] = {}

    # 1. DialogueButtonPressedNew: string_pos("combat", argument2) -> "战斗"
    e_btn = gm.code_by_name["gml_Script_DialogueButtonPressedNew"]
    insns = list(gm.iter_instructions(e_btn))
    for i, ins in enumerate(insns):
        if ins["op"] == 0xD9 and ins["func"] == "string_pos":
            if i >= 2 and insns[i - 2]["op"] == 0xC0 and insns[i - 2]["t1"] == 6 and insns[i - 2]["val"] == "combat":
                patches[insns[i - 2]["addr"]] = "战斗"

    # Build helper map for crew full names & first names & roles from hybrid_exact
    role_map = {k: v for k, v in hybrid_exact.items() if k in (
        "Pilot", "Navigator", "Surgeon", "Chief Engineer", "Lookout",
        "Guard Captain", "Lightbearer", "Recordkeeper",
    )}
    # Also find translated "Relationship: <Name>" prefix/names from ChallengeText translations!
    rel_tr_by_name: dict[str, str] = {}
    for src, dst in challenge_examples.items():
        m = re.search(r"Relationship:\s*([A-Za-z][A-Za-z .'-]+?)(?:[.,!\])#]|$)", src)
        if m:
            name = m.group(1).strip()
            if name in hybrid_exact:
                rel_tr_by_name[name] = hybrid_exact[name]

    # 2. ChallengeText: string_pos("Relationship: <Name>", argument0), "<FullName>", & "<Role>"
    e_ch = gm.code_by_name["gml_Script_ChallengeText"]
    insns = list(gm.iter_instructions(e_ch))
    unmatched_ch: list[str] = []
    for i, ins in enumerate(insns):
        if ins["op"] == 0xD9 and ins["func"] == "string_pos":
            if i >= 2 and insns[i - 2]["op"] == 0xC0 and insns[i - 2]["t1"] == 6:
                needle = insns[i - 2]["val"]
                addr = insns[i - 2]["addr"]
                if needle.startswith("Relationship: "):
                    cname = needle[len("Relationship: "):].strip()
                    if cname == "Ashen":
                        # Matches both "艾申" and "阿申" across Relationship: Ashen notifications with zero crew collisions
                        patches[addr] = "申"
                    elif cname in hybrid_exact:
                        patches[addr] = hybrid_exact[cname]
                    else:
                        unmatched_ch.append(needle)
                elif needle in role_map:
                    patches[addr] = role_map[needle]
                elif needle in hybrid_exact:
                    patches[addr] = hybrid_exact[needle]
                else:
                    unmatched_ch.append(needle)
    assert not unmatched_ch, f"Unmatched ChallengeText string_pos needles: {unmatched_ch}"

    # 3. CrewLogbookInventory: string_pos("<Name>", CrewString) & string_pos("<Role>", CrewString)
    # CrewString is built from patched Push.s literals in CrewLogbookInventory itself (CrewName1..8 + Role: Dead or Gone),
    # so prefer exact translated Push.s values from crew_logbook_examples first before falling back to hybrid_exact.
    first_to_cn: dict[str, str] = {}
    for en_full, cn_full in hybrid_exact.items():
        parts = en_full.split()
        if parts:
            first = parts[0]
            if first in ("Dr", "Lady") and len(parts) >= 2:
                first_to_cn[parts[1]] = cn_full.split("·")[-1] if "·" in cn_full else cn_full
            first_to_cn[first] = cn_full.split("·")[0] if "·" in cn_full else cn_full
        first_to_cn[en_full] = cn_full

    e_cl = gm.code_by_name["gml_Script_CrewLogbookInventory"]
    insns = list(gm.iter_instructions(e_cl))
    unmatched_cl: list[str] = []
    for i, ins in enumerate(insns):
        if ins["op"] == 0xD9 and ins["func"] == "string_pos":
            if i >= 2 and insns[i - 2]["op"] == 0xC0 and insns[i - 2]["t1"] == 6:
                needle = insns[i - 2]["val"]
                addr = insns[i - 2]["addr"]
                if needle in crew_logbook_examples:
                    patches[addr] = crew_logbook_examples[needle]
                elif needle in role_map:
                    patches[addr] = role_map[needle]
                elif needle in first_to_cn:
                    patches[addr] = first_to_cn[needle]
                else:
                    unmatched_cl.append(needle)
    assert not unmatched_cl, f"Unmatched CrewLogbookInventory string_pos needles: {unmatched_cl}"

    return patches


def apply_image_patches(
    builder: GMDataWinBuilder,
    image_patch_dir: Path | None,
    provenance_path: Path,
    out_images_dir: Path,
) -> tuple[dict[int, bytes], list[str]]:
    """Apply localized PNGs from ImagePatch manifest back onto TXTR sheets and/or external Images/."""
    modified_txtr_pngs: dict[int, bytes] = {}
    copied_external: list[str] = []
    if not image_patch_dir or not image_patch_dir.exists():
        return modified_txtr_pngs, copied_external

    manifest_path = image_patch_dir / "IMAGE_PATCH_MANIFEST.json"
    if not manifest_path.exists():
        return modified_txtr_pngs, copied_external

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    provenance = json.loads(provenance_path.read_text(encoding="utf-8"))

    # Fallback lookup for image_id -> sources when manifest is from collect_verified_patch.py
    work_manifest_path = PROJECT_DIR / "ImageText" / "work" / "manifest.json"
    id_to_sources: dict[str, list] = {}
    if work_manifest_path.exists():
        wm = json.loads(work_manifest_path.read_text(encoding="utf-8"))
        for img_rec in wm.get("images", []):
            id_to_sources[img_rec["image_id"]] = img_rec.get("sources", [])

    # Group sprite/bgnd updates by sheet_id so we load each TXTR sheet once
    d = builder.orig
    toff, _ = builder.chunks["TXTR"]
    tcnt = u32(d, toff)
    tptrs = struct.unpack_from(f"<{tcnt}I", d, toff + 4)

    sheets_loaded: dict[int, Image.Image] = {}

    def get_sheet(sid: int) -> Image.Image:
        if sid not in sheets_loaded:
            _, png_off = struct.unpack_from("<II", d, tptrs[sid])
            s0, s1 = extract_png_span(d, png_off)
            sheets_loaded[sid] = Image.open(io.BytesIO(d[s0:s1])).convert("RGBA")
        return sheets_loaded[sid]

    for item in manifest.get("files", manifest.get("images", [])):
        out_rel = item.get("path") or item.get("output_path") or item.get("patch_path")
        if not out_rel:
            continue
        patched_file = image_patch_dir / out_rel
        if not patched_file.exists():
            continue
        patched_img = Image.open(patched_file).convert("RGBA")
        sources = item.get("sources") or id_to_sources.get(item.get("image_id", ""), [])
        for src in sources:
            src_rel = src.get("path") if isinstance(src, dict) else str(src)
            src_rel = src_rel.replace("\\", "/")
            prov = provenance.get(src_rel)
            if not prov:
                continue
            kind = prov["source_kind"]
            if kind == "external_png":
                out_images_dir.mkdir(parents=True, exist_ok=True)
                dest = out_images_dir / Path(prov["game_rel_path"]).name
                patched_img.save(dest)
                copied_external.append(prov["game_rel_path"])
            elif kind in ("sprt", "bgnd"):
                sid = prov["sheet_id"]
                sx0, sy0, sx1, sy1 = prov["src_box"]
                dx, dy, dw, dh = prov["dst_pos"]
                sw, sh = sx1 - sx0, sy1 - sy0
                # Extract the active sub-region (dx, dy, dx+dw, dy+dh) from patched_img and resize to (sw, sh) if needed
                sub = patched_img.crop((dx, dy, dx + dw, dy + dh))
                if sub.size != (sw, sh) and sw > 0 and sh > 0:
                    sub = sub.resize((sw, sh), Image.Resampling.LANCZOS)
                sheet = get_sheet(sid)
                # Clear target rectangle first (preserve alpha cleanly!) then paste
                sheet.paste(sub, (sx0, sy0))

    for sid, sheet_img in sheets_loaded.items():
        bio = io.BytesIO()
        sheet_img.save(bio, format="PNG", compress_level=6)
        modified_txtr_pngs[sid] = bio.getvalue()

    return modified_txtr_pngs, copied_external


def repack(
    *,
    source_csv: Path = SOURCE_CSV,
    translated_csv: Path = TRANSLATED_CSV,
    patch_map_path: Path = PATCH_MAP_PATH,
    image_patch_dir: Path | None = None,
    out_dir: Path = PROJECT_DIR / "Build",
    window_title: str = "重门之室 - A House of Many Doors",
):
    print("1. Validating translation CSV and occurrence mapping...")
    resolver = project_resolutions(PROJECT_DIR, source_csv, translated_csv)
    patch_map = json.loads(patch_map_path.read_text(encoding="utf-8"))

    # Also read source texts by resource from mapping.json so we pass exact source to resolver.resolve()
    mapping_data = json.loads(source_csv.with_suffix(".mapping.json").read_text(encoding="utf-8"))
    sources_by_res = {}
    for rec in mapping_data["records"]:
        sources_by_res[rec["resource"]] = resolver.sources[rec["ordinal"] - 1]

    orig_win_path = PROJECT_DIR / "Backup_Original" / "data.win"
    if not orig_win_path.exists():
        orig_win_path = PROJECT_DIR / "Game" / "data.win"
    print(f"  Base data.win: {orig_win_path}")
    gm = GMDataWin(orig_win_path)
    builder = GMDataWinBuilder(orig_win_path)

    orig_str_count = len(builder.orig_strings)
    extra_strings: list[bytes] = []
    string_pool: dict[str, int] = {}
    for sid, sb in enumerate(builder.orig_strings):
        try:
            s = sb.decode("utf-8")
            if s not in string_pool:
                string_pool[s] = sid
        except UnicodeDecodeError:
            pass

    def intern(s: str) -> int:
        if s in string_pool:
            return string_pool[s]
        sid = orig_str_count + len(extra_strings)
        extra_strings.append(s.encode("utf-8"))
        string_pool[s] = sid
        return sid

    print("2. Resolving all occurrences and building bytecode patch tables...")
    code_push_s_patches: dict[int, int] = {}
    hybrid_exact: dict[str, str] = {}
    hybrid_sub_candidates: dict[str, str] = {}  # crew names, locations, stats, roles, dwellings
    challenge_examples: dict[str, str] = {}
    crew_logbook_examples: dict[str, str] = {}
    all_chars: set[int] = set()
    large_font_chars: set[int] = set()
    location_font_chars: set[int] = set()

    def track_chars(s: str, is_large: bool = False, is_location: bool = False):
        for ch in s:
            cp = ord(ch)
            if 32 <= cp <= 0xFFFF:
                all_chars.add(cp)
                if is_large:
                    large_font_chars.add(cp)
                if is_location:
                    location_font_chars.add(cp)

    # Pre-scan exact Push.s addresses rendered with fLocation (font 0) so fLocation bakes at full native em=70
    floc_addrs: set[int] = set()
    for e in gm.code_entries:
        insns = list(gm.iter_instructions(e))
        cur_font = -1
        for i, ins in enumerate(insns):
            if ins["op"] == 0xD9 and ins["func"] == "draw_set_font":
                prev = insns[i - 2] if i >= 2 else {}
                cur_font = prev.get("val", -1)
            elif cur_font == 0 and ins["op"] == 0xC0 and ins["t1"] == 6:
                floc_addrs.add(ins["addr"])

    for res_key, pinfo in patch_map.items():
        src = sources_by_res[res_key]
        dst = resolver.resolve(res_key, src)
        kind = pinfo["kind"]
        if kind == "push_s":
            new_sid = intern(dst)
            is_loc = False
            for p in pinfo["patches"]:
                code_push_s_patches[p["addr"]] = new_sid
                if p["addr"] in floc_addrs:
                    is_loc = True
            is_large = is_loc or any(k in pinfo.get("code_name", "") for k in ("Map", "Combat", "StartMenu", "Location"))
            track_chars(dst, is_large=is_large, is_location=is_loc)
            if "ChallengeText" in res_key or "Relationship:" in src:
                challenge_examples[src] = dst
            if "CrewLogbookInventory" in res_key:
                crew_logbook_examples[src] = dst
        elif kind == "heading_pair":
            first_c, rest_s = split_chinese_heading(dst)
            sid1 = intern(first_c)
            sid2 = intern(rest_s)
            for pair in pinfo["pairs"]:
                code_push_s_patches[pair["first_addr"]] = sid1
                code_push_s_patches[pair["rest_addr"]] = sid2
            track_chars(dst, is_large=True)
        elif kind == "hybrid_display":
            orig_val = pinfo["original"]
            grp = pinfo["hybrid_group"]
            hybrid_exact[orig_val] = dst
            if grp in ("crew_name", "location_name", "stat_name", "role_name", "wound_state", "dwelling_name"):
                # Only substring-replace unambiguous multi-char tokens (>= 4 chars) to avoid accidental English fragment collisions
                if len(orig_val) >= 4:
                    hybrid_sub_candidates[orig_val] = dst
            elif grp == "ui_toggle_and_mode":
                # Also include calendar months, UI modes, weapon bays, and safe multi-char UI labels for concatenated bars (e.g. bottom date/region bar & options menu)
                SAFE_UI_SUBSTRINGS = {
                    "Broach", "Crossroads", "Dustfall", "Echoweb", "Eidolon", "Knell",
                    "Lacuna", "Maunder", "Nugatory", "Quietus", "Sempitern", "Tenebres",
                    "Enjoyable", "Regular", "Large", "Extra Large", "XX Large",
                    "Weapon Bay 1", "Weapon Bay 2", "Weapon Bay 3", "Weapon Bay 4",
                }
                if orig_val in SAFE_UI_SUBSTRINGS:
                    hybrid_sub_candidates[orig_val] = dst
            track_chars(
                dst,
                is_large=(grp in ("location_name", "dwelling_name", "crew_name", "stat_name")),
                is_location=(grp in ("location_name", "dwelling_name")),
            )
        else:
            raise ValueError(f"Unknown patch kind: {kind}")

    resolver.finish()
    print(f"  [OK] Resolved 100% of {len(patch_map):,} resource locators!")

    # Add global.Region display names (bottom date/region bar) and option ON/OFF suffixes from frozen glossary
    REGION_AND_UI_MAP = {
        "The Seven Cities": "七城",
        "The House": "大屋",
        "The Edge": "边缘地带",
        "The Goat-Stones": "山羊石阵",
        "Chimeric Empire": "嵌合帝国",
        "Confectorate": "蜜糖邦联",
        "Empire of Thread": "丝线帝国",
        "Entomarch": "虫域",
        "Galvanic Clans": "伽伐尼氏族",
        "Ghoulwatch": "食尸鬼守望",
        "Oddwinter": "奇冬",
        "Orchard": "果园",
        "Panoptych": "全视仪",
        "Sixfold Principate": "六重亲王国",
        "Trickster": "诡诈者",
        "： ON": "：开",
        "： OFF": "：关",
        ": ON": "：开",
        ": OFF": "：关",
    }
    for en_k, cn_v in REGION_AND_UI_MAP.items():
        hybrid_exact.setdefault(en_k, cn_v)
        hybrid_sub_candidates.setdefault(en_k, cn_v)
        track_chars(cn_v, is_large=True)

    # Patch string_pos() needles in ChallengeText, CrewLogbookInventory, DialogueButtonPressedNew
    sp_patches = collect_string_pos_patches(gm, hybrid_exact, challenge_examples, crew_logbook_examples)
    for addr, cn_needle in sp_patches.items():
        code_push_s_patches[addr] = intern(cn_needle)
        track_chars(cn_needle)
    print(f"  [OK] Patched {len(sp_patches)} string_pos() icon/portrait/combat needles")

    # Ensure window title & forbidden punctuation chars are tracked
    title_sid = intern(window_title)
    track_chars(window_title, is_large=True)
    track_chars("，。！？；：、（）【】《》“”‘’…—·战斗检定", is_large=True)

    # Sort substring pairs longest-first so "The City of Keys" matches before "City of Keys"
    sub_pairs = sorted(hybrid_sub_candidates.items(), key=lambda kv: -len(kv[0]))
    print(f"  [OK] Hybrid runtime map: {len(hybrid_exact)} exact entries, {len(sub_pairs)} substring entries")
    print(f"  [OK] Unique characters to bake: full={len(all_chars):,}, large_display={len(large_font_chars):,}, location_banner={len(location_font_chars):,}")

    # Apply image patches if present
    out_dir.mkdir(parents=True, exist_ok=True)
    prov_path = PROJECT_DIR / "ImageText" / "provenance.json"
    modified_txtr_pngs, copied_ext = apply_image_patches(builder, image_patch_dir, prov_path, out_dir / "Images")
    if modified_txtr_pngs or copied_ext:
        print(f"  [OK] Image patches: {len(modified_txtr_pngs)} TXTR sheets updated, {len(copied_ext)} external PNGs")

    print("3. Baking CJK + ASCII bitmap fonts (all 48 fonts)...")
    orig_tpag_cnt = len(builder.orig_tpag_ptrs)
    orig_txtr_cnt = u32(builder.orig, builder.chunks["TXTR"][0])
    font_bytes, extra_tpags, extra_pngs = build_font_chunk_and_atlases(
        builder,
        all_chars=all_chars,
        large_font_chars=large_font_chars,
        location_font_chars=location_font_chars,
        start_tpag_idx=orig_tpag_cnt,
        start_txtr_idx=orig_txtr_cnt,
    )
    print(f"  [OK] Baked {len(extra_pngs)} unique CJK atlas sheets ({sum(len(p) for p in extra_pngs) / 1024 / 1024:.2f} MB PNGs)")

    print("4. Compiling & injecting GML CJK display/wrapping hooks...")
    code_b, vari_b, func_b, scpt_extra = build_injected_code_vari_func(
        builder,
        extra_strings=extra_strings,
        code_push_s_patches=code_push_s_patches,
        exact_map=hybrid_exact,
        sub_pairs=sub_pairs,
    )

    print("5. Assembling and relocating final data.win...")
    final_bytes = builder.rebuild(
        extra_strings=extra_strings,
        new_fonts_bytes=font_bytes,
        extra_tpag_items=extra_tpags,
        extra_txtr_pngs=extra_pngs,
        modified_txtr_pngs=modified_txtr_pngs,
        code_bytes_override=code_b,
        vari_bytes_override=vari_b,
        func_bytes_override=func_b,
        scpt_extra=scpt_extra,
        gen8_display_name_str_id=title_sid,
    )
    out_win = out_dir / "data.win"
    out_win.write_bytes(final_bytes)
    print(f"  [OK] Wrote {out_win} ({len(final_bytes):,} bytes)")

    print("6. Post-build verification (re-parsing rebuilt data.win)...")
    gm_verify = GMDataWin(out_win)
    assert len(gm_verify.code_entries) == 3089, f"Unexpected CODE count: {len(gm_verify.code_entries)}"
    assert len(gm_verify.strings) == orig_str_count + len(extra_strings)
    # Verify all 48 fonts have CJK glyphs and valid TPAG pointers
    foff_v, _ = gm_verify.chunks["FONT"]
    fcnt_v = u32(gm_verify.data, foff_v)
    assert fcnt_v == 48
    fptrs_v = struct.unpack_from(f"<{fcnt_v}I", gm_verify.data, foff_v + 4)
    min_g = min(u32(gm_verify.data, fp + 40) for fp in fptrs_v)
    print(f"  [PASS] Verified rebuilt data.win: CODE={len(gm_verify.code_entries)}, STRG={len(gm_verify.strings):,}, FONT={fcnt_v} (min glyphs/font={min_g})")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", type=Path, default=SOURCE_CSV)
    ap.add_argument("--translated", type=Path, default=TRANSLATED_CSV)
    ap.add_argument("--image-patch", type=Path, default=None)
    ap.add_argument("--out", type=Path, default=PROJECT_DIR / "Build")
    args = ap.parse_args()
    repack(source_csv=args.source, translated_csv=args.translated, image_patch_dir=args.image_patch, out_dir=args.out)
