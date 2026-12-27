"""Export all SPRT frames, BGND textures, and external Game/Images PNGs with engine provenance."""
import io
import json
import shutil
import struct
import sys
from pathlib import Path
from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
from gm_tools import GMDataWin

PROJECT_DIR = Path(r"D:\StaticHanHua\Projects\a-house-of-many-doors")
EXPORT_DIR = PROJECT_DIR / "ImageText" / "exported"
PROVENANCE_PATH = PROJECT_DIR / "ImageText" / "provenance.json"


def extract_png_bytes(data: bytes, offset: int) -> bytes:
    assert data[offset : offset + 8] == b"\x89PNG\r\n\x1a\n", f"Not PNG at 0x{offset:X}"
    pos = offset + 8
    while pos < len(data):
        length = struct.unpack_from(">I", data, pos)[0]
        ctype = data[pos + 4 : pos + 8]
        pos += 12 + length
        if ctype == b"IEND":
            break
    return data[offset:pos]


def main():
    gm = GMDataWin()
    if EXPORT_DIR.exists():
        shutil.rmtree(EXPORT_DIR)
    (EXPORT_DIR / "external").mkdir(parents=True, exist_ok=True)
    (EXPORT_DIR / "bgnd").mkdir(parents=True, exist_ok=True)
    (EXPORT_DIR / "sprt").mkdir(parents=True, exist_ok=True)

    # Load all TXTR sheets into PIL Images
    toff, _ = gm.chunks["TXTR"]
    tcnt = struct.unpack_from("<I", gm.data, toff)[0]
    tptrs = struct.unpack_from(f"<{tcnt}I", gm.data, toff + 4)
    sheets = []
    for i, tp in enumerate(tptrs):
        _, png_off = struct.unpack_from("<II", gm.data, tp)
        png_bytes = extract_png_bytes(gm.data, png_off)
        sheets.append(Image.open(io.BytesIO(png_bytes)).convert("RGBA"))
    print(f"Loaded {len(sheets)} TXTR sheets")

    # Map TPAG ptr -> index
    poff, _ = gm.chunks["TPAG"]
    pcnt = struct.unpack_from("<I", gm.data, poff)[0]
    pptrs = struct.unpack_from(f"<{pcnt}I", gm.data, poff + 4)
    tpag_ptr_to_idx = {ptr: idx for idx, ptr in enumerate(pptrs)}

    def crop_tpag(tpag_ptr: int):
        sx, sy, sw, sh, dx, dy, dw, dh, bw, bh, sheet_id = struct.unpack_from("<11H", gm.data, tpag_ptr)
        crop = sheets[sheet_id].crop((sx, sy, sx + sw, sy + sh))
        canvas = Image.new("RGBA", (max(bw, 1), max(bh, 1)), (0, 0, 0, 0))
        if sw > 0 and sh > 0:
            if (dw, dh) != (sw, sh) and dw > 0 and dh > 0:
                crop = crop.resize((dw, dh), Image.Resampling.NEAREST)
            canvas.paste(crop, (dx, dy))
        meta = {
            "tpag_index": tpag_ptr_to_idx.get(tpag_ptr, -1),
            "tpag_ptr": tpag_ptr,
            "sheet_id": sheet_id,
            "src_box": [sx, sy, sx + sw, sy + sh],
            "dst_pos": [dx, dy, dw, dh],
            "bound": [bw, bh],
        }
        return canvas, meta

    provenance = {}
    exported = 0

    # 1. External Game/Images/*.png
    ext_dir = PROJECT_DIR / "Game" / "Images"
    for p in sorted(ext_dir.glob("*.png")):
        rel = f"external/{p.name}"
        shutil.copy2(p, EXPORT_DIR / rel)
        provenance[rel] = {
            "source_kind": "external_png",
            "game_rel_path": f"Images/{p.name}",
        }
        exported += 1

    # 2. BGND
    boff, _ = gm.chunks["BGND"]
    bcnt = struct.unpack_from("<I", gm.data, boff)[0]
    bptrs = struct.unpack_from(f"<{bcnt}I", gm.data, boff + 4)
    for bi, bp in enumerate(bptrs):
        nptr, trans, smooth, preload, tpag_ptr = struct.unpack_from("<IIIII", gm.data, bp)
        bname = gm.read_str_at_ptr(nptr)
        if tpag_ptr == 0:
            continue
        img, meta = crop_tpag(tpag_ptr)
        rel = f"bgnd/{bi:03d}_{bname}.png"
        img.save(EXPORT_DIR / rel)
        provenance[rel] = {
            "source_kind": "bgnd",
            "bgnd_index": bi,
            "bgnd_name": bname,
            **meta,
        }
        exported += 1

    # 3. SPRT (all frames)
    soff, _ = gm.chunks["SPRT"]
    scnt = struct.unpack_from("<I", gm.data, soff)[0]
    sptrs = struct.unpack_from(f"<{scnt}I", gm.data, soff + 4)
    for si, sp in enumerate(sptrs):
        nptr = struct.unpack_from("<I", gm.data, sp)[0]
        sname = gm.read_str_at_ptr(nptr)
        tpag_cnt = struct.unpack_from("<I", gm.data, sp + 56)[0]
        frame_ptrs = struct.unpack_from(f"<{tpag_cnt}I", gm.data, sp + 60)
        for fi, tpag_ptr in enumerate(frame_ptrs):
            if tpag_ptr == 0:
                continue
            img, meta = crop_tpag(tpag_ptr)
            rel = f"sprt/{si:03d}_{sname}_f{fi:03d}.png"
            img.save(EXPORT_DIR / rel)
            provenance[rel] = {
                "source_kind": "sprt",
                "sprt_index": si,
                "sprt_name": sname,
                "frame_index": fi,
                "frame_count": tpag_cnt,
                **meta,
            }
            exported += 1

    PROVENANCE_PATH.write_text(json.dumps(provenance, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[OK] Exported {exported:,} images to {EXPORT_DIR}")
    print(f"[OK] Wrote provenance to {PROVENANCE_PATH}")


if __name__ == "__main__":
    main()
