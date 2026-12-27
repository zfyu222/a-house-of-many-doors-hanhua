"""Exact GameMaker: Studio 1.4 (bytecode v15) data.win builder, pointer relocator, and font/bytecode patcher.

Self-test mode rebuilds unmodified data.win and asserts byte-for-byte SHA-256 identity.
"""
import hashlib
import io
import struct
import sys
from pathlib import Path

DATA_WIN_DEFAULT = Path(r"D:\StaticHanHua\Projects\a-house-of-many-doors\Game\data.win")

CHUNK_ORDER = [
    "GEN8", "OPTN", "LANG", "EXTN", "SOND", "AGRP", "SPRT", "BGND",
    "PATH", "SCPT", "GLOB", "SHDR", "FONT", "TMLN", "OBJT", "ROOM",
    "DAFL", "TPAG", "CODE", "VARI", "FUNC", "STRG", "TXTR", "AUDO",
]


def u32(buf, off):
    return struct.unpack_from("<I", buf, off)[0]


def put_u32(buf, off, val):
    struct.pack_into("<I", buf, off, val)


def extract_png_span(data: bytes, offset: int) -> tuple[int, int]:
    assert data[offset : offset + 8] == b"\x89PNG\r\n\x1a\n", f"Bad PNG at 0x{offset:X}"
    pos = offset + 8
    while pos < len(data):
        length = struct.unpack_from(">I", data, pos)[0]
        ctype = data[pos + 4 : pos + 8]
        pos += 12 + length
        if ctype == b"IEND":
            break
    return offset, pos


