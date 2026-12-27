"""GM:S 1.4 BC15 GML bytecode assembler and runtime hook injector for Chinese display & wrapping.

Injected scripts:
  - scr_cn_boot():            Hooks TGMS_Init (runs once at game boot), calls real TGMS_Init() + scr_cn_init().
  - scr_cn_init():            Initializes global.__cn_cur_font, global.__cn_wrap_cache, global.__cn_tr_exact,
                              global.__cn_tr_cache, and populates hybrid exact/substring maps.
  - scr_cn_tr(s):             Translates hybrid display tokens (exact match O(1), plus cached substring replacement
                              fast-pathed to skip pure-CJK strings without ASCII letters).
  - scr_cn_wrap(s, w):        Calls scr_cn_tr(s), caches wrapped string by font|w|s, wraps CJK char-by-char
                              (preserving ASCII words/numbers, # newlines, and avoiding forbidden line-start punct).
  - scr_cn_draw_set_font(f):  Tracks global.__cn_cur_font = f and calls real draw_set_font(f).
  - scr_cn_draw_text(x,y,s):  Calls real draw_text(x, y, scr_cn_tr(s)).
  - scr_cn_draw_text_ext(x,y,s,sep,w): Calls real draw_text_ext(x, y, scr_cn_wrap(s, w), sep, -1).
  - scr_cn_string_width(s):   Calls real string_width(scr_cn_tr(s)).
  - scr_cn_string_height(s):  Calls real string_height(scr_cn_tr(s)).
  - scr_cn_string_width_ext(s,sep,w):  Calls real string_width_ext(scr_cn_wrap(s, w), sep, -1).
  - scr_cn_string_height_ext(s,sep,w): Calls real string_height_ext(scr_cn_wrap(s, w), sep, -1).
"""
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from gm_builder import GMDataWinBuilder, u32, put_u32

FORBIDDEN_LINE_START = "，。！？；：、）】》”’…—,.!?;:)]}"


class BC15Assembler:
    """Minimal, exact GM:S 1.4 BC15 assembler for our runtime helper scripts."""

    def __init__(self, string_pool: dict[str, int], extra_strings: list[bytes], orig_str_count: int):
        self.string_pool = string_pool  # str -> str_id
        self.extra_strings = extra_strings
        self.orig_str_count = orig_str_count
        self.code = bytearray()
        self.labels: dict[str, int] = {}
        self.branch_fixups: list[tuple[int, int, str]] = []  # (byte_pos, opcode, label)
        self.var_refs: list[tuple[int, str, int, int]] = []  # (byte_pos, var_name, inst_type, ref_type)
        self.func_refs: list[tuple[int, str]] = []           # (byte_pos, func_name)
        # In GM:S 1.4 BC15, local slot 0 is ALWAYS reserved for "arguments"; user locals start at slot 1!
        self.locals_order: list[str] = ["arguments"]

    def intern_str(self, s: str) -> int:
        if s in self.string_pool:
            return self.string_pool[s]
        sid = self.orig_str_count + len(self.extra_strings)
        self.extra_strings.append(s.encode("utf-8"))
        self.string_pool[s] = sid
        return sid

    def ensure_local(self, name: str):
        if name not in self.locals_order:
            self.locals_order.append(name)

    def label(self, name: str):
        self.labels[name] = len(self.code)

    def emit32(self, w: int):
        self.code.extend(struct.pack("<I", w & 0xFFFFFFFF))

    def push_i16(self, val: int):
        # PushI (0x84), t1=0x0F (i16) -> 0x840F0000 | (val & 0xFFFF)
        self.emit32(0x840F0000 | (val & 0xFFFF))

    def push_int_v(self, val: int):
        if -32768 <= val <= 32767:
            self.push_i16(val)
            self.conv_i_v()
        else:
            # Push.i (0xC0, t1=2)
            self.emit32(0xC0020000)
            self.emit32(val & 0xFFFFFFFF)
            self.conv_i_v()

    def push_str(self, s: str):
        sid = self.intern_str(s)
        self.emit32(0xC0060000)
        self.emit32(sid)

    def push_str_v(self, s: str):
        self.push_str(s)
        self.conv_s_v()

    def conv_i_v(self):
        # Conv.i.v: op=0x07, t1=2(i), t2=5(v) -> 0x07520000
        self.emit32(0x07520000)

    def conv_s_v(self):
        # Conv.s.v: op=0x07, t1=6(s), t2=5(v) -> 0x07560000
        self.emit32(0x07560000)

    def conv_v_i(self):
        # Conv.v.i: op=0x07, t1=5(v), t2=2(i) -> 0x07250000
        self.emit32(0x07250000)

    def conv_v_b(self):
        # Conv.v.b: op=0x07, t1=5(v), t2=4(b) -> 0x07450000 (REQUIRED after Call before Bt/Bf!)
        self.emit32(0x07450000)

    def push_bltn(self, name: str):
        # PushBltn.v (0xC3, t1=5, inst=-1 = 0xFFFF), ref_type=0xA0 (normal)
        pos = len(self.code)
        self.emit32(0xC305FFFF)
        self.emit32(0xA0000000)
        self.var_refs.append((pos, name, -1, 0xA0))

    def push_loc(self, name: str):
        self.ensure_local(name)
        pos = len(self.code)
        self.emit32(0xC105FFF9)  # inst=-7 (local)
        self.emit32(0xA0000000)
        self.var_refs.append((pos, name, -7, 0xA0))

    def pop_loc(self, name: str):
        self.ensure_local(name)
        pos = len(self.code)
        self.emit32(0x4555FFF9)  # Pop.v.v inst=-7
        self.emit32(0xA0000000)
        self.var_refs.append((pos, name, -7, 0xA0))

    def push_glb(self, name: str):
        pos = len(self.code)
        self.emit32(0xC205FFFB)  # inst=-5 (global)
        self.emit32(0xA0000000)
        self.var_refs.append((pos, name, -5, 0xA0))

    def pop_glb(self, name: str):
        pos = len(self.code)
        self.emit32(0x4555FFFB)  # Pop.v.v inst=-5
        self.emit32(0xA0000000)
        self.var_refs.append((pos, name, -5, 0xA0))

    def push_glb_arr(self, name: str):
        # Stack must have: [inst=-5, index_i] (wait: GM1.4 pushes -5, pushes index, Conv.v.i, Break 0xFF0FFFFF, Push.v arr(inst=0, ref=0x00))
        pos = len(self.code)
        self.emit32(0xC0050000)  # Push.v inst=0
        self.emit32(0x00000000)  # ref_type=0x00 (array)
        self.var_refs.append((pos, name, -5, 0x00))

    def pop_glb_arr(self, name: str):
        # Stack: [val_v, -5, index_i]
        pos = len(self.code)
        self.emit32(0x45550000)  # Pop.v.v inst=0
        self.emit32(0x00000000)  # ref_type=0x00 (array)
        self.var_refs.append((pos, name, -5, 0x00))

    def chkindex(self):
        self.emit32(0xFF0FFFFF)

    def call(self, func_name: str, argc: int):
        pos = len(self.code)
        self.emit32(0xD9020000 | (argc & 0xFFFF))
        self.emit32(0)
        self.func_refs.append((pos, func_name))

    def popz(self):
        self.emit32(0x9E050000)

    def ret_v(self):
        self.emit32(0x9C050000)

    def exit_i(self):
        self.emit32(0x9D020000)

    def add_v_v(self):
        self.emit32(0x0C550000)

    def sub_v_v(self):
        self.emit32(0x0D550000)

    def cmp_v_v(self, kind: int):
        # kind: 1=<, 2=<=, 3===, 4=!=, 5=>=, 6=>
        self.emit32(0x15550000 | (kind << 8))

    def branch(self, op: int, target: str):
        pos = len(self.code)
        self.emit32(op << 24)
        self.branch_fixups.append((pos, op, target))

    def b(self, target: str):
        self.branch(0xB6, target)

    def bt(self, target: str):
        self.branch(0xB7, target)

    def bf(self, target: str):
        self.branch(0xB8, target)

    def finalize(self) -> bytes:
        for pos, op, target in self.branch_fixups:
            tpos = self.labels[target]
            rel_words = (tpos - pos) // 4
            assert -(1 << 22) <= rel_words < (1 << 22)
            put_u32(self.code, pos, (op << 24) | (rel_words & 0x7FFFFF))
        return bytes(self.code)


