"""Draw the reproducible annotation sample: 15 Qiskit bug issues before and 15 after
the Rust migration start, within equal-length windows. Writes analysis/annotation_sample.xlsx
(plus a CSV copy). Re-running with the same seed and data gives the same sample.

Usage:  python scripts/sample_annotation.py
        python scripts/sample_annotation.py --rust-heavy
          (version 2: after window starts at Qiskit 1.0 / RUST_HEAVY_START instead of the first Rust
           commit, same length; the before window and its 15 issues are identical in both versions)
"""
import argparse
import os
import pandas as pd
from openpyxl import load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

from config import DATA, OUT, SEED, SAMPLE_PER_PERIOD, RUST_HEAVY_START, window

# Draft codebook (to be finalized with the team). Keys are dimension names, values the allowed labels.
CODEBOOK = {
    "rust_relation": ["rust", "python", "mixed", "unclear"],
    "bug_type": ["crash", "wrong_behavior", "performance", "environment", "documentation", "not_a_bug"],
}
DESCRIPTIONS = {
    "rust_relation": "Which language the fault lives in: rust, python, mixed (both, or the Python/Rust boundary), or unclear.",
    "bug_type": "What kind of bug it is.",
}
ANNOTATORS = ["A", "B"]

COMPONENT_FROM_LABEL = {
    "mod: transpiler": "transpiler", "mod: circuit": "circuit", "mod: quantum info": "quantum_info",
    "mod: synthesis": "synthesis", "mod: qpy": "serialization", "mod: qasm2": "serialization",
    "mod: qasm3": "serialization", "mod: primitives": "primitives", "mod: visualization": "visualization",
}


def guess_component(labels):
    for lab in str(labels).split(";"):
        if lab.strip() in COMPONENT_FROM_LABEL:
            return COMPONENT_FROM_LABEL[lab.strip()]
    return ""


