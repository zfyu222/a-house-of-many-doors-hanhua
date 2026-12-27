"""GameMaker: Studio 1.4 (bytecode v15) data.win reader and disassembler for A House of Many Doors."""
import struct
from collections import Counter, defaultdict
from pathlib import Path

DATA_WIN_DEFAULT = Path(r"D:\StaticHanHua\Projects\a-house-of-many-doors\Game\data.win")

OPCODES = {
    0x07: "Conv", 0x08: "Mul", 0x09: "Div", 0x0A: "Rem", 0x0B: "Mod",
    0x0C: "Add", 0x0D: "Sub", 0x0E: "And", 0x0F: "Or", 0x10: "Xor",
    0x11: "Neg", 0x12: "Not", 0x13: "Shl", 0x14: "Shr",
    0x15: "Cmp", 0x45: "Pop", 0x84: "PushI", 0x86: "Dup",
    0x9C: "Ret", 0x9D: "Exit", 0x9E: "Popz",
    0xB6: "B", 0xB7: "Bt", 0xB8: "Bf", 0xBA: "PushEnv", 0xBB: "PopEnv",
    0xC0: "Push", 0xC1: "PushLoc", 0xC2: "PushGlb", 0xC3: "PushBltn",
    0xD9: "Call", 0xDA: "CallV", 0xFF: "Break",
}
TYPES = {0: "d", 1: "f", 2: "i", 3: "l", 4: "b", 5: "v", 6: "s", 7: "e", 15: "i16"}
CMP_KIND = {1: "<", 2: "<=", 3: "==", 4: "!=", 5: ">=", 6: ">"}