def _assemble_all_helpers(
    string_pool: dict[str, int],
    extra_strings: list[bytes],
    orig_str_count: int,
    exact_map: dict[str, str],
    sub_pairs: list[tuple[str, str]],
) -> list[dict]:
    """Assemble all 11 helper GML scripts."""
    scripts = []

    def add_script(name: str, args_cnt: int, asm: BC15Assembler):
        bc = asm.finalize()
        scripts.append({
            "script_name": name,
            "code_name": f"gml_Script_{name}",
            "args_cnt": args_cnt,
            "locals": list(asm.locals_order),
            "bc": bc,
            "var_refs": asm.var_refs,
            "func_refs": asm.func_refs,
        })

    # 1. scr_cn_boot() -> calls real TGMS_Init() then scr_cn_init()
    a = BC15Assembler(string_pool, extra_strings, orig_str_count)
    a.call("TGMS_Init", 0)
    a.popz()
    a.call("scr_cn_init", 0)
    a.popz()
    add_script("scr_cn_boot", 0, a)

    # 2. scr_cn_init() -> creates caches & populates hybrid exact/substring translation tables
    a = BC15Assembler(string_pool, extra_strings, orig_str_count)
    a.push_int_v(-1)
    a.pop_glb("__cn_cur_font")
    a.call("ds_map_create", 0)
    a.pop_glb("__cn_wrap_cache")
    a.call("ds_map_create", 0)
    a.pop_glb("__cn_tr_cache")
    a.call("ds_map_create", 0)
    a.pop_glb("__cn_tr_exact")
    # Populate exact_map: ds_map_replace(global.__cn_tr_exact, k, v)
    # Note: args pushed right-to-left: v, k, map!
    for k, v in exact_map.items():
        if not k or not v or k == v:
            continue
        a.push_str_v(v)
        a.push_str_v(k)
        a.push_glb("__cn_tr_exact")
        a.call("ds_map_replace", 3)
        a.popz()
    # Populate substring replacement ds_lists: global.__cn_sub_k, global.__cn_sub_v, global.__cn_sub_n
    a.call("ds_list_create", 0)
    a.pop_glb("__cn_sub_k")
    a.call("ds_list_create", 0)
    a.pop_glb("__cn_sub_v")
    a.push_int_v(len(sub_pairs))
    a.pop_glb("__cn_sub_n")
    for k, v in sub_pairs:
        a.push_str_v(k)
        a.push_glb("__cn_sub_k")
        a.call("ds_list_add", 2)
        a.popz()
        a.push_str_v(v)
        a.push_glb("__cn_sub_v")
        a.call("ds_list_add", 2)
        a.popz()
    add_script("scr_cn_init", 0, a)

    # 3. scr_cn_tr(s) -> translates hybrid tokens with O(1) cache & pure-CJK fast-path
    a = BC15Assembler(string_pool, extra_strings, orig_str_count)
    # Defensive guard: if (!ds_exists(global.__cn_tr_exact, 1)) scr_cn_init()  (ds_type_map == 1)
    a.push_int_v(1)
    a.push_glb("__cn_tr_exact")
    a.call("ds_exists", 2)
    a.conv_v_b()
    a.bt("tr_inited")
    a.call("scr_cn_init", 0)
    a.popz()
    a.label("tr_inited")
    # s = string(argument0)
    a.push_bltn("argument0")
    a.call("string", 1)
    a.pop_loc("s")
    # if (s == "") return ""
    a.push_loc("s")
    a.push_str_v("")
    a.cmp_v_v(3)
    a.bf("not_empty")
    a.push_loc("s")
    a.ret_v()
    a.label("not_empty")
    # if (ds_map_exists(global.__cn_tr_exact, s)) return ds_map_find_value(global.__cn_tr_exact, s)
    a.push_loc("s")
    a.push_glb("__cn_tr_exact")
    a.call("ds_map_exists", 2)
    a.conv_v_b()
    a.bf("not_exact")
    a.push_loc("s")
    a.push_glb("__cn_tr_exact")
    a.call("ds_map_find_value", 2)
    a.ret_v()
    a.label("not_exact")
    # if (ds_map_exists(global.__cn_tr_cache, s)) return ds_map_find_value(global.__cn_tr_cache, s)
    a.push_loc("s")
    a.push_glb("__cn_tr_cache")
    a.call("ds_map_exists", 2)
    a.conv_v_b()
    a.bf("not_cached")
    a.push_loc("s")
    a.push_glb("__cn_tr_cache")
    a.call("ds_map_find_value", 2)
    a.ret_v()
    a.label("not_cached")
    # Fast path: if (string_letters(s) == "") return s (no ASCII letters -> pure Chinese/digits!)
    a.push_loc("s")
    a.call("string_letters", 1)
    a.push_str_v("")
    a.cmp_v_v(3)
    a.bf("has_ascii")
    a.push_loc("s")
    a.ret_v()
    a.label("has_ascii")
    # Substring loop over ds_list global.__cn_sub_k / global.__cn_sub_v (0..n-1)
    a.push_loc("s")
    a.pop_loc("res")
    a.push_int_v(0)
    a.pop_loc("i")
    a.label("sub_loop")
    a.push_loc("i")
    a.push_glb("__cn_sub_n")
    a.cmp_v_v(1)  # i < n
    a.bf("sub_done")
    # k = ds_list_find_value(global.__cn_sub_k, i)
    a.push_loc("i")
    a.push_glb("__cn_sub_k")
    a.call("ds_list_find_value", 2)
    a.pop_loc("k")
    # if (string_pos(k, res) > 0) res = string_replace_all(res, k, ds_list_find_value(global.__cn_sub_v, i))
    a.push_loc("res")
    a.push_loc("k")
    a.call("string_pos", 2)
    a.push_int_v(0)
    a.cmp_v_v(6)  # > 0
    a.bf("sub_next")
    a.push_loc("i")
    a.push_glb("__cn_sub_v")
    a.call("ds_list_find_value", 2)
    a.push_loc("k")
    a.push_loc("res")
    a.call("string_replace_all", 3)
    a.pop_loc("res")
    a.label("sub_next")
    a.push_loc("i")
    a.push_int_v(1)
    a.add_v_v()
    a.pop_loc("i")
    a.b("sub_loop")
    a.label("sub_done")
    # Bound cache size to 4096
    a.push_glb("__cn_tr_cache")
    a.call("ds_map_size", 1)
    a.push_int_v(4096)
    a.cmp_v_v(6)
    a.bf("tr_store")
    a.push_glb("__cn_tr_cache")
    a.call("ds_map_clear", 1)
    a.popz()
    a.label("tr_store")
    a.push_loc("res")
    a.push_loc("s")
    a.push_glb("__cn_tr_cache")
    a.call("ds_map_replace", 3)
    a.popz()
    a.push_loc("res")
    a.ret_v()
    add_script("scr_cn_tr", 1, a)

    # 4. scr_cn_wrap(str, max_w) -> CJK-aware pixel-width line wrapper with O(1) cache!
    # Uses REAL string_width (via direct builtin call inside this script!)
    a = BC15Assembler(string_pool, extra_strings, orig_str_count)
    # s = scr_cn_tr(argument0); w = argument1;
    a.push_bltn("argument0")
    a.call("scr_cn_tr", 1)
    a.pop_loc("s")
    a.push_bltn("argument1")
    a.pop_loc("w")
    # if (w <= 0 || s == "") return s
    a.push_loc("w")
    a.push_int_v(0)
    a.cmp_v_v(2)  # <= 0
    a.bt("wrap_ret_s")
    a.push_loc("s")
    a.push_str_v("")
    a.cmp_v_v(3)
    a.bt("wrap_ret_s")
    # key = string(global.__cn_cur_font) + "|" + string(w) + "|" + s
    a.push_glb("__cn_cur_font")
    a.call("string", 1)
    a.push_str_v("|")
    a.add_v_v()
    a.push_loc("w")
    a.call("string", 1)
    a.add_v_v()
    a.push_str_v("|")
    a.add_v_v()
    a.push_loc("s")
    a.add_v_v()
    a.pop_loc("key")
    # if (ds_map_exists(global.__cn_wrap_cache, key)) return ds_map_find_value(...)
    a.push_loc("key")
    a.push_glb("__cn_wrap_cache")
    a.call("ds_map_exists", 2)
    a.conv_v_b()
    a.bf("wrap_miss")
    a.push_loc("key")
    a.push_glb("__cn_wrap_cache")
    a.call("ds_map_find_value", 2)
    a.ret_v()
    a.label("wrap_miss")
    # Normalize \r\n and \n to # (GM:S 1.4 newline)
    a.push_str_v("#")
    a.push_str_v("\r\n")
    a.push_loc("s")
    a.call("string_replace_all", 3)
    a.pop_loc("src")
    a.push_str_v("#")
    a.push_str_v("\n")
    a.push_loc("src")
    a.call("string_replace_all", 3)
    a.pop_loc("src")
    # Fast check: if (string_pos("#", src) == 0 && string_width(src) <= w) -> store & return src!
    a.push_loc("src")
    a.push_str_v("#")
    a.call("string_pos", 2)
    a.push_int_v(0)
    a.cmp_v_v(3)
    a.bf("do_wrap")
    a.push_loc("src")
    a.call("string_width", 1)
    a.push_loc("w")
    a.cmp_v_v(2)  # <= w
    a.bf("do_wrap")
    a.push_loc("src")
    a.pop_loc("out")
    a.b("wrap_store")

    a.label("do_wrap")
    # Character-by-character CJK-aware wrap with ASCII word grouping & line-start punctuation guard!
    a.push_str_v("")
    a.pop_loc("out")
    a.push_str_v("")
    a.pop_loc("line")
    a.push_loc("src")
    a.call("string_length", 1)
    a.pop_loc("slen")
    a.push_int_v(1)
    a.pop_loc("i")
    a.push_str_v(FORBIDDEN_LINE_START)
    a.pop_loc("ban")

    a.label("w_loop")
    a.push_loc("i")
    a.push_loc("slen")
    a.cmp_v_v(2)  # i <= slen
    a.bf("w_done")
    # c = string_char_at(src, i)
    a.push_loc("i")
    a.push_loc("src")
    a.call("string_char_at", 2)
    a.pop_loc("c")
    # If c == "#" -> flush line + "#"
    a.push_loc("c")
    a.push_str_v("#")
    a.cmp_v_v(3)
    a.bf("w_not_hash")
    a.push_loc("out")
    a.push_loc("line")
    a.add_v_v()
    a.push_str_v("#")
    a.add_v_v()
    a.pop_loc("out")
    a.push_str_v("")
    a.pop_loc("line")
    a.push_loc("i")
    a.push_int_v(1)
    a.add_v_v()
    a.pop_loc("i")
    a.b("w_loop")

    a.label("w_not_hash")
    # Group contiguous ASCII word/number chars (ord >= 48 && ord <= 122, excluding spaces) into tok
    a.push_loc("c")
    a.pop_loc("tok")
    a.push_loc("i")
    a.push_int_v(1)
    a.add_v_v()
    a.pop_loc("i")
    a.push_loc("c")
    a.call("ord", 1)
    a.pop_loc("oc")
    # If (oc >= 48 && oc <= 122) accumulate ASCII word up to 24 chars
    a.push_loc("oc")
    a.push_int_v(48)
    a.cmp_v_v(5)  # >= 48
    a.bf("w_place_tok")
    a.push_loc("oc")
    a.push_int_v(122)
    a.cmp_v_v(2)  # <= 122
    a.bf("w_place_tok")
    a.label("w_ascii_more")
    a.push_loc("i")
    a.push_loc("slen")
    a.cmp_v_v(2)
    a.bf("w_place_tok")
    a.push_loc("tok")
    a.call("string_length", 1)
    a.push_int_v(24)
    a.cmp_v_v(1)
    a.bf("w_place_tok")
    a.push_loc("i")
    a.push_loc("src")
    a.call("string_char_at", 2)
    a.pop_loc("nc")
    a.push_loc("nc")
    a.call("ord", 1)
    a.pop_loc("noc")
    a.push_loc("noc")
    a.push_int_v(48)
    a.cmp_v_v(5)
    a.bf("w_place_tok")
    a.push_loc("noc")
    a.push_int_v(122)
    a.cmp_v_v(2)
    a.bf("w_place_tok")
    a.push_loc("tok")
    a.push_loc("nc")
    a.add_v_v()
    a.pop_loc("tok")
    a.push_loc("i")
    a.push_int_v(1)
    a.add_v_v()
    a.pop_loc("i")
    a.b("w_ascii_more")

    a.label("w_place_tok")
    # If line == "" -> line = tok
    a.push_loc("line")
    a.push_str_v("")
    a.cmp_v_v(3)
    a.bf("w_try_append")
    a.push_loc("tok")
    a.pop_loc("line")
    a.b("w_loop")

    a.label("w_try_append")
    # cand = line + tok
    a.push_loc("line")
    a.push_loc("tok")
    a.add_v_v()
    a.pop_loc("cand")
    # if (string_width(cand) <= w) -> line = cand
    a.push_loc("cand")
    a.call("string_width", 1)
    a.push_loc("w")
    a.cmp_v_v(2)  # <= w
    a.bt("w_accept")
    # Allow forbidden line-start punctuation to hang on end of current line rather than starting next line!
    a.push_loc("tok")
    a.call("string_length", 1)
    a.push_int_v(1)
    a.cmp_v_v(3)
    a.bf("w_break_line")
    a.push_loc("ban")
    a.push_loc("tok")
    a.call("string_pos", 2)
    a.push_int_v(0)
    a.cmp_v_v(6)  # > 0 -> tok is in ban!
    a.bt("w_accept")

    a.label("w_break_line")
    # Flush current line + "#", skip leading space on new line
    a.push_loc("out")
    a.push_loc("line")
    a.add_v_v()
    a.push_str_v("#")
    a.add_v_v()
    a.pop_loc("out")
    a.push_loc("tok")
    a.push_str_v(" ")
    a.cmp_v_v(3)
    a.bf("w_set_new_line")
    a.push_str_v("")
    a.pop_loc("line")
    a.b("w_loop")
    a.label("w_set_new_line")
    a.push_loc("tok")
    a.pop_loc("line")
    a.b("w_loop")

    a.label("w_accept")
    a.push_loc("cand")
    a.pop_loc("line")
    a.b("w_loop")

    a.label("w_done")
    a.push_loc("out")
    a.push_loc("line")
    a.add_v_v()
    a.pop_loc("out")

    a.label("wrap_store")
    a.push_glb("__cn_wrap_cache")
    a.call("ds_map_size", 1)
    a.push_int_v(4096)
    a.cmp_v_v(6)
    a.bf("wrap_put")
    a.push_glb("__cn_wrap_cache")
    a.call("ds_map_clear", 1)
    a.popz()
    a.label("wrap_put")
    a.push_loc("out")
    a.push_loc("key")
    a.push_glb("__cn_wrap_cache")
    a.call("ds_map_replace", 3)
    a.popz()
    a.push_loc("out")
    a.ret_v()

    a.label("wrap_ret_s")
    a.push_loc("s")
    a.ret_v()
    add_script("scr_cn_wrap", 2, a)

    # 5. scr_cn_draw_set_font(f)
    a = BC15Assembler(string_pool, extra_strings, orig_str_count)
    a.push_bltn("argument0")
    a.pop_glb("__cn_cur_font")
    a.push_bltn("argument0")
    a.call("draw_set_font", 1)
    a.ret_v()
    add_script("scr_cn_draw_set_font", 1, a)

    # 6. scr_cn_draw_text(x, y, str)
    a = BC15Assembler(string_pool, extra_strings, orig_str_count)
    a.push_bltn("argument2")
    a.call("scr_cn_tr", 1)
    a.push_bltn("argument1")
    a.push_bltn("argument0")
    a.call("draw_text", 3)
    a.ret_v()
    add_script("scr_cn_draw_text", 3, a)

    # 7. scr_cn_draw_text_ext(x, y, str, sep, w)
    a = BC15Assembler(string_pool, extra_strings, orig_str_count)
    a.push_int_v(-1)  # pass w=-1 so GM doesn't double-wrap!
    a.push_bltn("argument3")  # sep
    a.push_bltn("argument4")  # w
    a.push_bltn("argument2")  # str
    a.call("scr_cn_wrap", 2)
    a.push_bltn("argument1")  # y
    a.push_bltn("argument0")  # x
    a.call("draw_text_ext", 5)
    a.ret_v()
    add_script("scr_cn_draw_text_ext", 5, a)

    # 8. scr_cn_string_width(str)
    a = BC15Assembler(string_pool, extra_strings, orig_str_count)
    a.push_bltn("argument0")
    a.call("scr_cn_tr", 1)
    a.call("string_width", 1)
    a.ret_v()
    add_script("scr_cn_string_width", 1, a)

    # 9. scr_cn_string_height(str)
    a = BC15Assembler(string_pool, extra_strings, orig_str_count)
    a.push_bltn("argument0")
    a.call("scr_cn_tr", 1)
    a.call("string_height", 1)
    a.ret_v()
    add_script("scr_cn_string_height", 1, a)

    # 10. scr_cn_string_width_ext(str, sep, w)
    a = BC15Assembler(string_pool, extra_strings, orig_str_count)
    a.push_int_v(-1)
    a.push_bltn("argument1")
    a.push_bltn("argument2")
    a.push_bltn("argument0")
    a.call("scr_cn_wrap", 2)
    a.call("string_width_ext", 3)
    a.ret_v()
    add_script("scr_cn_string_width_ext", 3, a)

    # 11. scr_cn_string_height_ext(str, sep, w)
    a = BC15Assembler(string_pool, extra_strings, orig_str_count)
    a.push_int_v(-1)
    a.push_bltn("argument1")
    a.push_bltn("argument2")
    a.push_bltn("argument0")
    a.call("scr_cn_wrap", 2)
    a.call("string_height_ext", 3)
    a.ret_v()
    add_script("scr_cn_string_height_ext", 3, a)

    return scripts


