"""Complete audit of every string consumer (CALL, VAR, RET, CMP) in A House of Many Doors."""
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from gm_tools import GMDataWin, OPCODES

PASS_THROUGH_FUNCS = {
    "choose", "string", "string_upper", "string_lower", "string_letters",
    "string_digits", "string_lettersdigits", "string_replace", "string_replace_all",
    "string_copy", "string_delete", "string_insert",
}


def analyze_code_entry(gm: GMDataWin, entry: dict):
    insns = list(gm.iter_instructions(entry))
    results = []
    push_records = {}
    stack = []

    def pop_one():
        return stack.pop() if stack else {"sources": [], "kind": "unknown"}

    for idx, ins in enumerate(insns):
        op = ins["op"]
        if op == 0xC0:
            if ins["t1"] == 6:
                rec = {
                    "code_name": entry["name"],
                    "code_id": entry["id"],
                    "ins_idx": idx,
                    "addr": ins["addr"],
                    "rel": ins["rel"],
                    "str_id": ins["str_id"],
                    "text": ins["val"],
                    "consumers": [],
                    "in_concat": False,
                    "via_choose": False,
                }
                push_records[idx] = rec
                results.append(rec)
                stack.append({"sources": [idx], "kind": "str"})
            elif ins["t1"] == 5:
                ref_type = (gm.data[ins["addr"] + 7] >> 3) & 0x1F
                if ref_type == 0x00:
                    idx_val = pop_one()
                    inst_val = pop_one()
                    for s in idx_val["sources"]:
                        push_records[s]["consumers"].append(f"ARRAY_IDX:{ins['var'][0]}")
                elif ref_type == 0x10:
                    pop_one()
                stack.append({"sources": [], "kind": f"var:{ins['var'][0]}"})
            else:
                stack.append({"sources": [], "kind": "const"})
        elif op in (0xC1, 0xC2, 0xC3):
            ref_type = (gm.data[ins["addr"] + 7] >> 3) & 0x1F
            if ref_type == 0x00:
                idx_val = pop_one()
                inst_val = pop_one()
                for s in idx_val["sources"]:
                    push_records[s]["consumers"].append(f"ARRAY_IDX:{ins['var'][0]}")
            stack.append({"sources": [], "kind": f"var:{ins['var'][0]}"})
        elif op == 0x84:
            stack.append({"sources": [], "kind": "int"})
        elif op == 0x07:
            pass
        elif op == 0x86:
            n = (ins["w"] & 0xFF) + 1
            if len(stack) >= n:
                items = stack[-n:]
                for it in items:
                    stack.append({"sources": list(it["sources"]), "kind": it["kind"]})
            else:
                stack.append({"sources": [], "kind": "dup"})
        elif op == 0x0C:  # Add
            b = pop_one()
            a = pop_one()
            merged = a["sources"] + b["sources"]
            for s in merged:
                push_records[s]["in_concat"] = True
            stack.append({"sources": merged, "kind": "concat" if merged else "num"})
        elif op in (0x08, 0x09, 0x0A, 0x0B, 0x0D, 0x0E, 0x0F, 0x10, 0x13, 0x14):
            b = pop_one()
            a = pop_one()
            for s in a["sources"] + b["sources"]:
                push_records[s]["consumers"].append(f"OP:{OPCODES[op]}")
            stack.append({"sources": [], "kind": "op"})
        elif op in (0x11, 0x12):
            pop_one()
            stack.append({"sources": [], "kind": "unary"})
        elif op == 0x15:  # Cmp
            b = pop_one()
            a = pop_one()
            for s in a["sources"]:
                push_records[s]["consumers"].append(f"CMP({ins['cmp']}):{b['kind']}")
            for s in b["sources"]:
                push_records[s]["consumers"].append(f"CMP({ins['cmp']}):{a['kind']}")
            stack.append({"sources": [], "kind": "bool"})
        elif op == 0x45:  # Pop
            if ins.get("swap"):
                if len(stack) >= 2:
                    stack[-1], stack[-2] = stack[-2], stack[-1]
            else:
                ref_type = (gm.data[ins["addr"] + 7] >> 3) & 0x1F
                vname = ins["var"][0]
                if ref_type == 0x00:
                    idx_val = pop_one()
                    inst_val = pop_one()
                    val = pop_one()
                    for s in idx_val["sources"]:
                        push_records[s]["consumers"].append(f"ARRAY_IDX:{vname}")
                    for s in val["sources"]:
                        push_records[s]["consumers"].append(f"VAR_ARR:{vname}")
                elif ref_type == 0x10:
                    pop_one()
                    val = pop_one()
                    for s in val["sources"]:
                        push_records[s]["consumers"].append(f"VAR:{vname}")
                else:
                    val = pop_one()
                    for s in val["sources"]:
                        push_records[s]["consumers"].append(f"VAR:{vname}")
        elif op == 0xD9:  # Call
            argc = ins["argc"]
            fname = ins["func"]
            args = [pop_one() for _ in range(argc)]
            if fname in PASS_THROUGH_FUNCS:
                merged = []
                for arg_val in args:
                    merged.extend(arg_val["sources"])
                if fname == "choose":
                    for s in merged:
                        push_records[s]["via_choose"] = True
                stack.append({"sources": merged, "kind": f"ret:{fname}"})
            else:
                for arg_i, arg_val in enumerate(args):
                    for s in arg_val["sources"]:
                        push_records[s]["consumers"].append(f"CALL:{fname}[{arg_i}]")
                stack.append({"sources": [], "kind": f"ret:{fname}"})
        elif op == 0xDA:
            argc = ins["argc"]
            pop_one()
            pop_one()
            for arg_i in range(argc):
                arg_val = pop_one()
                for s in arg_val["sources"]:
                    push_records[s]["consumers"].append(f"CALLV[{arg_i}]")
            stack.append({"sources": [], "kind": "ret:CallV"})
        elif op == 0x9C:
            val = pop_one()
            for s in val["sources"]:
                push_records[s]["consumers"].append(f"RET:{entry['name']}")
        elif op == 0x9E:
            val = pop_one()
            for s in val["sources"]:
                push_records[s]["consumers"].append("POPZ")
        elif op in (0xB7, 0xB8, 0xBA):
            pop_one()
    return results