class GMDataWinBuilder:
    def __init__(self, path: Path = DATA_WIN_DEFAULT):
        self.orig = Path(path).read_bytes()
        self.chunks: dict[str, tuple[int, int]] = {}
        self._parse_chunks()
        self._index_orig_tables()

    def _parse_chunks(self):
        magic, total_size = struct.unpack_from("<4sI", self.orig, 0)
        assert magic == b"FORM"
        pos = 8
        end = 8 + total_size
        order = []
        while pos < end:
            name = self.orig[pos : pos + 4].decode("ascii")
            size = u32(self.orig, pos + 4)
            self.chunks[name] = (pos + 8, size)
            order.append(name)
            pos += 8 + size
        assert order == CHUNK_ORDER, f"Unexpected chunk order: {order}"

    def _index_orig_tables(self):
        d = self.orig
        # STRG: map orig body ptr (sp + 4) -> str_id
        soff, _ = self.chunks["STRG"]
        scnt = u32(d, soff)
        self.orig_str_ptrs = list(struct.unpack_from(f"<{scnt}I", d, soff + 4))
        self.orig_strings: list[bytes] = []
        self.str_ptr_to_id: dict[int, int] = {}
        for i, sp in enumerate(self.orig_str_ptrs):
            ln = u32(d, sp)
            self.orig_strings.append(d[sp + 4 : sp + 4 + ln])
            self.str_ptr_to_id[sp + 4] = i

        # TPAG: map orig item ptr -> tpag_idx
        poff, _ = self.chunks["TPAG"]
        pcnt = u32(d, poff)
        self.orig_tpag_ptrs = list(struct.unpack_from(f"<{pcnt}I", d, poff + 4))
        self.tpag_ptr_to_idx = {ptr: i for i, ptr in enumerate(self.orig_tpag_ptrs)}

    def get_chunk_bytes(self, name: str) -> bytearray:
        off, sz = self.chunks[name]
        return bytearray(self.orig[off : off + sz])

    def rebuild(
        self,
        *,
        extra_strings: list[bytes] | None = None,
        new_fonts_bytes: bytes | None = None,
        extra_tpag_items: list[tuple[int, ...]] | None = None,
        modified_tpag_items: dict[int, tuple[int, ...]] | None = None,
        extra_txtr_pngs: list[bytes] | None = None,
        modified_txtr_pngs: dict[int, bytes] | None = None,
        code_bytes_override: bytes | None = None,
        vari_bytes_override: bytes | None = None,
        func_bytes_override: bytes | None = None,
        scpt_extra: list[tuple[int, int]] | None = None,  # list of (str_id, code_id)
        gen8_display_name_str_id: int | None = None,
        code_push_s_patches: dict[int, int] | None = None,  # orig_file_addr -> new_str_id
    ) -> bytes:
        """Rebuild entire data.win with exact pointer relocation across all 24 chunks."""
        d = self.orig
        extra_strings = extra_strings or []
        extra_tpag_items = extra_tpag_items or []
        modified_tpag_items = modified_tpag_items or {}
        extra_txtr_pngs = extra_txtr_pngs or []
        modified_txtr_pngs = modified_txtr_pngs or {}
        scpt_extra = scpt_extra or []
        code_push_s_patches = code_push_s_patches or {}

        # ------------------------------------------------------------------
        # Step 1: Prepare each chunk's body (with placeholders for cross-chunk ptrs)
        # ------------------------------------------------------------------
        bodies: dict[str, bytearray] = {}
        for name in CHUNK_ORDER:
            bodies[name] = self.get_chunk_bytes(name)

        # SCPT: if adding new scripts, rebuild SCPT body (count + ptrs + entries)
        if scpt_extra:
            old_off, _ = self.chunks["SCPT"]
            old_cnt = u32(d, old_off)
            old_ptrs = struct.unpack_from(f"<{old_cnt}I", d, old_off + 4)
            entries = []
            for p in old_ptrs:
                nptr, cid = struct.unpack_from("<Ii", d, p)
                entries.append((self.str_ptr_to_id[nptr], cid))
            for sid, cid in scpt_extra:
                entries.append((sid, cid))
            new_cnt = len(entries)
            buf = bytearray(4 + new_cnt * 4 + new_cnt * 8)
            put_u32(buf, 0, new_cnt)
            # We'll fill absolute ptrs in pass 2; store str_id temporarily in name_ptr slot
            base = 4 + new_cnt * 4
            for i, (sid, cid) in enumerate(entries):
                struct.pack_into("<Ii", buf, base + i * 8, sid, cid)
            bodies["SCPT"] = buf

        # FONT: if replaced, caller supplies complete FONT body with local self-ptrs, str_ids, tpag_indices
        # (handled cleanly in pass 2)
        if new_fonts_bytes is not None:
            bodies["FONT"] = bytearray(new_fonts_bytes)

        # TPAG: rebuild if modified or extra items added
        if extra_tpag_items or modified_tpag_items:
            old_cnt = len(self.orig_tpag_ptrs)
            items = [list(struct.unpack_from("<11H", d, p)) for p in self.orig_tpag_ptrs]
            for idx, vals in modified_tpag_items.items():
                items[idx] = list(vals)
            for vals in extra_tpag_items:
                items.append(list(vals))
            new_cnt = len(items)
            buf = bytearray(4 + new_cnt * 4 + new_cnt * 22)
            put_u32(buf, 0, new_cnt)
            base = 4 + new_cnt * 4
            for i, vals in enumerate(items):
                struct.pack_into("<11H", buf, base + i * 22, *vals)
            bodies["TPAG"] = buf

        # CODE
        if code_bytes_override is not None:
            bodies["CODE"] = bytearray(code_bytes_override)
        elif code_push_s_patches:
            old_code_off = self.chunks["CODE"][0]
            cbuf = bodies["CODE"]
            for orig_addr, new_sid in code_push_s_patches.items():
                rel = orig_addr - old_code_off
                assert 0 <= rel < len(cbuf) - 8
                w = u32(cbuf, rel)
                assert ((w >> 24) & 0xFF) == 0xC0 and ((w >> 16) & 0x0F) == 6, f"Not Push.s at 0x{orig_addr:X}"
                put_u32(cbuf, rel + 4, new_sid)

        if vari_bytes_override is not None:
            bodies["VARI"] = bytearray(vari_bytes_override)
        if func_bytes_override is not None:
            bodies["FUNC"] = bytearray(func_bytes_override)

        # STRG: preserve exact original string bytes & padding if no extra_strings; otherwise rebuild STRG
        str_body_rel_offsets: list[int] = []  # relative to STRG body start (ptr to length+4)
        if not extra_strings:
            old_strg_off = self.chunks["STRG"][0]
            for sp in self.orig_str_ptrs:
                str_body_rel_offsets.append(sp - old_strg_off + 4)
        else:
            all_strs = self.orig_strings + extra_strings
            cnt = len(all_strs)
            # Build header + strings (each: uint32 len + bytes + \x00)
            hdr_sz = 4 + cnt * 4
            out = bytearray(hdr_sz)
            put_u32(out, 0, cnt)
            for i, sb in enumerate(all_strs):
                rec_rel = len(out)
                str_body_rel_offsets.append(rec_rel + 4)
                out.extend(struct.pack("<I", len(sb)))
                out.extend(sb)
                out.append(0)
            # Align STRG chunk size to 4 bytes (like GM:S 1.4)
            while len(out) % 4 != 0:
                out.append(0)
            bodies["STRG"] = out

        # TXTR: preserve exact original bytes if no changes; otherwise rebuild TXTR
        txtr_png_rel_offsets: list[int] = []
        if extra_txtr_pngs or modified_txtr_pngs:
            toff, tsz = self.chunks["TXTR"]
            tcnt = u32(d, toff)
            tptrs = struct.unpack_from(f"<{tcnt}I", d, toff + 4)
            scaled_list = []
            png_list = []
            for i, tp in enumerate(tptrs):
                scaled, png_off = struct.unpack_from("<II", d, tp)
                scaled_list.append(scaled)
                if i in modified_txtr_pngs:
                    png_list.append(modified_txtr_pngs[i])
                else:
                    s0, s1 = extract_png_span(d, png_off)
                    png_list.append(d[s0:s1])
            for png_b in extra_txtr_pngs:
                scaled_list.append(0)
                png_list.append(png_b)
            new_tcnt = len(png_list)
            # Layout: cnt(4) + ptrs(4*N) + entries(8*N) + pad to 0x80 + PNG blobs (each aligned to 0x80)
            out = bytearray(4 + new_tcnt * 4 + new_tcnt * 8)
            put_u32(out, 0, new_tcnt)
            # Pad to 128-byte boundary before PNG data
            while len(out) % 128 != 0:
                out.append(0)
            for i, png_b in enumerate(png_list):
                while len(out) % 128 != 0:
                    out.append(0)
                txtr_png_rel_offsets.append(len(out))
                out.extend(png_b)
            while len(out) % 4 != 0:
                out.append(0)
            bodies["TXTR"] = out

        # ------------------------------------------------------------------
        # Step 2: Compute exact new chunk body offsets
        # ------------------------------------------------------------------
        new_offs: dict[str, int] = {}
        pos = 8
        for name in CHUNK_ORDER:
            new_offs[name] = pos + 8
            pos += 8 + len(bodies[name])
        total_file_size = pos

        def delta(name: str) -> int:
            return new_offs[name] - self.chunks[name][0]

        # Build new STRG body ptr table (str_id -> new abs file offset of string text)
        new_str_ptrs = [new_offs["STRG"] + rel for rel in str_body_rel_offsets]

        def remap_str(old_ptr: int) -> int:
            if old_ptr == 0:
                return 0
            return new_str_ptrs[self.str_ptr_to_id[old_ptr]]

        # Build new TPAG item ptr table (tpag_idx -> new abs file offset of TPAG item)
        if extra_tpag_items or modified_tpag_items:
            tpag_cnt = u32(bodies["TPAG"], 0)
            tpag_base = new_offs["TPAG"] + 4 + tpag_cnt * 4
            new_tpag_ptrs = [tpag_base + i * 22 for i in range(tpag_cnt)]
            for i, ptr in enumerate(new_tpag_ptrs):
                put_u32(bodies["TPAG"], 4 + i * 4, ptr)
        else:
            dt = delta("TPAG")
            new_tpag_ptrs = [p + dt for p in self.orig_tpag_ptrs]
            if dt != 0:
                tbuf = bodies["TPAG"]
                for i in range(len(new_tpag_ptrs)):
                    put_u32(tbuf, 4 + i * 4, new_tpag_ptrs[i])

        def remap_tpag(old_ptr: int) -> int:
            if old_ptr == 0:
                return 0
            return new_tpag_ptrs[self.tpag_ptr_to_idx[old_ptr]]

        # ------------------------------------------------------------------
        # Step 3: Relocate EVERY chunk structurally!
        # ------------------------------------------------------------------

        # GEN8: str ptrs at +0x04, +0x08, +0x28, +0x64
        gbuf = bodies["GEN8"]
        for rel in (0x04, 0x08, 0x28, 0x64):
            put_u32(gbuf, rel, remap_str(u32(gbuf, rel)))
        if gen8_display_name_str_id is not None:
            put_u32(gbuf, 0x64, new_str_ptrs[gen8_display_name_str_id])

        # EXTN: 2-level pointer list + strings
        ebuf = bodies["EXTN"]
        eoff_old = self.chunks["EXTN"][0]
        de = delta("EXTN")
        ecnt = u32(ebuf, 0)
        for i in range(ecnt):
            ep_old = u32(ebuf, 4 + i * 4)
            put_u32(ebuf, 4 + i * 4, ep_old + de)
            erel = ep_old - eoff_old
            for srel in (0, 4, 8):
                put_u32(ebuf, erel + srel, remap_str(u32(ebuf, erel + srel)))
            fcnt = u32(ebuf, erel + 12)
            for fi in range(fcnt):
                fp_old = u32(ebuf, erel + 16 + fi * 4)
                put_u32(ebuf, erel + 16 + fi * 4, fp_old + de)
                frel = fp_old - eoff_old
                for srel in (0, 4, 8):
                    put_u32(ebuf, frel + srel, remap_str(u32(ebuf, frel + srel)))
                # kind(4) at +12, func_list cnt at +16
                fncnt = u32(ebuf, frel + 16)
                for fni in range(fncnt):
                    fnp_old = u32(ebuf, frel + 20 + fni * 4)
                    put_u32(ebuf, frel + 20 + fni * 4, fnp_old + de)
                    fnrel = fnp_old - eoff_old
                    put_u32(ebuf, fnrel + 0, remap_str(u32(ebuf, fnrel + 0)))
                    put_u32(ebuf, fnrel + 12, remap_str(u32(ebuf, fnrel + 12)))

        # SOND: cnt + ptrs; each entry: str at +0, +8, +12
        snbuf = bodies["SOND"]
        snoff_old = self.chunks["SOND"][0]
        dsn = delta("SOND")
        sncnt = u32(snbuf, 0)
        for i in range(sncnt):
            p_old = u32(snbuf, 4 + i * 4)
            put_u32(snbuf, 4 + i * 4, p_old + dsn)
            rel = p_old - snoff_old
            for srel in (0, 8, 12):
                put_u32(snbuf, rel + srel, remap_str(u32(snbuf, rel + srel)))

        # AGRP: cnt + ptrs; each entry: str at +0
        abuf = bodies["AGRP"]
        aoff_old = self.chunks["AGRP"][0]
        da = delta("AGRP")
        acnt = u32(abuf, 0)
        for i in range(acnt):
            p_old = u32(abuf, 4 + i * 4)
            put_u32(abuf, 4 + i * 4, p_old + da)
            rel = p_old - aoff_old
            put_u32(abuf, rel, remap_str(u32(abuf, rel)))

        # SPRT: cnt + ptrs; each entry: str at +0, tpag_cnt at +56, tpag_ptrs at +60..
        spbuf = bodies["SPRT"]
        spoff_old = self.chunks["SPRT"][0]
        dsp = delta("SPRT")
        spcnt = u32(spbuf, 0)
        for i in range(spcnt):
            p_old = u32(spbuf, 4 + i * 4)
            put_u32(spbuf, 4 + i * 4, p_old + dsp)
            rel = p_old - spoff_old
            put_u32(spbuf, rel, remap_str(u32(spbuf, rel)))
            tcnt = u32(spbuf, rel + 56)
            for ti in range(tcnt):
                tp = u32(spbuf, rel + 60 + ti * 4)
                put_u32(spbuf, rel + 60 + ti * 4, remap_tpag(tp))

        # BGND: cnt + ptrs; each entry: str at +0, tpag at +16
        bbuf = bodies["BGND"]
        boff_old = self.chunks["BGND"][0]
        db = delta("BGND")
        bcnt = u32(bbuf, 0)
        for i in range(bcnt):
            p_old = u32(bbuf, 4 + i * 4)
            put_u32(bbuf, 4 + i * 4, p_old + db)
            rel = p_old - boff_old
            put_u32(bbuf, rel, remap_str(u32(bbuf, rel)))
            put_u32(bbuf, rel + 16, remap_tpag(u32(bbuf, rel + 16)))

        # SCPT
        scbuf = bodies["SCPT"]
        sccnt = u32(scbuf, 0)
        if scpt_extra:
            base = 4 + sccnt * 4
            for i in range(sccnt):
                put_u32(scbuf, 4 + i * 4, new_offs["SCPT"] + base + i * 8)
                sid = u32(scbuf, base + i * 8)
                put_u32(scbuf, base + i * 8, new_str_ptrs[sid])
        else:
            scoff_old = self.chunks["SCPT"][0]
            dsc = delta("SCPT")
            for i in range(sccnt):
                p_old = u32(scbuf, 4 + i * 4)
                put_u32(scbuf, 4 + i * 4, p_old + dsc)
                rel = p_old - scoff_old
                put_u32(scbuf, rel, remap_str(u32(scbuf, rel)))

        # SHDR: cnt + ptrs; each entry: name(+0), type(+4), 8 code strs(+8..+36), attr_cnt(+40), attrs(+44..)
        shbuf = bodies["SHDR"]
        shoff_old = self.chunks["SHDR"][0]
        dsh = delta("SHDR")
        shcnt = u32(shbuf, 0)
        for i in range(shcnt):
            p_old = u32(shbuf, 4 + i * 4)
            put_u32(shbuf, 4 + i * 4, p_old + dsh)
            rel = p_old - shoff_old
            put_u32(shbuf, rel + 0, remap_str(u32(shbuf, rel + 0)))
            for srel in range(8, 40, 4):
                put_u32(shbuf, rel + srel, remap_str(u32(shbuf, rel + srel)))
            attr_cnt = u32(shbuf, rel + 40)
            for ai in range(attr_cnt):
                put_u32(shbuf, rel + 44 + ai * 4, remap_str(u32(shbuf, rel + 44 + ai * 4)))

        # FONT
        fbuf = bodies["FONT"]
        if new_fonts_bytes is None:
            foff_old = self.chunks["FONT"][0]
            df = delta("FONT")
            fcnt = u32(fbuf, 0)
            for i in range(fcnt):
                p_old = u32(fbuf, 4 + i * 4)
                put_u32(fbuf, 4 + i * 4, p_old + df)
                rel = p_old - foff_old
                put_u32(fbuf, rel + 0, remap_str(u32(fbuf, rel + 0)))
                put_u32(fbuf, rel + 4, remap_str(u32(fbuf, rel + 4)))
                put_u32(fbuf, rel + 28, remap_tpag(u32(fbuf, rel + 28)))
                gcnt = u32(fbuf, rel + 40)
                if df != 0:
                    for gi in range(gcnt):
                        gp = u32(fbuf, rel + 44 + gi * 4)
                        put_u32(fbuf, rel + 44 + gi * 4, gp + df)
        else:
            # Custom built FONT chunk: pointers inside fbuf are relative to FONT body start;
            # name_ptr(+0) and disp_ptr(+4) store str_id; tpag_ptr(+32) stores tpag_idx!
            fbase = new_offs["FONT"]
            fcnt = u32(fbuf, 0)
            for i in range(fcnt):
                rel = u32(fbuf, 4 + i * 4)
                put_u32(fbuf, 4 + i * 4, fbase + rel)
                put_u32(fbuf, rel + 0, new_str_ptrs[u32(fbuf, rel + 0)])
                put_u32(fbuf, rel + 4, new_str_ptrs[u32(fbuf, rel + 4)])
                put_u32(fbuf, rel + 28, new_tpag_ptrs[u32(fbuf, rel + 28)])
                gcnt = u32(fbuf, rel + 40)
                for gi in range(gcnt):
                    grel = u32(fbuf, rel + 44 + gi * 4)
                    put_u32(fbuf, rel + 44 + gi * 4, fbase + grel)

        # TMLN
        tmbuf = bodies["TMLN"]
        tmoff_old = self.chunks["TMLN"][0]
        dtm = delta("TMLN")
        tmcnt = u32(tmbuf, 0)
        for i in range(tmcnt):
            p_old = u32(tmbuf, 4 + i * 4)
            put_u32(tmbuf, 4 + i * 4, p_old + dtm)
            rel = p_old - tmoff_old
            put_u32(tmbuf, rel, remap_str(u32(tmbuf, rel)))

        # OBJT
        obuf = bodies["OBJT"]
        ooff_old = self.chunks["OBJT"][0]
        do = delta("OBJT")
        ocnt = u32(obuf, 0)
        for i in range(ocnt):
            op_old = u32(obuf, 4 + i * 4)
            put_u32(obuf, 4 + i * 4, op_old + do)
            orel = op_old - ooff_old
            put_u32(obuf, orel, remap_str(u32(obuf, orel)))
            pvert_cnt = u32(obuf, orel + 64)
            ev_rel = orel + 80 + pvert_cnt * 8
            ev_type_cnt = u32(obuf, ev_rel)
            for eti in range(ev_type_cnt):
                etp_old = u32(obuf, ev_rel + 4 + eti * 4)
                put_u32(obuf, ev_rel + 4 + eti * 4, etp_old + do)
                etrel = etp_old - ooff_old
                ecnt2 = u32(obuf, etrel)
                for ei in range(ecnt2):
                    ep_old = u32(obuf, etrel + 4 + ei * 4)
                    put_u32(obuf, etrel + 4 + ei * 4, ep_old + do)
                    erel = ep_old - ooff_old
                    acnt2 = u32(obuf, erel + 4)
                    for ai in range(acnt2):
                        ap_old = u32(obuf, erel + 8 + ai * 4)
                        put_u32(obuf, erel + 8 + ai * 4, ap_old + do)
                        arel = ap_old - ooff_old
                        put_u32(obuf, arel + 28, remap_str(u32(obuf, arel + 28)))

        # ROOM
        rbuf = bodies["ROOM"]
        roff_old = self.chunks["ROOM"][0]
        dr = delta("ROOM")
        rcnt = u32(rbuf, 0)
        for i in range(rcnt):
            rp_old = u32(rbuf, 4 + i * 4)
            put_u32(rbuf, 4 + i * 4, rp_old + dr)
            rrel = rp_old - roff_old
            put_u32(rbuf, rrel + 0, remap_str(u32(rbuf, rrel + 0)))
            put_u32(rbuf, rrel + 4, remap_str(u32(rbuf, rrel + 4)))
            for lrel in (40, 44, 48, 52):
                lp_old = u32(rbuf, rrel + lrel)
                put_u32(rbuf, rrel + lrel, lp_old + dr)
                llrel = lp_old - roff_old
                lcnt = u32(rbuf, llrel)
                if dr != 0:
                    for li in range(lcnt):
                        ip_old = u32(rbuf, llrel + 4 + li * 4)
                        put_u32(rbuf, llrel + 4 + li * 4, ip_old + dr)

        # CODE
        cbuf = bodies["CODE"]
        if code_bytes_override is None:
            coff_old = self.chunks["CODE"][0]
            dc = delta("CODE")
            ccnt = u32(cbuf, 0)
            for i in range(ccnt):
                cp_old = u32(cbuf, 4 + i * 4)
                put_u32(cbuf, 4 + i * 4, cp_old + dc)
                crel = cp_old - coff_old
                put_u32(cbuf, crel + 0, remap_str(u32(cbuf, crel + 0)))
                # rel_off at crel+12 is relative to (cp+12), so it is invariant under uniform shift dc!
        else:
            # Custom CODE chunk: ptrs at 4..4+4*cnt are relative to CODE body; name_ptr at +0 is str_id!
            cbase = new_offs["CODE"]
            ccnt = u32(cbuf, 0)
            for i in range(ccnt):
                crel = u32(cbuf, 4 + i * 4)
                put_u32(cbuf, 4 + i * 4, cbase + crel)
                put_u32(cbuf, crel + 0, new_str_ptrs[u32(cbuf, crel + 0)])

        # VARI
        vbuf = bodies["VARI"]
        dc = delta("CODE")
        if vari_bytes_override is None:
            cur = 12
            while cur + 20 <= len(vbuf):
                put_u32(vbuf, cur + 0, remap_str(u32(vbuf, cur + 0)))
                occ = u32(vbuf, cur + 12)
                if occ > 0 and dc != 0:
                    put_u32(vbuf, cur + 16, u32(vbuf, cur + 16) + dc)
                cur += 20
        else:
            # Custom VARI: name_ptr is str_id, first_address is relative to CODE body!
            cbase = new_offs["CODE"]
            cur = 12
            while cur + 20 <= len(vbuf):
                put_u32(vbuf, cur + 0, new_str_ptrs[u32(vbuf, cur + 0)])
                occ = u32(vbuf, cur + 12)
                if occ > 0:
                    put_u32(vbuf, cur + 16, cbase + u32(vbuf, cur + 16))
                cur += 20

        # FUNC (functions + locals list after functions!)
        fnbuf = bodies["FUNC"]
        if func_bytes_override is None:
            fncnt = u32(fnbuf, 0)
            cur = 4
            for _ in range(fncnt):
                put_u32(fnbuf, cur + 0, remap_str(u32(fnbuf, cur + 0)))
                occ = u32(fnbuf, cur + 4)
                if occ > 0 and dc != 0:
                    put_u32(fnbuf, cur + 8, u32(fnbuf, cur + 8) + dc)
                cur += 12
            # Code locals list right after functions!
            lcnt = u32(fnbuf, cur)
            cur += 4
            for _ in range(lcnt):
                nlocs = u32(fnbuf, cur)
                put_u32(fnbuf, cur + 4, remap_str(u32(fnbuf, cur + 4)))
                cur += 8
                for _ in range(nlocs):
                    # index(4), name_ptr(4)
                    put_u32(fnbuf, cur + 4, remap_str(u32(fnbuf, cur + 4)))
                    cur += 8
        else:
            # Custom FUNC: name_ptr is str_id, first_address is relative to CODE body!
            cbase = new_offs["CODE"]
            fncnt = u32(fnbuf, 0)
            cur = 4
            for _ in range(fncnt):
                put_u32(fnbuf, cur + 0, new_str_ptrs[u32(fnbuf, cur + 0)])
                occ = u32(fnbuf, cur + 4)
                if occ > 0:
                    put_u32(fnbuf, cur + 8, cbase + u32(fnbuf, cur + 8))
                cur += 12
            lcnt = u32(fnbuf, cur)
            cur += 4
            for _ in range(lcnt):
                nlocs = u32(fnbuf, cur)
                put_u32(fnbuf, cur + 4, new_str_ptrs[u32(fnbuf, cur + 4)])
                cur += 8
                for _ in range(nlocs):
                    put_u32(fnbuf, cur + 4, new_str_ptrs[u32(fnbuf, cur + 4)])
                    cur += 8

        # STRG pointer table
        stbuf = bodies["STRG"]
        stcnt = u32(stbuf, 0)
        for i in range(stcnt):
            put_u32(stbuf, 4 + i * 4, new_str_ptrs[i] - 4)

        # TXTR pointer table
        txbuf = bodies["TXTR"]
        if extra_txtr_pngs or modified_txtr_pngs:
            tbase = new_offs["TXTR"]
            tcnt = u32(txbuf, 0)
            entry_base = 4 + tcnt * 4
            for i in range(tcnt):
                put_u32(txbuf, 4 + i * 4, tbase + entry_base + i * 8)
                put_u32(txbuf, entry_base + i * 8 + 4, tbase + txtr_png_rel_offsets[i])
        else:
            dtx = delta("TXTR")
            if dtx != 0:
                txoff_old = self.chunks["TXTR"][0]
                tcnt = u32(txbuf, 0)
                for i in range(tcnt):
                    tp_old = u32(txbuf, 4 + i * 4)
                    put_u32(txbuf, 4 + i * 4, tp_old + dtx)
                    trel = tp_old - txoff_old
                    put_u32(txbuf, trel + 4, u32(txbuf, trel + 4) + dtx)

        # AUDO pointer table
        aubuf = bodies["AUDO"]
        dau = delta("AUDO")
        if dau != 0:
            aucnt = u32(aubuf, 0)
            for i in range(aucnt):
                put_u32(aubuf, 4 + i * 4, u32(aubuf, 4 + i * 4) + dau)

        # ------------------------------------------------------------------
        # Step 4: Assemble FORM file
        # ------------------------------------------------------------------
        out = bytearray(total_file_size)
        struct.pack_into("<4sI", out, 0, b"FORM", total_file_size - 8)
        pos = 8
        for name in CHUNK_ORDER:
            body = bodies[name]
            struct.pack_into("<4sI", out, pos, name.encode("ascii"), len(body))
            out[pos + 8 : pos + 8 + len(body)] = body
            pos += 8 + len(body)
        assert pos == total_file_size
        return bytes(out)