class GMDataWin:
    def __init__(self, path: Path = DATA_WIN_DEFAULT):
        self.path = Path(path)
        self.data = self.path.read_bytes()
        self.chunks: dict[str, tuple[int, int]] = {}
        self._parse_chunks()
        self.strings: list[str] = []
        self.str_ptrs: list[int] = []
        self._parse_strg()
        self.addr_to_var: dict[int, tuple[str, int, int]] = {}
        self._parse_vari()
        self.addr_to_func: dict[int, str] = {}
        self._parse_func()
        self.code_entries: list[dict] = []
        self.code_by_name: dict[str, dict] = {}
        self._parse_code()

    def _parse_chunks(self):
        magic, total_size = struct.unpack_from("<4sI", self.data, 0)
        assert magic == b"FORM", f"Bad magic: {magic}"
        pos = 8
        end = 8 + total_size
        while pos < end:
            name = self.data[pos : pos + 4].decode("ascii")
            size = struct.unpack_from("<I", self.data, pos + 4)[0]
            self.chunks[name] = (pos + 8, size)
            pos += 8 + size

    def read_str_at_ptr(self, ptr: int) -> str:
        if ptr < 4 or ptr >= len(self.data):
            return ""
        length = struct.unpack_from("<I", self.data, ptr - 4)[0]
        return self.data[ptr : ptr + length].decode("utf-8", errors="replace")

    def _parse_strg(self):
        off, _ = self.chunks["STRG"]
        cnt = struct.unpack_from("<I", self.data, off)[0]
        self.str_ptrs = list(struct.unpack_from(f"<{cnt}I", self.data, off + 4))
        self.strings = []
        for sp in self.str_ptrs:
            length = struct.unpack_from("<I", self.data, sp)[0]
            self.strings.append(self.data[sp + 4 : sp + 4 + length].decode("utf-8", errors="replace"))

    def _parse_vari(self):
        voff, vsz = self.chunks["VARI"]
        cur = voff + 12
        end = voff + vsz
        while cur + 20 <= end:
            name_ptr, inst_type, var_id, occ, first = struct.unpack_from("<IiIII", self.data, cur)
            cur += 20
            vname = self.read_str_at_ptr(name_ptr)
            if occ > 0:
                addr = first
                for _ in range(occ):
                    self.addr_to_var[addr] = (vname, inst_type, var_id)
                    next_off = struct.unpack_from("<I", self.data, addr + 4)[0] & 0x07FFFFFF
                    addr += next_off

    def _parse_func(self):
        foff, _ = self.chunks["FUNC"]
        cnt = struct.unpack_from("<I", self.data, foff)[0]
        cur = foff + 4
        for _ in range(cnt):
            name_ptr, occ, first = struct.unpack_from("<III", self.data, cur)
            cur += 12
            fname = self.read_str_at_ptr(name_ptr)
            if occ > 0:
                addr = first
                for _ in range(occ):
                    self.addr_to_func[addr] = fname
                    next_off = struct.unpack_from("<I", self.data, addr + 4)[0] & 0x07FFFFFF
                    addr += next_off

    def _parse_code(self):
        coff, _ = self.chunks["CODE"]
        cnt = struct.unpack_from("<I", self.data, coff)[0]
        ptrs = struct.unpack_from(f"<{cnt}I", self.data, coff + 4)
        for i, cp in enumerate(ptrs):
            name_ptr, length, locals_cnt, args_cnt, rel_off, blob_off = struct.unpack_from("<IIHHiI", self.data, cp)
            cname = self.read_str_at_ptr(name_ptr)
            bc_start = cp + 12 + rel_off
            entry = {
                "id": i,
                "name": cname,
                "header_ptr": cp,
                "bc_start": bc_start,
                "length": length,
                "locals_cnt": locals_cnt,
                "args_cnt": args_cnt,
                "blob_off": blob_off,
            }
            self.code_entries.append(entry)
            self.code_by_name[cname] = entry

    def iter_instructions(self, entry: dict):
        pos = entry["bc_start"]
        end = pos + entry["length"]
        data = self.data
        while pos < end:
            w = struct.unpack_from("<I", data, pos)[0]
            op = (w >> 24) & 0xFF
            t1 = (w >> 16) & 0x0F
            t2 = (w >> 20) & 0x0F
            ins_start = pos
            info = {"addr": pos, "rel": pos - entry["bc_start"], "w": w, "op": op, "t1": t1, "t2": t2}
            if op == 0xC0:  # Push
                if t1 == 0:  # double
                    info["val"] = struct.unpack_from("<d", data, pos + 4)[0]
                    pos += 12
                elif t1 == 3:  # int64
                    info["val"] = struct.unpack_from("<q", data, pos + 4)[0]
                    pos += 12
                elif t1 == 15:  # int16
                    info["val"] = struct.unpack_from("<h", data, pos)[0]
                    pos += 4
                elif t1 == 6:  # string
                    sid = struct.unpack_from("<I", data, pos + 4)[0]
                    info["str_id"] = sid
                    info["val"] = self.strings[sid] if sid < len(self.strings) else None
                    pos += 8
                elif t1 == 5:  # variable
                    info["var"] = self.addr_to_var.get(pos, ("?", 0, 0))
                    info["inst"] = struct.unpack_from("<h", data, pos)[0]
                    pos += 8
                else:
                    info["val"] = struct.unpack_from("<i", data, pos + 4)[0]
                    pos += 8
            elif op in (0xC1, 0xC2, 0xC3):
                info["var"] = self.addr_to_var.get(pos, ("?", 0, 0))
                info["inst"] = struct.unpack_from("<h", data, pos)[0]
                pos += 8
            elif op == 0x84:  # PushI
                info["val"] = struct.unpack_from("<h", data, pos)[0]
                pos += 4
            elif op == 0x45:  # Pop
                if t1 == 15:
                    info["swap"] = True
                    pos += 4
                else:
                    info["var"] = self.addr_to_var.get(pos, ("?", 0, 0))
                    info["inst"] = struct.unpack_from("<h", data, pos)[0]
                    pos += 8
            elif op == 0xD9:  # Call
                info["argc"] = w & 0xFFFF
                info["func"] = self.addr_to_func.get(pos, "?")
                pos += 8
            elif op == 0x15:  # Cmp
                info["cmp"] = CMP_KIND.get((w >> 8) & 0xFF, str((w >> 8) & 0xFF))
                pos += 4
            elif op in (0xB6, 0xB7, 0xB8, 0xBA, 0xBB):
                off23 = w & 0x7FFFFF
                if off23 & 0x400000:
                    off23 -= 0x800000
                info["target_rel"] = info["rel"] + off23 * 4
                pos += 4
            else:
                pos += 4
            info["size"] = pos - ins_start
            yield info

    def format_ins(self, ins: dict) -> str:
        op = ins["op"]
        opname = OPCODES.get(op, f"OP_{op:02X}")
        rel = ins["rel"]
        if op == 0xC0:
            t1 = ins["t1"]
            if t1 == 6:
                return f"+{rel:04X}: Push.s [{ins['str_id']}] {ins['val']!r}"
            if t1 == 5:
                return f"+{rel:04X}: Push.v {ins['var'][0]} (inst={ins['inst']})"
            return f"+{rel:04X}: Push.{TYPES.get(t1, t1)} {ins.get('val')}"
        if op in (0xC1, 0xC2, 0xC3):
            return f"+{rel:04X}: {opname}.{TYPES.get(ins['t1'], ins['t1'])} {ins['var'][0]}"
        if op == 0x84:
            return f"+{rel:04X}: PushI {ins['val']}"
        if op == 0x45:
            if ins.get("swap"):
                return f"+{rel:04X}: Pop.swap"
            return f"+{rel:04X}: Pop.{TYPES.get(ins['t1'], ins['t1'])}.{TYPES.get(ins['t2'], ins['t2'])} {ins['var'][0]} (inst={ins['inst']})"
        if op == 0xD9:
            return f"+{rel:04X}: Call {ins['func']}(argc={ins['argc']})"
        if op == 0x15:
            return f"+{rel:04X}: Cmp.{TYPES.get(ins['t1'], ins['t1'])}.{TYPES.get(ins['t2'], ins['t2'])} {ins['cmp']}"
        if op in (0xB6, 0xB7, 0xB8, 0xBA, 0xBB):
            return f"+{rel:04X}: {opname} -> +{ins['target_rel']:04X}"
        return f"+{rel:04X}: {opname}.{TYPES.get(ins['t1'], ins['t1'])}.{TYPES.get(ins['t2'], ins['t2'])} (0x{ins['w']:08X})"


