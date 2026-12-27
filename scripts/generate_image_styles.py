"""Generate cleanup_styles_v2.json, draw_styles.json, and helper masks/refs for staged_patch."""
import hashlib
import json
from pathlib import Path
import numpy as np
from PIL import Image

PROJ = Path(r"D:\StaticHanHua\Projects\a-house-of-many-doors")
MANIFEST = PROJ / "ImagePatch" / "build-v1" / "IMAGE_PATCH_MANIFEST.json"
EXP = PROJ / "ImageText" / "exported"
OUT_DIR = PROJ / "ImagePatch"
HELPERS = OUT_DIR / "helpers"
HELPERS.mkdir(parents=True, exist_ok=True)

SANS_FONT = "D:/StaticHanHua/Tools/Fonts/NotoSC/NotoSansSC-variable.ttf"


def save_png_sha(arr: np.ndarray, mode: str, path: Path) -> tuple[str, str]:
    Image.fromarray(arr, mode).save(path)
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    return path.as_posix(), sha


def make_gauge_helpers(src_rel: str, name: str, bar_ys: list[tuple[int, int]], x_range: tuple[int, int]):
    """Build exact clean reference (left bar pixel [32,39,45,204] inside each bar's left text region) + erase_mask."""
    im = np.array(Image.open(EXP / src_rel).convert("RGBA"))
    h, w = im.shape[:2]
    ref = im.copy()
    mask = np.zeros((h, w), dtype=np.uint8)
    x0, x1 = x_range
    # Left bar segment exact clean RGBA from the clean top/bottom interior of left bar (x=66..74)
    sample_px = np.array([32, 39, 45, 204], dtype=np.uint8)
    for y0, y1 in bar_ys:
        sub_a = im[y0:y1, x0:x1, 3]
        inside = sub_a > 120
        # Preserve diagonal boundary if x1 extends past the left darker segment (R > 48 & G > 53 & B > 58 & A < 220)
        sub_rgb = im[y0:y1, x0:x1, :3]
        is_right_seg = (sub_rgb[..., 0] >= 50) & (sub_rgb[..., 0] <= 60) & (sub_rgb[..., 1] >= 56) & (sub_rgb[..., 1] <= 66) & (sub_rgb[..., 2] >= 62) & (sub_rgb[..., 2] <= 72)
        target = inside & (~is_right_seg)
        ref_sub = ref[y0:y1, x0:x1]
        ref_sub[target] = sample_px
        ref[y0:y1, x0:x1] = ref_sub
        m_sub = mask[y0:y1, x0:x1]
        m_sub[target] = 255
        mask[y0:y1, x0:x1] = m_sub
    ref_p, ref_sha = save_png_sha(ref, "RGBA", HELPERS / f"{name}_ref.png")
    msk_p, msk_sha = save_png_sha(mask, "L", HELPERS / f"{name}_mask.png")
    return ref_p, ref_sha, msk_p, msk_sha


def make_memoirs_helper(src_rel: str, name: str, box: tuple[int, int, int, int]):
    """Build exact clean reference for sMemoirs/sMemoirsDown by copying clean left/right horizontal strip per row."""
    im = np.array(Image.open(EXP / src_rel).convert("RGBA"))
    h, w = im.shape[:2]
    x0, y0, x1, y1 = box
    ref = im.copy()
    mask = np.zeros((h, w), dtype=np.uint8)
    for ry in range(max(0, y0), min(h, y1)):
        left_px = np.median(im[ry, max(0, x0 - 30):max(1, x0 - 8)], axis=0)
        right_px = np.median(im[ry, min(w - 1, x1 + 8):min(w, x1 + 30)], axis=0)
        for rx in range(x0, x1):
            t = (rx - x0) / max(1, (x1 - x0 - 1))
            ref[ry, rx] = np.clip(left_px * (1 - t) + right_px * t, 0, 255).astype(np.uint8)
    mask[y0:y1, x0:x1] = 255
    ref_p, ref_sha = save_png_sha(ref, "RGBA", HELPERS / f"{name}_ref.png")
    msk_p, msk_sha = save_png_sha(mask, "L", HELPERS / f"{name}_mask.png")
    return ref_p, ref_sha, msk_p, msk_sha