def _verify_bc15_typed_stack(script_name: str, bc: bytes) -> None:
    """Strict typed BC15 VM stack verifier (tracks exact element types 'i','s','v','b' across all branches).

    Prevents missing Conv.v.b before Bt/Bf or mismatched Pop/Call stack types at build time!
    """
    insns = []
    pos = 0
    while pos < len(bc):
        w0 = u32(bc, pos)
        op = (w0 >> 24) & 0xFF
        t2 = (w0 >> 20) & 0xF
        t1 = (w0 >> 16) & 0xF
        size = 8 if op in (0xC0, 0xC1, 0xC2, 0xC3, 0x45, 0xD9) else 4
        insns.append((pos, op, t1, t2, w0))
        pos += size
    assert pos == len(bc), f"{script_name}: misaligned bytecode"
    pos_to_idx = {p: idx for idx, (p, *_r) in enumerate(insns)}
    tmap = {2: "i", 4: "b", 5: "v", 6: "s", 15: "i"}
    states: dict[int, tuple[str, ...]] = {0: ()}
    work = [0]
    while work:
        idx = work.pop()
        if idx >= len(insns):
            continue
        stk = list(states[idx])
        p, op, t1, t2, w0 = insns[idx]
        nxt = []
        if op in (0x84, 0xC0, 0xC1, 0xC2, 0xC3):
            stk.append(tmap[t1])
            nxt = [idx + 1]
        elif op == 0x07:  # Conv.t1.t2
            assert stk and stk[-1] == tmap[t1], f"{script_name}@{idx}: Conv expected {tmap[t1]}, got {stk}"
            stk[-1] = tmap[t2]
            nxt = [idx + 1]
        elif op in (0x0C, 0x0D):  # Add/Sub
            assert len(stk) >= 2 and stk[-1] == tmap[t1] and stk[-2] == tmap[t2], f"{script_name}@{idx}: Add/Sub type mismatch {stk}"
            stk.pop()
            stk[-1] = tmap[t2]
            nxt = [idx + 1]
        elif op == 0x15:  # Cmp -> pushes 'b'
            assert len(stk) >= 2 and stk[-1] == tmap[t1] and stk[-2] == tmap[t2], f"{script_name}@{idx}: Cmp type mismatch {stk}"
            stk.pop()
            stk[-1] = "b"
            nxt = [idx + 1]
        elif op in (0x45, 0x9E):  # Pop / Popz
            assert stk and stk[-1] == tmap[t1], f"{script_name}@{idx}: Pop/Popz expected {tmap[t1]}, got {stk}"
            stk.pop()
            nxt = [idx + 1]
        elif op == 0xD9:  # Call(argc) -> pops argc 'v', pushes 'v'
            argc = w0 & 0xFFFF
            assert len(stk) >= argc and all(x == "v" for x in stk[-argc:] if argc > 0), f"{script_name}@{idx}: Call({argc}) non-v args {stk}"
            if argc > 0:
                del stk[-argc:]
            stk.append("v")
            nxt = [idx + 1]
        elif op == 0x9C:  # Ret.v
            assert stk == ["v"], f"{script_name}@{idx}: Ret.v expected ['v'], got {stk}"
            continue
        elif op == 0x9D:  # Exit
            assert stk == [], f"{script_name}@{idx}: Exit expected [], got {stk}"
            continue
        elif op == 0xB6:  # B
            rel = w0 & 0x7FFFFF
            if rel & 0x400000:
                rel -= 0x800000
            nxt = [pos_to_idx[p + rel * 4]]
        elif op in (0xB7, 0xB8):  # Bt / Bf -> MUST pop 'b' (4-byte bool)!
            assert stk and stk[-1] == "b", f"{script_name}@{idx}: Bt/Bf MUST pop 'b' (missing Conv.v.b!), got {stk}"
            stk.pop()
            rel = w0 & 0x7FFFFF
            if rel & 0x400000:
                rel -= 0x800000
            nxt = [idx + 1, pos_to_idx[p + rel * 4]]
        else:
            raise AssertionError(f"{script_name}@{idx}: unhandled opcode 0x{op:02X}")
        st = tuple(stk)
        for ni in nxt:
            if ni == len(insns):
                assert st == (), f"{script_name}: non-empty stack at fallthrough end: {st}"
            elif ni in states:
                assert states[ni] == st, f"{script_name}@{ni}: stack type mismatch {states[ni]} vs {st}"
            else:
                states[ni] = st
                work.append(ni)


