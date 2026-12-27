"""Bake CJK + ASCII bitmap fonts and 2048x2048 PNG atlases for GameMaker: Studio 1.4 FONT chunk."""
import io
import math
import struct
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

NOTO_SERIF = Path(r"D:\StaticHanHua\Tools\Fonts\NotoSC\NotoSerifSC-variable.ttf")
NOTO_SANS = Path(r"D:\StaticHanHua\Tools\Fonts\NotoSC\NotoSansSC-variable.ttf")

SANS_DISPLAY_NAMES = {"Arial", "Phosphorus", "Munro", "ConsiderMeVexed"}
MAX_ATLAS_W = 2048
MAX_ATLAS_H = 2048


def _load_ttf(is_sans: bool, px_size: int, bold: bool, weight: int | None = None) -> ImageFont.FreeTypeFont:
    font_path = NOTO_SANS if is_sans else NOTO_SERIF
    f = ImageFont.truetype(str(font_path), px_size)
    try:
        axes = f.get_variation_axes()
        if axes:
            w = weight if weight is not None else (700 if bold else 550)
            f.set_variation_by_axes([w])
    except Exception:
        pass
    return f


def bake_font_atlas(
    *,
    is_sans: bool,
    em_size: int,
    bold: bool,
    italic: bool,
    codepoints: list[int],
    target_line_h: int | None = None,
    max_atlas_w: int = MAX_ATLAS_W,
    max_atlas_h: int = MAX_ATLAS_H,
    weight: int | None = None,
) -> tuple[bytes, int, int, list[tuple[int, int, int, int, int, int, int]]]:
    """Render sorted codepoints into a white-on-transparent RGBA PNG atlas (<=max_atlas_w x max_atlas_h).

    Returns:
        (png_bytes, atlas_w, atlas_h, glyphs)
        where each glyph is (ch, gx, gy, gw, gh, shift, offset).
    """
    # GM:S 1.4 em_size is GDI pt at 96 DPI -> px ≈ em * 4/3
    px_size = max(10, round(em_size * 4 / 3))
    font = _load_ttf(is_sans, px_size, bold, weight=weight)
    ascent, descent = font.getmetrics()
    # Match original line height closely so LineBreak=25 never overlaps vertically
    line_h = ascent + descent
    if target_line_h and line_h > target_line_h + 4:
        scale = (target_line_h + 2) / line_h
        px_size = max(10, int(px_size * scale))
        font = _load_ttf(is_sans, px_size, bold, weight=weight)
        ascent, descent = font.getmetrics()
        line_h = ascent + descent

    # Ensure space (32) is always present
    cp_set = set(codepoints)
    cp_set.add(32)
    sorted_cps = sorted(cp for cp in cp_set if 32 <= cp <= 0xFFFF)

    # First pass: measure and render each glyph into tight bitmap aligned to common baseline
    pad = 1
    shear = 0.15 if italic else 0.0
    rendered = []  # (ch, img_or_None, shift, x_offset)
    max_cell_h = max(line_h + 2, px_size + 2)

    for ch in sorted_cps:
        s = chr(ch)
        if ch == 32:
            adv = max(3, int(round(font.getlength(" "))))
            rendered.append((ch, None, adv, 0))
            continue
        adv = max(1, int(round(font.getlength(s))))
        # Render onto temporary scratch canvas with baseline at y = ascent
        cw = adv + px_size + 12
        ch_h = max_cell_h + 8
        tmp = Image.new("L", (cw, ch_h), 0)
        draw = ImageDraw.Draw(tmp)
        ox = 4
        oy = 2
        draw.text((ox, oy), s, fill=255, font=font)
        if shear > 0:
            # Shear top right relative to baseline
            tmp = tmp.transform(
                tmp.size,
                Image.Transform.AFFINE,
                (1, shear, -shear * (oy + ascent), 0, 1, 0),
                resample=Image.Resampling.BILINEAR,
            )
        bbox = tmp.getbbox()
        if bbox is None:
            rendered.append((ch, None, adv, 0))
            continue
        bx0, by0, bx1, by1 = bbox
        # Keep vertical alignment from y=oy down to by1 so GM:S 1.4 draws all glyphs on the same baseline!
        # Wait: in GM:S 1.4, glyph struct has NO y_offset field! Every glyph is drawn at (draw_x + offset, draw_y)!
        # So the glyph bitmap height MUST include top empty space from y=oy down to by1!
        top_y = min(oy, by0)
        crop = tmp.crop((bx0, top_y, bx1, by1))
        x_off = bx0 - ox
        # Clamp x_off to int16
        x_off = max(-100, min(100, x_off))
        rendered.append((ch, crop, adv, x_off))

    # Shelf-pack into atlas (width 2048, height power-of-two up to 2048)
    # Sort by height descending for tighter packing, then sort glyphs by codepoint at the end!
    pack_order = sorted(range(len(rendered)), key=lambda i: -(rendered[i][1].height if rendered[i][1] else 0))

    placed = {}  # idx -> (gx, gy, gw, gh)
    cx, cy, row_h = pad, pad, 0
    overflow = 0
    for idx in pack_order:
        ch, crop, adv, x_off = rendered[idx]
        if crop is None:
            # Put space/blank at (0, 0) with w=0 (or 1), h=line_h
            placed[idx] = (0, 0, 1, min(line_h, max_cell_h))
            continue
        gw, gh = crop.size
        if cx + gw + pad > max_atlas_w:
            cx = pad
            cy += row_h + pad
            row_h = 0
        if cy + gh + pad > max_atlas_h:
            overflow += 1
            continue
        placed[idx] = (cx, cy, gw, gh)
        cx += gw + pad
        if gh > row_h:
            row_h = gh

    if overflow > 0:
        raise ValueError(f"Font atlas overflowed {max_atlas_w}x{max_atlas_h} by {overflow} glyphs (em={em_size}, count={len(sorted_cps)})")

    used_h = cy + row_h + pad
    # Round atlas height up to next power of 2 (min 128, max max_atlas_h)
    atlas_h = 128
    while atlas_h < used_h and atlas_h < max_atlas_h:
        atlas_h *= 2
    atlas_w = max_atlas_w

    # Create RGBA atlas: RGB = 255,255,255, A = alpha mask (standard GM:S 1.4 font texture!)
    alpha_img = Image.new("L", (atlas_w, atlas_h), 0)
    glyphs = []
    for idx, (ch, crop, adv, x_off) in enumerate(rendered):
        gx, gy, gw, gh = placed[idx]
        if crop is not None:
            alpha_img.paste(crop, (gx, gy))
        glyphs.append((ch, gx, gy, gw, gh, adv, x_off))

    white = Image.new("L", (atlas_w, atlas_h), 255)
    rgba = Image.merge("RGBA", (white, white, white, alpha_img))
    bio = io.BytesIO()
    rgba.save(bio, format="PNG", optimize=False, compress_level=6)
    return bio.getvalue(), atlas_w, atlas_h, glyphs