def make_tarot_helpers():
    """Build exact clean reference for the vertical TAROT signboard on buzzardsOmen.png + erase_mask."""
    im = np.array(Image.open(EXP / "external/buzzardsOmen.png").convert("RGBA"))
    h, w = im.shape[:2]
    # Find bright white-pink signboard pixels inside the TAROT box [816..908, 408..692]
    # The signboard pixels have R > 210 and B > 170 (letters are pink [246, 137, 199], signboard bg is [254, 198, 251])
    sub = im[408:692, 816:908]
    is_sign = (sub[..., 0] > 205) & (sub[..., 2] > 165)
    # Letters are inside the sign where G < 190
    is_letter = is_sign & (sub[..., 1] < 192)
    # Dilate is_letter by 4px within is_sign to catch anti-aliased letter edges completely
    import cv2
    lmask = cv2.dilate(is_letter.astype(np.uint8) * 255, np.ones((7, 7), np.uint8), iterations=1) > 0
    lmask &= is_sign
    # Clean background of signboard: smooth horizontal median of non-letter sign pixels per row
    ref = im.copy()
    for ry in range(sub.shape[0]):
        clean_cols = is_sign[ry] & (~lmask[ry])
        if clean_cols.sum() >= 3:
            fill_rgb = np.median(sub[ry, clean_cols, :3], axis=0).astype(np.uint8)
        else:
            fill_rgb = np.array([254, 198, 251], dtype=np.uint8)
        if lmask[ry].any():
            ref[408 + ry, 816:908][lmask[ry], :3] = fill_rgb
    mask = np.zeros((h, w), dtype=np.uint8)
    mask[408:692, 816:908][lmask] = 255
    ref_p, ref_sha = save_png_sha(ref, "RGBA", HELPERS / "buzzards_tarot_ref.png")
    msk_p, msk_sha = save_png_sha(mask, "L", HELPERS / "buzzards_tarot_mask.png")
    return ref_p, ref_sha, msk_p, msk_sha