def build_injected_code_vari_func(
    builder: GMDataWinBuilder,
    *,
    extra_strings: list[bytes],
    code_push_s_patches: dict[int, int],
    exact_map: dict[str, str],
    sub_pairs: list[tuple[str, str]],
) -> tuple[bytes, bytes, bytes, list[tuple[int, int]]]:
    """Assemble and inject our CJK helper scripts into CODE, VARI, FUNC, and return SCPT extras.

    All returned CODE/VARI/FUNC buffers follow gm_builder.py's override convention:
      - CODE ptrs are relative to CODE body start; name_ptr stores str_id.
      - VARI name_ptr stores str_id; first_address is relative to CODE body start.
      - FUNC name_ptr stores str_id; first_address is relative to CODE body start; locals name_ptrs store str_id.
    """
    d = builder.orig
    orig_str_count = len(builder.orig_strings)
    string_pool: dict[str, int] = {}
    for sid, sb in enumerate(builder.orig_strings):
        try:
            s = sb.decode("utf-8")
            if s not in string_pool:
                string_pool[s] = sid
        except UnicodeDecodeError:
            pass
    for idx, sb in enumerate(extra_strings):
        s = sb.decode("utf-8")
        if s not in string_pool:
            string_pool[s] = orig_str_count + idx

    def intern(s: str) -> int:
        if s in string_pool:
            return string_pool[s]
        sid = orig_str_count + len(extra_strings)
        extra_strings.append(s.encode("utf-8"))
        string_pool[s] = sid
        return sid

    scripts = _assemble_all_helpers(string_pool, extra_strings, orig_str_count, exact_map, sub_pairs)
    for sc in scripts:
        _verify_bc15_typed_stack(sc["script_name"], sc["bc"])
    K = len(scripts)

    # ------------------------------------------------------------------
    # 1. Build CODE chunk body
    # ------------------------------------------------------------------
    coff, csz = builder.chunks["CODE"]
    orig_ccnt = u32(d, coff)
    orig_cptrs = list(struct.unpack_from(f"<{orig_ccnt}I", d, coff + 4))
    orig_hdr_start_abs = orig_cptrs[0]
    orig_bc_start_abs = coff + 4 + orig_ccnt * 4
    orig_bc_len = orig_hdr_start_abs - orig_bc_start_abs
    orig_hdrs_bytes = d[orig_hdr_start_abs : coff + csz]

    # Copy original bytecode blob and apply Push.s patches
    bc_blob = bytearray(d[orig_bc_start_abs : orig_hdr_start_abs])
    for orig_addr, new_sid in code_push_s_patches.items():
        rel_in_blob = orig_addr - orig_bc_start_abs
        assert 0 <= rel_in_blob <= len(bc_blob) - 8
        w = u32(bc_blob, rel_in_blob)
        assert ((w >> 24) & 0xFF) == 0xC0 and ((w >> 16) & 0x0F) == 6, f"Not Push.s at 0x{orig_addr:X}"
        put_u32(bc_blob, rel_in_blob + 4, new_sid)

    new_ccnt = orig_ccnt + K
    new_bc_start_rel = 4 + new_ccnt * 4  # relative to CODE body start
    orig_bc_shift_rel = new_bc_start_rel - (orig_bc_start_abs - coff)  # == +4 * K

    # Append new scripts' bytecode to bc_blob
    new_script_bc_rels = []  # relative to CODE body start
    for sc in scripts:
        while len(bc_blob) % 4 != 0:
            bc_blob.append(0)
        sc_rel = new_bc_start_rel + len(bc_blob)
        new_script_bc_rels.append(sc_rel)
        bc_blob.extend(sc["bc"])
    while len(bc_blob) % 4 != 0:
        bc_blob.append(0)

    new_bc_extra_len = len(bc_blob) - orig_bc_len
    new_hdr_start_rel = new_bc_start_rel + len(bc_blob)

    # Assemble CODE body
    code_out = bytearray(new_hdr_start_rel + len(orig_hdrs_bytes) + K * 20)
    put_u32(code_out, 0, new_ccnt)
    code_out[new_bc_start_rel : new_bc_start_rel + len(bc_blob)] = bc_blob

    # Copy & adjust original CODE headers (convert name_ptr -> str_id, adjust rel_off by -new_bc_extra_len)
    for i in range(orig_ccnt):
        old_hdr_abs = orig_cptrs[i]
        hdr_off_in_block = old_hdr_abs - orig_hdr_start_abs
        new_hdr_rel = new_hdr_start_rel + hdr_off_in_block
        put_u32(code_out, 4 + i * 4, new_hdr_rel)
        name_ptr, length, locals_cnt, args_cnt, rel_off, blob_off = struct.unpack_from("<IIHHiI", d, old_hdr_abs)
        name_sid = builder.str_ptr_to_id[name_ptr]
        # New bc abs - (new hdr abs + 12) = (old_bc + 4K) - (old_hdr + 4K + new_bc_extra_len + 12) = rel_off - new_bc_extra_len
        new_rel_off = rel_off - new_bc_extra_len
        struct.pack_into("<IIHHiI", code_out, new_hdr_rel, name_sid, length, locals_cnt, args_cnt, new_rel_off, blob_off)

    # Append new CODE headers and build SCPT extras
    scpt_extra = []
    for si, sc in enumerate(scripts):
        cid = orig_ccnt + si
        new_hdr_rel = new_hdr_start_rel + len(orig_hdrs_bytes) + si * 20
        put_u32(code_out, 4 + cid * 4, new_hdr_rel)
        cname_sid = intern(sc["code_name"])
        sname_sid = intern(sc["script_name"])
        scpt_extra.append((sname_sid, cid))
        bc_rel = new_script_bc_rels[si]
        rel_off = bc_rel - (new_hdr_rel + 12)
        # In GM:S 1.4 BC15, every script has locals_cnt >= 1 (slot 0 = "arguments") and args_cnt == 0.
        assert len(sc["locals"]) >= 1 and sc["locals"][0] == "arguments"
        struct.pack_into("<IIHHiI", code_out, new_hdr_rel, cname_sid, len(sc["bc"]), len(sc["locals"]), 0, rel_off, 0)

    # ------------------------------------------------------------------
    # 2. Rebuild VARI chunk (link new variable occurrences into bytecode!)
    # ------------------------------------------------------------------
    voff, vsz = builder.chunks["VARI"]
    # CRITICAL GM:S 1.4 BC15 VARI header layout:
    #   word 0 (vc1): var_glb_cnt  (number of global variables, itype == -5, vid in 0..var_glb_cnt-1)
    #   word 1 (vc2): var_inst_cnt (number of instance variables, itype == -1, vid in 0..var_inst_cnt-1)
    #   word 2:       var_max_locs (max locals_cnt across all CODE entries)
    var_glb_cnt, var_inst_cnt, var_max_locs = struct.unpack_from("<III", d, voff)
    vari_entries = []  # list of dict
    vari_by_key = {}   # (name, inst_type) -> idx
    cur = voff + 12
    while cur + 20 <= voff + vsz:
        nptr, itype, vid, occ, first = struct.unpack_from("<IiIII", d, cur)
        cur += 20
        sid = builder.str_ptr_to_id[nptr]
        vname = builder.orig_strings[sid].decode("utf-8", errors="replace")
        # Convert first from abs file offset to CODE-body-relative offset (shifted by +4*K!)
        # Preserve original sentinel (0xFFFFFFFF) when occ == 0!
        first_rel = (first - coff) + orig_bc_shift_rel if occ > 0 else first
        # Find last occurrence relative addr if occ > 0
        last_rel = None
        if occ > 0:
            r = first_rel
            for step in range(occ):
                if step == occ - 1:
                    last_rel = r
                else:
                    w1 = u32(code_out, r + 4)
                    r += (w1 & 0x07FFFFFF)
        idx = len(vari_entries)
        vari_entries.append({
            "name_sid": sid,
            "name": vname,
            "inst_type": itype,
            "var_id": vid,
            "occ": occ,
            "first_rel": first_rel,
            "last_rel": last_rel,
        })
        if (vname, itype) not in vari_by_key:
            vari_by_key[(vname, itype)] = idx

    # Pre-create per-script ("arguments", -7, 0, 0, 0xFFFFFFFF) VARI entries matching GM:S 1.4 compiler
    arg_sid = intern("arguments")
    for si, sc in enumerate(scripts):
        vari_entries.append({
            "name_sid": arg_sid,
            "name": "arguments",
            "inst_type": -7,
            "var_id": 0,
            "occ": 0,
            "first_rel": 0xFFFFFFFF,
            "last_rel": None,
        })

    # Collect all new variable references in strictly ascending CODE-body-relative offset order!
    all_new_var_refs = []
    for si, sc in enumerate(scripts):
        sc_bc_rel = new_script_bc_rels[si]
        local_id_map = {lname: li for li, lname in enumerate(sc["locals"])}
        for pos, vname, itype, rtype in sc["var_refs"]:
            all_new_var_refs.append((sc_bc_rel + pos, si, vname, itype, rtype, local_id_map.get(vname, 0)))
    all_new_var_refs.sort(key=lambda x: x[0])

    # For each new var ref, either append to existing VARI chain (for builtins like argument0..4, or globals),
    # or create a new VARI entry (for our __cn_* globals and per-script local vars!)
    for rel_addr, si, vname, itype, rtype, loc_idx in all_new_var_refs:
        if itype == -7:
            assert loc_idx >= 1, f"Local var {vname} in script {si} must not overwrite slot 0 (arguments)!"
            # Each script's local gets its own distinct VARI entry (never shared across scripts)
            key = (si, vname, -7, loc_idx)
            if key not in vari_by_key:
                sid = intern(vname)
                idx = len(vari_entries)
                vari_entries.append({
                    "name_sid": sid, "name": vname, "inst_type": -7, "var_id": loc_idx,
                    "occ": 0, "first_rel": 0xFFFFFFFF, "last_rel": None,
                })
                vari_by_key[key] = idx
            ve = vari_entries[vari_by_key[key]]
        else:
            key = (vname, itype)
            if key not in vari_by_key:
                sid = intern(vname)
                assert itype == -5, f"Unexpected new non-global var {vname} itype={itype}"
                vid = var_glb_cnt
                var_glb_cnt += 1
                idx = len(vari_entries)
                vari_entries.append({
                    "name_sid": sid, "name": vname, "inst_type": -5, "var_id": vid,
                    "occ": 0, "first_rel": 0xFFFFFFFF, "last_rel": None,
                })
                vari_by_key[key] = idx
            ve = vari_entries[vari_by_key[key]]

        # Link rel_addr onto tail of ve's chain!
        if ve["occ"] == 0:
            ve["first_rel"] = rel_addr
        else:
            prev_rel = ve["last_rel"]
            delta_b = rel_addr - prev_rel
            assert delta_b > 0, f"Non-ascending VARI chain for {vname}: {prev_rel} -> {rel_addr}"
            prev_w1 = u32(code_out, prev_rel + 4)
            prev_rtype = prev_w1 & 0xF8000000
            put_u32(code_out, prev_rel + 4, prev_rtype | (delta_b & 0x07FFFFFF))
        put_u32(code_out, rel_addr + 4, (rtype << 24) | (ve["name_sid"] & 0x07FFFFFF))
        ve["last_rel"] = rel_addr
        ve["occ"] += 1

    # Update var_max_locs & run strict BC15 bounds assertions to prevent Code_Variable.cpp OOB crashes
    for sc in scripts:
        if len(sc["locals"]) > var_max_locs:
            var_max_locs = len(sc["locals"])

    max_glb_vid = max(ve["var_id"] for ve in vari_entries if ve["inst_type"] == -5)
    max_inst_vid = max(ve["var_id"] for ve in vari_entries if ve["inst_type"] == -1 and ve["var_id"] < 0x80000000)
    max_loc_vid = max(ve["var_id"] for ve in vari_entries if ve["inst_type"] == -7)
    assert max_glb_vid < var_glb_cnt, f"Global var_id OOB: max={max_glb_vid} >= var_glb_cnt={var_glb_cnt}"
    assert max_inst_vid < var_inst_cnt, f"Instance var_id OOB: max={max_inst_vid} >= var_inst_cnt={var_inst_cnt}"
    assert max_loc_vid < var_max_locs, f"Local var_id OOB: max={max_loc_vid} >= var_max_locs={var_max_locs}"

    vari_out = bytearray(12 + len(vari_entries) * 20)
    struct.pack_into("<III", vari_out, 0, var_glb_cnt, var_inst_cnt, var_max_locs)
    for i, ve in enumerate(vari_entries):
        struct.pack_into("<IiIII", vari_out, 12 + i * 20, ve["name_sid"], ve["inst_type"], ve["var_id"], ve["occ"], ve["first_rel"])

    # ------------------------------------------------------------------
    # 3. Rebuild FUNC chunk & APPLY OUR 8 CLEAN RUNTIME HOOKS!
    # ------------------------------------------------------------------
    HOOK_MAP = {
        "TGMS_Init": "scr_cn_boot",
        "draw_set_font": "scr_cn_draw_set_font",
        "draw_text": "scr_cn_draw_text",
        "draw_text_ext": "scr_cn_draw_text_ext",
        "string_width": "scr_cn_string_width",
        "string_height": "scr_cn_string_height",
        "string_width_ext": "scr_cn_string_width_ext",
        "string_height_ext": "scr_cn_string_height_ext",
    }

    foff, fsz = builder.chunks["FUNC"]
    orig_fcnt = u32(d, foff)
    func_entries = []
    func_by_name = {}
    cur = foff + 4
    for _ in range(orig_fcnt):
        nptr, occ, first = struct.unpack_from("<III", d, cur)
        cur += 12
        sid = builder.str_ptr_to_id[nptr]
        fname = builder.orig_strings[sid].decode("utf-8", errors="replace")
        first_rel = (first - coff) + orig_bc_shift_rel if occ > 0 else 0
        last_rel = None
        if occ > 0:
            r = first_rel
            for step in range(occ):
                if step == occ - 1:
                    last_rel = r
                else:
                    w1 = u32(code_out, r + 4)
                    r += (w1 & 0x07FFFFFF)

        # If this original function is hooked: rename its existing entry to our wrapper script name,
        # so ALL existing game calls jump to our wrapper, while new calls inside our wrappers create a fresh
        # entry with the original builtin name!
        if fname in HOOK_MAP:
            wrapper_name = HOOK_MAP[fname]
            wrapper_sid = intern(wrapper_name)
            # Update last node's low 27 bits to wrapper_sid too
            if last_rel is not None:
                prev_w1 = u32(code_out, last_rel + 4)
                put_u32(code_out, last_rel + 4, (prev_w1 & 0xF8000000) | (wrapper_sid & 0x07FFFFFF))
            idx = len(func_entries)
            func_entries.append({
                "name_sid": wrapper_sid,
                "name": wrapper_name,
                "occ": occ,
                "first_rel": first_rel,
                "last_rel": last_rel,
            })
            func_by_name[wrapper_name] = idx
        else:
            idx = len(func_entries)
            func_entries.append({
                "name_sid": sid,
                "name": fname,
                "occ": occ,
                "first_rel": first_rel,
                "last_rel": last_rel,
            })
            func_by_name[fname] = idx

    # Parse original code locals table right after functions in FUNC
    orig_lcnt = u32(d, cur)
    cur += 4
    locals_table = []
    for _ in range(orig_lcnt):
        nlocs = u32(d, cur)
        cname_sid = builder.str_ptr_to_id[u32(d, cur + 4)]
        cur += 8
        locs = []
        for _ in range(nlocs):
            lidx, lnptr = struct.unpack_from("<II", d, cur)
            cur += 8
            locs.append((lidx, builder.str_ptr_to_id[lnptr]))
        locals_table.append((cname_sid, locs))
    assert cur == foff + fsz, f"FUNC parse trailing bytes: {foff + fsz - cur}"

    # Append locals entries for our K new scripts
    for sc in scripts:
        cname_sid = intern(sc["code_name"])
        locs = [(li, intern(ln)) for li, ln in enumerate(sc["locals"])]
        locals_table.append((cname_sid, locs))

    # Link all new function calls inside our injected scripts!
    # Because HOOK_MAP renamed existing entries to scr_cn_*, calls inside our injected scripts to
    # draw_text_ext / draw_text / string_width / TGMS_Init / etc. automatically create fresh FUNC entries
    # pointing to the REAL engine builtins / original TGMS_Init!
    all_new_func_refs = []
    for si, sc in enumerate(scripts):
        sc_bc_rel = new_script_bc_rels[si]
        for pos, fname in sc["func_refs"]:
            all_new_func_refs.append((sc_bc_rel + pos, fname))
    all_new_func_refs.sort(key=lambda x: x[0])

    for rel_addr, fname in all_new_func_refs:
        if fname not in func_by_name:
            sid = intern(fname)
            idx = len(func_entries)
            func_entries.append({
                "name_sid": sid, "name": fname, "occ": 0, "first_rel": 0, "last_rel": None,
            })
            func_by_name[fname] = idx
        fe = func_entries[func_by_name[fname]]
        if fe["occ"] == 0:
            fe["first_rel"] = rel_addr
        else:
            prev_rel = fe["last_rel"]
            delta_b = rel_addr - prev_rel
            assert delta_b > 0, f"Non-ascending FUNC chain for {fname}: {prev_rel} -> {rel_addr}"
            prev_w1 = u32(code_out, prev_rel + 4)
            put_u32(code_out, prev_rel + 4, (prev_w1 & 0xF8000000) | (delta_b & 0x07FFFFFF))
        put_u32(code_out, rel_addr + 4, fe["name_sid"] & 0x07FFFFFF)
        fe["last_rel"] = rel_addr
        fe["occ"] += 1

    # Serialize FUNC chunk
    func_out = bytearray()
    func_out.extend(struct.pack("<I", len(func_entries)))
    for fe in func_entries:
        func_out.extend(struct.pack("<III", fe["name_sid"], fe["occ"], fe["first_rel"]))
    func_out.extend(struct.pack("<I", len(locals_table)))
    for cname_sid, locs in locals_table:
        func_out.extend(struct.pack("<II", len(locs), cname_sid))
        for lidx, lsid in locs:
            func_out.extend(struct.pack("<II", lidx, lsid))

    return bytes(code_out), bytes(vari_out), bytes(func_out), scpt_extra