def build_font_chunk_and_atlases(
    builder,
    *,
    all_chars: set[int],
    large_font_chars: set[int],
    location_font_chars: set[int] | None = None,
    start_tpag_idx: int,
    start_txtr_idx: int,
) -> tuple[bytes, list[tuple[int, ...]], list[bytes]]:
    """Build replacement FONT chunk body (with relative internal ptrs, str_ids, and tpag_indices),
    plus extra TPAG items and extra TXTR PNGs.
    """
    d = builder.orig
    foff, _ = builder.chunks["FONT"]
    fcnt = struct.unpack_from("<I", d, foff)[0]
    fptrs = struct.unpack_from(f"<{fcnt}I", d, foff + 4)

    # Read original metadata for all 48 fonts
    orig_fonts = []
    for i, fp in enumerate(fptrs):
        name_ptr, disp_ptr, em_size, bold, italic, rstart, charset, aa, rend, tpag_ptr, sx, sy, gcnt = (
            struct.unpack_from("<IIIiiHBBIIffI", d, fp)
        )
        # Measure original line height from space glyph (glyph[0])
        g0_ptr = struct.unpack_from("<I", d, fp + 44)[0]
        _, _, _, _, g0_h, _, _, _ = struct.unpack_from("<6HhH", d, g0_ptr)
        name_sid = builder.str_ptr_to_id[name_ptr]
        disp_sid = builder.str_ptr_to_id[disp_ptr]
        disp_str = builder.orig_strings[disp_sid].decode("utf-8", errors="replace")
        name_str = builder.orig_strings[name_sid].decode("utf-8", errors="replace")
        orig_fonts.append({
            "idx": i,
            "name": name_str,
            "disp": disp_str,
            "name_sid": name_sid,
            "disp_sid": disp_sid,
            "em_size": em_size,
            "bold": bool(bold),
            "italic": bool(italic),
            "aa": aa,
            "sx": sx,
            "sy": sy,
            "orig_line_h": g0_h,
            "is_sans": disp_str in SANS_DISPLAY_NAMES,
        })

    # Bake all 48 fonts at NATIVE 1:1 pixel scale (sx = sy = 1.0) into 11 compact shared master atlases (~104 MB RGBA).
    # CRITICAL GM:S 1.4 rule: string_width() returns unscaled glyph shift (ignoring FONT sx/sy), while draw_text()
    # applies sx/sy! Keeping sx = sy = 1.0 guarantees BOTH razor-sharp native pixels (zero bilinear blur) AND exact
    # string_width() alignment (fixes drop-cap DialogueHeadingFirstLetter overlap on all 6,712 headings!).
    extra_tpags = []
    extra_pngs = []
    style_cache = {}  # master_key -> (tpag_idx, glyphs, rstart, rend)
    font_baked = []

    ascii_cps = set(range(32, 128))
    for fm in orig_fonts:
        em = fm["em_size"]
        if em >= 60 and location_font_chars:
            # Giant location banner (fLocation): native em=52 (~69px), 362 chars in 2048x1024 (8 MB)
            master_key = ("location_banner", False, True, False, 52, 700, 2048, 1024, "location")
            cps = sorted(ascii_cps | location_font_chars)
        elif fm["is_sans"]:
            if em >= 22:
                # Map sans (fMap / fMapBack): native em=22 (~29px) in 2048x1024/2048
                master_key = ("sans_map", True, True, False, 22, 650, 2048, 2048, "large")
                cps = sorted(ascii_cps | large_font_chars)
            else:
                # UI sans (fFloatingDamage / fTrickster / Arial): native em=14 (~19px) in 2048x1024 (8 MB)
                master_key = ("sans_ui", True, False, False, 14, 550, 2048, 1024, "full")
                cps = sorted(ascii_cps | all_chars)
        elif fm["italic"]:
            # Italic dialogue/choices (bumped from 11pt -> crisp native 13pt / 17px) in 2048x1024 (8 MB)
            master_key = ("serif_italic_13", False, False, True, 13, 520, 2048, 1024, "full")
            cps = sorted(ascii_cps | all_chars)
        elif fm["bold"]:
            if em >= 24:
                # Drop-cap heading first letter & large combat (fFirstLetterOfDialogueHeading): native em=23 (~31px) in 2048x1024 (8 MB)
                master_key = ("serif_dropcap_23", False, True, False, 23, 700, 2048, 1024, "large")
                cps = sorted(ascii_cps | large_font_chars)
            elif em >= 16:
                # Start menu, dialogue headings, logbook headings (fStartMenu / fDialogueHeading): native em=17 (~23px) in 2048x2048 (16 MB)
                master_key = ("serif_heading_17", False, True, False, 17, 700, 2048, 2048, "full")
                cps = sorted(ascii_cps | all_chars)
            elif em <= 10:
                # Compact HUD / stat / crew bold labels (fGeorgia / fLowerCrewName): native em=11 (~15px) in 2048x1024 (8 MB)
                master_key = ("serif_bold_11", False, True, False, 11, 650, 2048, 1024, "full")
                cps = sorted(ascii_cps | all_chars)
            else:
                # Standard bold dialogue/date/challenge (fDialogueBold / fDateFont / fChallengeText): native em=13 (~17px) in 2048x1024 (8 MB)
                master_key = ("serif_bold_13", False, True, False, 13, 680, 2048, 1024, "full")
                cps = sorted(ascii_cps | all_chars)
        else:
            if em >= 15:
                # Larger dialogue settings (fBiggestDialogue / fActualBiggestDialogue): native em=16 (~21px) in 2048x2048 (16 MB)
                master_key = ("serif_reg_16", False, False, False, 16, 550, 2048, 2048, "full")
                cps = sorted(ascii_cps | all_chars)
            elif em >= 13:
                # Medium dialogue & option titles (fBiggerDialogue / fButtonTitle): native em=14 (~19px) in 2048x1024 (8 MB)
                master_key = ("serif_reg_14", False, False, False, 14, 550, 2048, 1024, "full")
                cps = sorted(ascii_cps | all_chars)
            else:
                # Default dialogue body (fDialogue / fDialogueSmall): bumped 11pt -> crisp native em=13 (~17px) in 2048x1024 (8 MB)
                master_key = ("serif_reg_13", False, False, False, 13, 550, 2048, 1024, "full")
                cps = sorted(ascii_cps | all_chars)

        if master_key not in style_cache:
            _, m_sans, m_bold, m_italic, target_em, m_weight, atlas_w_lim, atlas_h_lim, _ = master_key
            eff_em = target_em
            while True:
                try:
                    png_bytes, aw, ah, glyphs = bake_font_atlas(
                        is_sans=m_sans,
                        em_size=eff_em,
                        bold=m_bold,
                        italic=m_italic,
                        codepoints=cps,
                        target_line_h=None,
                        max_atlas_w=atlas_w_lim,
                        max_atlas_h=atlas_h_lim,
                        weight=m_weight,
                    )
                    break
                except ValueError:
                    if eff_em <= 10:
                        raise
                    eff_em -= 1
            sheet_id = start_txtr_idx + len(extra_pngs)
            extra_pngs.append(png_bytes)
            tpag_idx = start_tpag_idx + len(extra_tpags)
            extra_tpags.append((0, 0, aw, ah, 0, 0, aw, ah, aw, ah, sheet_id))
            rstart = glyphs[0][0]
            rend = glyphs[-1][0]
            style_cache[master_key] = (tpag_idx, glyphs, rstart, rend)
        tpag_idx, glyphs, rstart, rend = style_cache[master_key]
        # Strictly 1.0 native scale so draw_text() and string_width() match pixel-for-pixel with zero blur!
        font_baked.append((fm, (tpag_idx, glyphs, rstart, rend, 1.0)))

    # Serialize FONT chunk body using local offsets (relative to FONT body start)
    # Builder pass 2 converts: font_ptrs[i] += fbase, name_sid -> str_ptr, disp_sid -> str_ptr, tpag_idx -> tpag_ptr, glyph_ptrs += fbase!
    out = bytearray(4 + fcnt * 4)
    struct.pack_into("<I", out, 0, fcnt)
    for i, (fm, (tpag_idx, glyphs, rstart, rend, scale_mult)) in enumerate(font_baked):
        # Align each font entry to 4 bytes
        while len(out) % 4 != 0:
            out.append(0)
        frel = len(out)
        struct.pack_into("<I", out, 4 + i * 4, frel)
        gcnt = len(glyphs)
        # Header: 44 bytes (name_sid, disp_sid, em_size, bold, italic, rstart, charset, aa, rend, tpag_idx, sx, sy, gcnt)
        # Note: range_end is uint32 at +24, tpag_idx at +28, sx at +32, sy at +36, gcnt at +40
        out.extend(struct.pack(
            "<IIIiiHBBIIffI",
            fm["name_sid"],
            fm["disp_sid"],
            fm["em_size"],
            1 if fm["bold"] else 0,
            1 if fm["italic"] else 0,
            rstart,
            0,  # charset
            fm["aa"],
            rend,
            tpag_idx,
            fm["sx"] * scale_mult,
            fm["sy"] * scale_mult,
            gcnt,
        ))
        gptrs_pos = len(out)
        out.extend(b"\x00" * (gcnt * 4))
        for gi, (ch, gx, gy, gw, gh, shift, offset) in enumerate(glyphs):
            grel = len(out)
            struct.pack_into("<I", out, gptrs_pos + gi * 4, grel)
            out.extend(struct.pack("<6HhH", ch, gx, gy, gw, gh, shift, offset, 0))
    while len(out) % 4 != 0:
        out.append(0)

    return bytes(out), extra_tpags, extra_pngs


if __name__ == "__main__":
    # Quick smoke test baking 500 common Chinese chars + ASCII at em=11 & em=18
    sample = "重门之室欢迎来到大屋你驾驶着一辆依靠机械足在黑暗中爬行的蒸汽机车探索九十余座奇异城邦检定成功失败消耗燃料理智生命船员日记货物情报关系声望神明注视，。！？；：、（）【】《》“”‘’—…"
    cps = sorted(set(range(32, 128)) | {ord(c) for c in sample})
    png_b, aw, ah, glyphs = bake_font_atlas(is_sans=False, em_size=11, bold=False, italic=False, codepoints=cps, target_line_h=18)
    print(f"[OK] Baked em=11 serif atlas: {aw}x{ah}, {len(glyphs)} glyphs, PNG={len(png_b):,} bytes")
    png_i, aw2, ah2, glyphs2 = bake_font_atlas(is_sans=False, em_size=13, bold=True, italic=True, codepoints=cps, target_line_h=20)
    print(f"[OK] Baked em=13 bold-italic atlas: {aw2}x{ah2}, {len(glyphs2)} glyphs, PNG={len(png_i):,} bytes")