def main():
    m = json.loads(MANIFEST.read_text("utf-8"))
    cleanup_styles: dict[str, dict] = {}
    draw_styles: dict[str, dict] = {}

    sg_ref, sg_ref_sha, sg_msk, sg_msk_sha = make_gauge_helpers(
        "sprt/035_sGauge_f000.png",
        "sGauge",
        [(13, 35), (38, 60), (64, 86)],
        (14, 79),
    )
    eg_ref, eg_ref_sha, eg_msk, eg_msk_sha = make_gauge_helpers(
        "sprt/042_sEnemyGauge_f000.png",
        "sEnemyGauge",
        [(13, 35), (38, 60)],
        (14, 81),
    )
    t_ref, t_ref_sha, t_msk, t_msk_sha = make_tarot_helpers()

    for f in m["files"]:
        iid = f["image_id"]
        src0 = f["sources"][0]["path"]
        fam = src0.split("_f")[0] if "_f" in src0 else src0

        if fam in (
            "sprt/046_sHeartlightGUI",
            "sprt/047_sHeartlightAnimated",
            "sprt/054_sFlaresOnly",
            "sprt/055_sGloryOnly",
            "sprt/535_sBoardButton",
            "sprt/536_sFleeButton",
        ):
            cleanup_styles[iid] = {
                "clear_transparent_bg": False,
                "erase_inks": ["light", "dark"],
                "erase_padding": 5 if fam == "sprt/535_sBoardButton" else 4,
                "inpaint": "telea",
                "inpaint_margin": 8,
            }
            draw_styles[iid] = {
                "text_rgba": [252, 252, 252, 255],
                "shadow": {"offset": [0, 1], "rgba": [15, 20, 25, 210], "blur": 2},
                "halo": {"alpha": 0},
                "blend": "normal",
                "font_weight": 600,
                "size_scale": 1.05 if fam == "sprt/055_sGloryOnly" else 1.2,
                "tracking": 0.04 if fam == "sprt/055_sGloryOnly" else 0.08,
            }
        elif fam in ("sprt/025_sMemoirs", "sprt/026_sMemoirsDown"):
            entries = [e for e in m["entries"] if e["image_id"] == iid]
            rows_clean = {}
            rows_draw = {}
            for e in entries:
                rno = str(e["csv_row"])
                if rno == "9":  # NOTES on semi-transparent fading top tab
                    bx0, by0, bx1, by1 = [int(round(v)) for v in e["box"]]
                    m_ref, m_ref_sha, m_msk, m_msk_sha = make_memoirs_helper(
                        src0, f"memoirs_{iid[:8]}", (bx0 - 2, by0 - 2, bx1 + 2, by1 + 2)
                    )
                    rows_clean[rno] = {
                        "clear_transparent_bg": False,
                        "erase_mask": m_msk,
                        "erase_mask_sha256": m_msk_sha,
                        "inpaint": "reference",
                        "inpaint_reference": m_ref,
                        "inpaint_reference_sha256": m_ref_sha,
                        "inpaint_reference_alpha": True,
                    }
                    rows_draw[rno] = {
                        "text_rgba": [232, 226, 212, 255],
                        "shadow": {"offset": [0, 1], "rgba": [40, 38, 36, 150], "blur": 1.5},
                        "halo": {"alpha": 0},
                        "blend": "normal",
                        "font_weight": 600,
                        "size_scale": 1.08,
                    }
                else:  # LAST VISITED on opaque tan parchment folder
                    rows_clean[rno] = {
                        "clear_transparent_bg": False,
                        "ink": "dark",
                        "erase_padding": 2,
                        "inpaint": "telea",
                        "inpaint_margin": 6,
                    }
                    rows_draw[rno] = {
                        "text_rgba": [110, 96, 78, 255],
                        "halo": {"alpha": 0},
                        "blend": "normal",
                        "font_weight": 600,
                        "size_scale": 1.15,
                    }
            cleanup_styles[iid] = {"rows": rows_clean}
            draw_styles[iid] = {"rows": rows_draw}
        elif fam == "sprt/035_sGauge":
            cleanup_styles[iid] = {
                "clear_transparent_bg": False,
                "erase_mask": sg_msk,
                "erase_mask_sha256": sg_msk_sha,
                "inpaint": "reference",
                "inpaint_reference": sg_ref,
                "inpaint_reference_sha256": sg_ref_sha,
                "inpaint_reference_alpha": True,
            }
            draw_styles[iid] = {
                "text_rgba": [252, 252, 252, 255],
                "shadow": {"offset": [1, 1], "rgba": [12, 16, 20, 210], "blur": 1.5},
                "halo": {"alpha": 0},
                "blend": "normal",
                "font_weight": 600,
                "max_font_size": 15,
                "size_scale": 0.95,
                "align": "center",
            }
        elif fam == "sprt/042_sEnemyGauge":
            cleanup_styles[iid] = {
                "clear_transparent_bg": False,
                "erase_mask": eg_msk,
                "erase_mask_sha256": eg_msk_sha,
                "inpaint": "reference",
                "inpaint_reference": eg_ref,
                "inpaint_reference_sha256": eg_ref_sha,
                "inpaint_reference_alpha": True,
            }
            draw_styles[iid] = {
                "text_rgba": [252, 252, 252, 255],
                "shadow": {"offset": [1, 1], "rgba": [12, 16, 20, 210], "blur": 1.5},
                "halo": {"alpha": 0},
                "blend": "normal",
                "font_weight": 600,
                "max_font_size": 15,
                "size_scale": 0.95,
                "align": "center",
            }
        elif fam == "sprt/015_sLowerCrewBackground":
            cleanup_styles[iid] = {
                "clear_transparent_bg": False,
                "erase_inks": ["light", "dark"],
                "erase_padding": 3,
                "inpaint": "telea",
                "inpaint_margin": 8,
            }
            draw_styles[iid] = {
                "text_rgba": [232, 214, 198, 255],
                "shadow": {"offset": [1, 1], "rgba": [32, 28, 24, 190], "blur": 1},
                "halo": {"alpha": 0},
                "blend": "normal",
                "font_weight": 600,
                "size_scale": 1.25,
            }
        elif fam in ("sprt/513_sPlayerTurnCounter", "sprt/514_sEnemyTurnCounter"):
            cleanup_styles[iid] = {
                "clear_transparent_bg": False,
                "erase_inks": ["light", "dark"],
                "erase_padding": 5 if fam == "sprt/535_sBoardButton" else 4,
                "inpaint": "telea",
                "inpaint_margin": 8,
            }
            draw_styles[iid] = {
                "text_rgba": [252, 252, 252, 255],
                "shadow": {"offset": [1, 1], "rgba": [20, 20, 20, 170], "blur": 1.5},
                "halo": {"alpha": 0},
                "blend": "normal",
                "font_weight": 600,
                "size_scale": 1.15,
            }
        elif fam == "sprt/111_sBackspace":
            cleanup_styles[iid] = {
                "clear_transparent_bg": False,
                "ink": "dark",
                "erase_padding": 3,
                "inpaint": "telea",
                "inpaint_margin": 12,
            }
            draw_styles[iid] = {
                "text_rgba": [32, 32, 32, 255],
                "halo": {"alpha": 0},
                "blend": "normal",
                "font_weight": 600,
                "size_scale": 1.1,
            }
        elif fam == "sprt/594_sGrave":
            cleanup_styles[iid] = {
                "clear_transparent_bg": False,
                "ink": "dark",
                "erase_outline": False,
                "erase_padding": 2,
                "inpaint": "flat",
                "flat_rgba": [204, 204, 204],
            }
            draw_styles[iid] = {
                "text_rgba": [122, 122, 122, 255],
                "stroke_width": 0,
                "halo": {"alpha": 0},
                "blend": "normal",
                "font_weight": 600,
            }
        elif fam == "sprt/427_sHelpWanted":
            cleanup_styles[iid] = {
                "clear_transparent_bg": False,
                "ink": "dark",
                "erase_padding": 2,
                "inpaint": "telea",
                "inpaint_margin": 4,
            }
            draw_styles[iid] = {
                "font": SANS_FONT,
                "font_weight": 600,
                "text_rgba": [24, 22, 20, 255],
                "halo": {"alpha": 0.08, "radius": 1.2},
                "blend": "normal",
                "size_scale": 1.15,
            }
        elif fam == "external/buzzardsOmen.png":
            cleanup_styles[iid] = {
                "clear_transparent_bg": False,
                "rows": {
                    "1": {
                        "ink": "light",
                        "erase_padding": 5,
                        "inpaint": "flat",
                        "flat_rgba": [118, 0, 253],
                    },
                    "2": {
                        "erase_mask": t_msk,
                        "erase_mask_sha256": t_msk_sha,
                        "inpaint": "reference",
                        "inpaint_reference": t_ref,
                        "inpaint_reference_sha256": t_ref_sha,
                    },
                    "3": {
                        "ink": "light",
                        "erase_padding": 8,
                        "inpaint": "telea",
                        "inpaint_margin": 16,
                    },
                },
            }
            draw_styles[iid] = {
                "rows": {
                    "1": {
                        "font": SANS_FONT,
                        "font_weight": 600,
                        "text_rgba": [220, 245, 255, 255],
                        "halo": {"alpha": 0.65, "radius": 6, "rgba": [95, 190, 255, 255]},
                        "blend": "normal",
                    },
                    "2": {
                        "font": SANS_FONT,
                        "font_weight": 700,
                        "angle": 0,
                        "line_breaks": [1],
                        "line_spacing": 1.35,
                        "max_font_size": 74,
                        "align": "center",
                        "text_rgba": [235, 80, 180, 255],
                        "halo": {"alpha": 0.4, "radius": 4, "rgba": [255, 165, 235, 255]},
                        "blend": "normal",
                    },
                    "3": {
                        "font": SANS_FONT,
                        "font_weight": 600,
                        "text_rgba": [245, 205, 255, 255],
                        "halo": {"alpha": 0.55, "radius": 5, "rgba": [205, 85, 255, 255]},
                        "blend": "normal",
                    },
                }
            }
        elif fam in ("sprt/509_sMissNotification", "sprt/510_sHaNotification", "sprt/559_sAlpha"):
            cleanup_styles[iid] = {
                "clear_transparent_bg": True,
                "preserve_rules": False,
            }
            if fam == "sprt/509_sMissNotification":
                draw_styles[iid] = {
                    "text_rgba": [10, 10, 10, 255],
                    "halo": {"alpha": 0},
                    "blend": "normal",
                    "font_weight": 700,
                }
            elif fam in ("sprt/510_sHaNotification", "sprt/559_sAlpha"):
                draw_styles[iid] = {
                    "text_rgba": [255, 255, 255, 255],
                    "halo": {"alpha": 0},
                    "blend": "normal",
                    "font_weight": 700,
                }

    (OUT_DIR / "cleanup_styles_v2.json").write_text(json.dumps(cleanup_styles, indent=2, ensure_ascii=False), "utf-8")
    (OUT_DIR / "draw_styles.json").write_text(json.dumps(draw_styles, indent=2, ensure_ascii=False), "utf-8")
    print(f"Wrote cleanup_styles_v2 ({len(cleanup_styles)} imgs) and draw_styles ({len(draw_styles)} imgs)")


if __name__ == "__main__":
    main()
