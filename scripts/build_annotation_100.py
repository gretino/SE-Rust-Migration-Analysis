"""Round 2: extend the 45-issue annotation sample to 100 and add the `category` label.

Draws 34 pre-Rust, 33 early-Rust and 33 Rust-heavy Qiskit bug issues with the same pools, order and seed
as round 1. Because pandas' sample() with a fixed seed returns a prefix-consistent draw, the first 15 per
group are exactly the round-1 issues; the script checks this. Round-1 ids (A01-A45) are kept, new issues
get A46-A100 in shuffled order.

Outputs:
  annotation_package_100/annotation_sheet_100.xlsx  one shared sheet, checked round-1 labels prefilled
  annotation_package_100/README.md
  analysis/annotation_key_100.csv                           id -> period (do NOT send)
Usage:  python scripts/build_annotation_100.py
"""
import os
import pandas as pd
from openpyxl import load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

from config import DATA, OUT, SEED, RUST_HEAVY_START, window

PKG = "annotation_package_100"
TARGET = {"pre_rust": 34, "early_rust": 33, "rust_heavy": 33}
# Path to the round-1 verification workbook (not in the repository).
ROUND1 = os.environ.get("ROUND1_SHEET", "annotated/round1_verification.xlsx")
# Round-1 rust_relation after the second annotator's check (the "Proposed" column of the verification workbook)
ROUND1_COL = "Proposed language"

CODEBOOK = {
    "rust_relation": ["rust", "python", "mixed", "unclear"],
    "category": ["functional", "memory", "build_dependency", "other"],
}
LABEL_HELP = {
    "rust": "Bug is in Rust code.",
    "python": "Bug is in Python code.",
    "mixed": "Bug involves both Rust and Python.",
    "unclear": "Can't tell.",
    "functional": "A feature or logic doesn't work as intended.",
    "memory": "Memory leak, high memory use, memory corruption or segfault.",
    "build_dependency": "Build, packaging, platform or third-party dependency problem.",
    "other": "Anything else: docs, numerical precision, concurrency, not a bug.",
}

README = """For each of the 100 issues in the `annotate` sheet, fill in the two yellow columns,
`rust_relation` and `category`, by choosing from the dropdowns. Open the issue link and any fix PR to decide.
Rows A01 to A45 already have `rust_relation` from the first round, so they only need `category`.
The annotator fills in the sheet first; the checker then reviews a copy and changes any label they disagree with.

rust_relation:
{rust_relation}

category:
{category}
"""


def bullets(dim):
    return "\n".join(f"- `{v}`: {LABEL_HELP[v]}" for v in CODEBOOK[dim])


def draw():
    items = pd.read_csv(f"{DATA}/items.csv", encoding="utf-8-sig", parse_dates=["created_at"])
    prs = items[items.type == "pr"].set_index("item_id")
    bugs = items[(items.repo == "Qiskit/qiskit") & (items.type == "issue")
                 & (items.is_bug == True) & (items.author_is_bot != True)]
    start, cut, end = window()
    hs = RUST_HEAVY_START
    pools = {
        "pre_rust": bugs[(bugs.created_at >= start) & (bugs.created_at < cut)],
        "early_rust": bugs[(bugs.created_at >= cut) & (bugs.created_at < end)],
        "rust_heavy": bugs[(bugs.created_at >= hs) & (bugs.created_at < hs + (cut - start))],
    }
    parts = []
    for g, pool in pools.items():
        s = pool.sort_values("item_id").sample(n=TARGET[g], random_state=SEED).copy()
        s["group"] = g
        s["pool_size"] = len(pool)
        parts.append(s)
        print(f"{g}: pool {len(pool)}, sampled {len(s)}")
    s = pd.concat(parts)

    def fix_prs(row):
        ids = [x for x in str(row.linked_items).split(";") if x and x in prs.index
               and row.item_id in str(prs.loc[x, "linked_items"]).split(";")]
        return ";".join(ids)

    s["fix_prs"] = s.apply(fix_prs, axis=1)
    s["fix_pr_touches_rust"] = s.fix_prs.map(
        lambda ids: str(any(prs.loc[i, "pr_touches_rust"] == True for i in ids.split(";"))) if ids else "")
    s["fix_pr_urls"] = s.fix_prs.map(lambda ids: " ".join(prs.loc[i, "url"] for i in ids.split(";")) if ids else "")
    s["created"] = s.created_at.dt.strftime("%Y-%m-%d")
    s["body_excerpt"] = s.body.fillna("").str.slice(0, 3000)
    return s