def main():
    gm = GMDataWin()
    by_consumer = defaultdict(list)
    unconsumed_samples = []
    total = 0
    for entry in gm.code_entries:
        for r in analyze_code_entry(gm, entry):
            total += 1
            if not r["consumers"]:
                if len(unconsumed_samples) < 20:
                    unconsumed_samples.append((r["code_name"], r["text"][:80]))
                by_consumer["UNCONSUMED"].append(r)
            else:
                for c in r["consumers"]:
                    by_consumer[c].append(r)

    # Categorize summary
    summary = {}
    for c, recs in sorted(by_consumer.items(), key=lambda kv: -len(kv[1])):
        uniq = list(dict.fromkeys(r["text"] for r in recs))
        summary[c] = {
            "count": len(recs),
            "unique": len(uniq),
            "samples": [s[:120] for s in uniq[:5]],
            "scripts": list(dict.fromkeys(r["code_name"] for r in recs))[:5],
        }

    out = Path(r"D:\StaticHanHua\Projects\a-house-of-many-doors\Analysis\string_consumers.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"Total Push.s: {total:,}, distinct consumer buckets: {len(summary)}")
    calls = [(k, v) for k, v in summary.items() if k.startswith("CALL:")]
    vars_ = [(k, v) for k, v in summary.items() if k.startswith("VAR")]
    cmps = [(k, v) for k, v in summary.items() if k.startswith("CMP")]
    rets = [(k, v) for k, v in summary.items() if k.startswith("RET:")]
    print(f"CALL buckets: {len(calls)}, VAR buckets: {len(vars_)}, CMP buckets: {len(cmps)}, RET buckets: {len(rets)}")

    print("\n=== ALL CALL CONSUMERS WITH count >= 20 ===")
    for k, v in calls:
        if v["count"] >= 20:
            print(f"  {k:55s} n={v['count']:6d} u={v['unique']:5d} ex={v['samples'][:2]}")

    print("\n=== ALL VAR CONSUMERS WITH count >= 20 ===")
    for k, v in vars_:
        if v["count"] >= 20:
            print(f"  {k:55s} n={v['count']:6d} u={v['unique']:5d} ex={v['samples'][:2]}")

    print("\n=== UNCONSUMED SAMPLES ===")
    print(f"  count={len(by_consumer['UNCONSUMED'])}, samples={unconsumed_samples[:10]}")


if __name__ == "__main__":
    main()