if __name__ == "__main__":
    import sys
    gm = GMDataWin()
    if len(sys.argv) > 1 and sys.argv[1] == "disasm":
        for name in sys.argv[2:]:
            entry = gm.code_by_name[name]
            print(f"\n=== {name} (id={entry['id']}, len={entry['length']}) ===")
            for ins in gm.iter_instructions(entry):
                print("  " + gm.format_ins(ins))
    elif len(sys.argv) > 1 and sys.argv[1] == "stats":
        push_s_count = 0
        unique_str_ids = set()
        next_op_stats = Counter()
        consumer_vars = Counter()
        consumer_funcs = Counter()
        cmp_strings = Counter()
        bad_code = 0
        for entry in gm.code_entries:
            try:
                insns = list(gm.iter_instructions(entry))
            except Exception as e:
                bad_code += 1
                continue
            for idx, ins in enumerate(insns):
                if ins["op"] == 0xC0 and ins["t1"] == 6:
                    push_s_count += 1
                    unique_str_ids.add(ins["str_id"])
                    if idx + 1 < len(insns):
                        nxt = insns[idx + 1]
                        nxt_op = OPCODES.get(nxt["op"], f"OP_{nxt['op']:02X}")
                        next_op_stats[nxt_op] += 1
                        if nxt["op"] == 0x45 and not nxt.get("swap"):
                            consumer_vars[nxt["var"][0]] += 1
                        elif nxt["op"] == 0xD9:
                            consumer_funcs[nxt["func"]] += 1
                        elif nxt["op"] == 0x15:
                            cmp_strings[ins["val"]] += 1
        print(f"Total CODE entries: {len(gm.code_entries)} (errors: {bad_code})")
        print(f"Total Push.s instructions: {push_s_count:,}")
        print(f"Unique STRG IDs pushed in CODE: {len(unique_str_ids):,} / {len(gm.strings):,}")
        print("\nImmediate next opcode after Push.s:")
        for k, v in next_op_stats.most_common(20):
            print(f"  {k:15s}: {v:,}")
        print("\nTop 40 variables assigned directly from Push.s:")
        for k, v in consumer_vars.most_common(40):
            print(f"  {k:35s}: {v:,}")
        print("\nTop 40 functions called immediately after Push.s:")
        for k, v in consumer_funcs.most_common(40):
            print(f"  {k:35s}: {v:,}")
        print(f"\nStrings directly compared with Cmp (top 30 of {len(cmp_strings)} unique):")
        for k, v in cmp_strings.most_common(30):
            print(f"  {k!r:40s}: {v:,}")