def main():
    s = draw()
    key1 = pd.read_csv(f"{OUT}/annotation_key.csv", encoding="utf-8-sig")
    old = s[s.item_id.isin(key1.item_id)]
    assert len(old) == 45, f"round-1 issues not reproduced ({len(old)}/45)"
    s = s.merge(key1[["item_id", "annotation_id"]], on="item_id", how="left")
    new = s[s.annotation_id.isna()].sample(frac=1, random_state=SEED).index
    s.loc[new, "annotation_id"] = [f"A{i:03d}" if i >= 100 else f"A{i:02d}" for i in range(46, 46 + len(new))]
    s["round"] = s.annotation_id.map(lambda a: 1 if a in set(key1.annotation_id) else 2)
    s = s.sort_values("annotation_id", key=lambda c: c.str[1:].astype(int)).reset_index(drop=True)
    s[["annotation_id", "item_id", "group", "round", "created", "pool_size"]].to_csv(
        f"{OUT}/annotation_key_100.csv", index=False, encoding="utf-8-sig")
    s.rename(columns={"item_id": "issue"}).to_csv(f"{OUT}/annotation_sample_100.csv", index=False, encoding="utf-8-sig")

    round1 = pd.read_excel(ROUND1, sheet_name="Verification").set_index("ID")
    os.makedirs(PKG, exist_ok=True)
    readme = README.format(**{d: bullets(d) for d in CODEBOOK})
    open(f"{PKG}/README.md", "w", encoding="utf-8").write(readme)
    ann = list(CODEBOOK)
    for name, lcol in {"100": ROUND1_COL}.items():
        sheet = s.rename(columns={"item_id": "issue"})[
            ["annotation_id", "round", "issue", "url", "title", "created", "state", "state_reason", "labels",
             "fix_pr_urls", "fix_pr_touches_rust", "body_excerpt"]].copy()
        sheet["rust_relation"] = sheet.annotation_id.map(lambda a: round1[lcol].get(a, ""))
        sheet["category"] = ""
        order = ["annotation_id", "round", "issue", "url", "title"] + ann + \
                ["created", "state", "state_reason", "labels", "fix_pr_urls", "fix_pr_touches_rust", "body_excerpt"]
        sheet = sheet[order]
        xlsx = f"{PKG}/annotation_sheet_{name}.xlsx"
        with pd.ExcelWriter(xlsx, engine="openpyxl") as w:
            pd.DataFrame({"README": readme.splitlines()}).to_excel(w, sheet_name="README", index=False)
            sheet.to_excel(w, sheet_name="annotate", index=False)
            pd.DataFrame([(d, v, LABEL_HELP[v]) for d in ann for v in CODEBOOK[d]],
                         columns=["column", "label", "definition"]).to_excel(w, sheet_name="codebook", index=False)
            pd.DataFrame({d: pd.Series(v) for d, v in CODEBOOK.items()}).to_excel(w, sheet_name="lists", index=False)
        style(xlsx, ann, len(sheet))
        print("wrote", xlsx)


def style(xlsx, ann, n):
    wb = load_workbook(xlsx)
    ws = wb["annotate"]
    header = [c.value for c in ws[1]]
    yellow, grey = PatternFill("solid", fgColor="FFF2CC"), PatternFill("solid", fgColor="EDEDED")
    for ci, name in enumerate(header, 1):
        letter = ws.cell(1, ci).column_letter
        ws.cell(1, ci).font = Font(bold=True)
        mine = name in ann
        for r in range(1, n + 2):
            ws.cell(r, ci).fill = yellow if mine else grey
            ws.cell(r, ci).alignment = Alignment(wrap_text=True, vertical="top")
        ws.column_dimensions[letter].width = {"title": 45, "url": 38, "body_excerpt": 80, "notes": 40,
                                              "labels": 22, "fix_pr_urls": 30, "round": 8}.get(name, 16)
        if name in ann:
            ll = wb["lists"].cell(1, ann.index(name) + 1).column_letter
            dv = DataValidation(type="list", formula1=f"=lists!${ll}$2:${ll}${len(CODEBOOK[name]) + 1}",
                                allow_blank=True, showErrorMessage=True)
            ws.add_data_validation(dv)
            dv.add(f"{letter}2:{letter}{n + 1}")
    for r in range(2, n + 2):
        ws.row_dimensions[r].height = 110
    ws.freeze_panes = "D2"
    wb["README"].column_dimensions["A"].width = 130
    for row in wb["README"].iter_rows(min_row=2):
        row[0].alignment = Alignment(wrap_text=True)
        if str(row[0].value or "").startswith("#"):
            row[0].font = Font(bold=True)
    for col, wdt in zip("ABC", [16, 22, 70]):
        wb["codebook"].column_dimensions[col].width = wdt
    wb["lists"].sheet_state = "hidden"
    wb.active = 1
    wb.save(xlsx)


if __name__ == "__main__":
    main()