def self_test():
    b = GMDataWinBuilder()
    orig_sha = hashlib.sha256(b.orig).hexdigest()
    rebuilt = b.rebuild()
    rebuilt_sha = hashlib.sha256(rebuilt).hexdigest()
    print(f"Original SHA-256: {orig_sha} ({len(b.orig):,} bytes)")
    print(f"Rebuilt  SHA-256: {rebuilt_sha} ({len(rebuilt):,} bytes)")
    assert orig_sha == rebuilt_sha, "Identity rebuild mismatch!"
    print("[PASS] 100% BYTE-FOR-BYTE IDENTITY REBUILD!")

    # Also test shifting everything by adding 1 extra string & 1 extra TPAG & 1 extra PNG!
    from PIL import Image
    bio = io.BytesIO()
    Image.new("RGBA", (64, 64), (255, 255, 255, 255)).save(bio, format="PNG")
    rebuilt2 = b.rebuild(
        extra_strings=["测试中文字符串".encode("utf-8")],
        extra_tpag_items=[(0, 0, 64, 64, 0, 0, 64, 64, 64, 64, 169)],
        extra_txtr_pngs=[bio.getvalue()],
    )
    # Re-parse rebuilt2 with GMDataWin to verify ALL chunks, STRG, VARI, FUNC, CODE parse cleanly!
    tmp = Path(r"D:\StaticHanHua\Projects\a-house-of-many-doors\Analysis\_selftest_data.win")
    tmp.write_bytes(rebuilt2)
    sys.path.insert(0, str(Path(__file__).parent))
    from gm_tools import GMDataWin
    gm2 = GMDataWin(tmp)
    assert gm2.strings[-1] == "测试中文字符串", f"Bad last string: {gm2.strings[-1]!r}"
    assert len(gm2.code_entries) == 3078
    assert len(gm2.addr_to_var) > 100000
    assert len(gm2.addr_to_func) > 100000
    tmp.unlink()
    print(f"[PASS] Shifted rebuild parsed cleanly! ({len(rebuilt2):,} bytes, last_str={gm2.strings[-1]!r}, vars={len(gm2.addr_to_var):,}, funcs={len(gm2.addr_to_func):,})")


if __name__ == "__main__":
    self_test()