def main():
    items = pd.read_csv(f"{DATA}/items.csv", encoding="utf-8-sig", parse_dates=["created_at"])
    prs = items[items.type == "pr"].set_index("item_id")
    bugs = items[(items.repo == "Qiskit/qiskit") & (items.type == "issue")
                 & (items.is_bug == True) & (items.author_is_bot != True)]
    ap = argparse.ArgumentParser()
    ap.add_argument("--rust-heavy", action="store_true", help="after window starts at RUST_HEAVY_START")
    args = ap.parse_args()
    args.name = "annotation_sample_rust_heavy" if args.rust_heavy else "annotation_sample"
    start, cut, end = window()
    a_start, a_end = cut, end
    if args.rust_heavy:
        a_start = RUST_HEAVY_START
        a_end = a_start + (cut - start)
    periods = {
        "before": bugs[(bugs.created_at >= start) & (bugs.created_at < cut)],
        "after": bugs[(bugs.created_at >= a_start) & (bugs.created_at < a_end)],
    }
    parts = []
    for name, pool in periods.items():
        pool = pool.sort_values("item_id")  # fixed order so the seed is the only source of randomness
        s = pool.sample(n=SAMPLE_PER_PERIOD, random_state=SEED).copy()
        s.insert(0, "period", name)
        s["pool_size"] = len(pool)
        parts.append(s)
        print(f"{name}: {len(pool)} eligible bug issues, sampled {len(s)}")
    s = pd.concat(parts)

    def fix_prs(row):
        # Keep only PRs that link back to this issue. GitHub's closedByPullRequestsReferences can
        # include PRs from other repos, which the collector stores under this repo's number.
        ids = [x for x in str(row.linked_items).split(";") if x and x in prs.index
               and row.item_id in str(prs.loc[x, "linked_items"]).split(";")]
        return ";".join(ids)

    def fix_touches_rust(ids):
        if not ids:
            return ""
        return str(any(prs.loc[i, "pr_touches_rust"] == True for i in ids.split(";")))

    s["fix_prs"] = s.apply(fix_prs, axis=1)
    s["fix_pr_touches_rust"] = s.fix_prs.map(fix_touches_rust)
    s["fix_pr_urls"] = s.fix_prs.map(lambda ids: " ".join(prs.loc[i, "url"] for i in ids.split(";")) if ids else "")
    s["component_guess"] = s.labels.map(guess_component)
    s["created"] = s.created_at.dt.strftime("%Y-%m-%d")
    s["body_excerpt"] = s.body.fillna("").str.slice(0, 3000)
    s = s.sort_values(["period", "created_at"], ascending=[False, True])
    s.insert(0, "sample_id", [f"S{i:02d}" for i in range(1, len(s) + 1)])

    info_cols = ["sample_id", "period", "item_id", "url", "title", "created", "state", "state_reason",
                 "labels", "component_guess", "fix_prs", "fix_pr_urls", "fix_pr_touches_rust",
                 "comments_count", "body_excerpt"]
    out = s[info_cols].copy()
    ann_cols = []
    for a in ANNOTATORS:
        for dim in CODEBOOK:
            out[f"{a}_{dim}"] = ""
            ann_cols.append((f"{a}_{dim}", dim))
        out[f"{a}_notes"] = ""
    os.makedirs(OUT, exist_ok=True)
    out.to_csv(f"{OUT}/{args.name}.csv", index=False, encoding="utf-8-sig")

    xlsx = f"{OUT}/{args.name}.xlsx"
    with pd.ExcelWriter(xlsx, engine="openpyxl") as w:
        out.to_excel(w, sheet_name="annotate", index=False)
        cb = [(d, DESCRIPTIONS[d], v) for d, vals in CODEBOOK.items() for v in vals]
        pd.DataFrame(cb, columns=["dimension", "description", "label"]).to_excel(w, sheet_name="codebook", index=False)
        lists = pd.DataFrame({d: pd.Series(v) for d, v in CODEBOOK.items()})
        lists.to_excel(w, sheet_name="lists", index=False)
        meta = pd.DataFrame({
            "key": ["rust_start", "before_window", "after_window", "seed", "per_period",
                    "before_pool", "after_pool", "filter"],
            "value": [str(cut), f"{start.date()} to {cut.date()}", f"{a_start.date()} to {a_end.date()}", SEED,
                      SAMPLE_PER_PERIOD, len(periods["before"]), len(periods["after"]),
                      "Qiskit issues with label 'bug', non-bot authors, created_at in window"],
        })
        meta.to_excel(w, sheet_name="sampling_info", index=False)

    wb = load_workbook(xlsx)
    ws = wb["annotate"]
    header = [c.value for c in ws[1]]
    n = ws.max_row
    lists_ws = wb["lists"]
    dims = list(CODEBOOK)
    fill = PatternFill("solid", fgColor="FFF2CC")
    for col_name, dim in ann_cols:
        ci = header.index(col_name) + 1
        letter = ws.cell(1, ci).column_letter
        li = dims.index(dim) + 1
        ll = lists_ws.cell(1, li).column_letter
        dv = DataValidation(type="list", formula1=f"=lists!${ll}$2:${ll}${len(CODEBOOK[dim]) + 1}", allow_blank=True)
        ws.add_data_validation(dv)
        dv.add(f"{letter}2:{letter}{n}")
        for r in range(1, n + 1):
            ws.cell(r, ci).fill = fill
    widths = {"title": 45, "url": 40, "labels": 25, "body_excerpt": 60, "fix_pr_urls": 30}
    for ci, name in enumerate(header, 1):
        ws.column_dimensions[ws.cell(1, ci).column_letter].width = widths.get(name, 16)
        ws.cell(1, ci).font = Font(bold=True)
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical="top")
        ws.row_dimensions[row[0].row].height = 90
    ws.freeze_panes = "F2"
    wb.save(xlsx)
    print("wrote", xlsx)


if __name__ == "__main__":
    main()