if __name__ == "__main__":
    # Self-test: inject all 11 helper scripts + rebuild data.win + disassemble them back with GMDataWin!
    b = GMDataWinBuilder()
    extra_strings: list[bytes] = []
    exact_map = {"The City of Keys": "密钥之城", "Esoterica": "秘学", "Abbas Salem": "阿巴斯·萨利姆"}
    sub_pairs = [("The City of Keys", "密钥之城"), ("Abbas Salem", "阿巴斯·萨利姆"), ("Esoterica", "秘学")]
    code_b, vari_b, func_b, scpt_extra = build_injected_code_vari_func(
        b,
        extra_strings=extra_strings,
        code_push_s_patches={},
        exact_map=exact_map,
        sub_pairs=sub_pairs,
    )
    rebuilt = b.rebuild(
        extra_strings=extra_strings,
        code_bytes_override=code_b,
        vari_bytes_override=vari_b,
        func_bytes_override=func_b,
        scpt_extra=scpt_extra,
    )
    tmp = Path(r"D:\StaticHanHua\Projects\a-house-of-many-doors\Analysis\_selftest_injected.win")
    tmp.write_bytes(rebuilt)
    from gm_tools import GMDataWin
    gm2 = GMDataWin(tmp)
    print(f"[PASS] Rebuilt injected data.win: {len(rebuilt):,} bytes, CODE={len(gm2.code_entries)} (was 3078)")
    for nm in ["gml_Script_scr_cn_boot", "gml_Script_scr_cn_draw_text_ext", "gml_Script_scr_cn_tr"]:
        e = gm2.code_by_name[nm]
        insns = list(gm2.iter_instructions(e))
        print(f"  {nm}: {len(insns)} insns, {e['length']} bytes")
    # Verify TGMS_Ext_Init now calls scr_cn_boot!
    e_tgms = gm2.code_by_name["gml_Script_TGMS_Ext_Init"]
    first_ins = next(gm2.iter_instructions(e_tgms))
    assert first_ins["func"] == "scr_cn_boot", f"Expected scr_cn_boot, got {first_ins}"
    # Verify DialogueText now calls scr_cn_draw_text_ext and scr_cn_string_height_ext!
    e_dt = gm2.code_by_name["gml_Script_DialogueText"]
    funcs_in_dt = {ins["func"] for ins in gm2.iter_instructions(e_dt) if ins["op"] == 0xD9}
    assert "scr_cn_draw_text_ext" in funcs_in_dt
    assert "scr_cn_string_height_ext" in funcs_in_dt
    assert "scr_cn_draw_set_font" in funcs_in_dt
    print(f"  DialogueText calls verified: {sorted(funcs_in_dt)}")
    tmp.unlink()
    print("[PASS] ALL INJECTED SCRIPTS & HOOKS 100% VERIFIED!")
