"""Build the package sent to annotators from the two samples:
  annotation_package/annotation_sheet.xlsx   45 unique issues, shuffled, period hidden; README + codebook sheets
  annotation_package/README.md               instructions for annotators
  analysis/annotation_key.csv                maps each annotation id to its period/version (do NOT send)
Run after sample_annotation.py (both versions).
Usage:  python scripts/build_annotation_package.py
"""
import os
import pandas as pd
from openpyxl import load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

from config import OUT, SEED
from sample_annotation import CODEBOOK, DESCRIPTIONS

PKG = "annotation_package"
LABEL_HELP = {
    "rust": "Bug is in Rust code.",
    "python": "Bug is in Python code.",
    "mixed": "Bug involves both Rust and Python.",
    "unclear": "Can't tell.",
    "crash": "Errors out or crashes.",
    "wrong_behavior": "Runs but does the wrong thing.",
    "performance": "Too slow, too much memory, or non-optimal output.",
    "environment": "Install, build, dependency or CI problem.",
    "documentation": "Docs or messages are wrong or missing.",
    "not_a_bug": "Feature request, question, or intended behavior.",
}

README = """## Columns in the `annotate` sheet
Grey columns are information, yellow columns are for you.

| Column | Meaning |
| --- | --- |
| `annotation_id` | Row id |
| `issue`, `url` | The GitHub issue and its link |
| `title`, `body_excerpt` | Issue title and start of its text |
| `created` | Date opened |
| `state`, `state_reason` | Open/closed; `completed` = fixed, `not_planned` = rejected |
| `labels` | GitHub labels |
| `fix_pr_urls` | PRs that fixed the issue |
| `fix_pr_touches_rust` | `True` if the fix changed Rust files |
| `rust_relation`, `bug_type` | **Your labels** (dropdowns) |
| `notes` | **Your notes**, for unclear cases |

## What to do
1. Make a copy of `annotation_sheet.xlsx` named `annotation_<yourname>.xlsx`.
2. For each row, open the `url`, read the issue and skim the discussion. If there is a fix PR, open it
   and look at the "Files changed" tab: which files were changed is the best evidence for `rust_relation`.
3. Choose one value for `rust_relation` and one for `bug_type` from the dropdowns.
4. Write a short note when the choice was not obvious.
5. Work independently. Do not discuss individual issues with the other annotator until both of you are done.
6. Send your file back when every row is filled. Expect about 3 to 5 minutes per issue.

## Labels
### rust_relation: where does the fault live?
{rust}

### bug_type: what kind of bug is it?
{btype}
"""


def bullets(dim):
    return "\n".join(f"- `{v}`: {LABEL_HELP[v]}" for v in CODEBOOK[dim])


def main():
    v1 = pd.read_csv(f"{OUT}/annotation_sample.csv", encoding="utf-8-sig")
    v2 = pd.read_csv(f"{OUT}/annotation_sample_rust_heavy.csv", encoding="utf-8-sig")
    v1["group"] = v1.period.map({"before": "pre_rust", "after": "early_rust"})
    v2["group"] = v2.period.map({"before": "pre_rust", "after": "rust_heavy"})
    both = pd.concat([v1, v2]).drop_duplicates("item_id").copy()
    both["in_version1"] = both.item_id.isin(v1.item_id)
    both["in_version2"] = both.item_id.isin(v2.item_id)
    both = both.sample(frac=1, random_state=SEED).reset_index(drop=True)
    n = len(both)
    both.insert(0, "annotation_id", [f"A{i:02d}" for i in range(1, n + 1)])
    key = both[["annotation_id", "item_id", "group", "in_version1", "in_version2", "sample_id", "created"]]
    key.to_csv(f"{OUT}/annotation_key.csv", index=False, encoding="utf-8-sig")

    sheet = both.rename(columns={"item_id": "issue"})[
        ["annotation_id", "issue", "url", "title", "created", "state", "state_reason", "labels",
         "fix_pr_urls", "fix_pr_touches_rust", "body_excerpt"]].copy()
    ann = list(CODEBOOK)
    for c in ann + ["notes"]:
        sheet[c] = ""
    # put annotation columns right after title so they are visible without scrolling
    order = ["annotation_id", "issue", "url", "title"] + ann + ["notes"] + \
            ["created", "state", "state_reason", "labels", "fix_pr_urls", "fix_pr_touches_rust", "body_excerpt"]
    sheet = sheet[order]

    readme = README.format(n=n, rust=bullets("rust_relation"), btype=bullets("bug_type"))
    os.makedirs(PKG, exist_ok=True)
    open(f"{PKG}/README.md", "w", encoding="utf-8").write(readme)

    xlsx = f"{PKG}/annotation_sheet.xlsx"
    with pd.ExcelWriter(xlsx, engine="openpyxl") as w:
        pd.DataFrame({"README": readme.splitlines()}).to_excel(w, sheet_name="README", index=False)
        sheet.to_excel(w, sheet_name="annotate", index=False)
        pd.DataFrame([(d, DESCRIPTIONS[d], v, LABEL_HELP[v]) for d in ann for v in CODEBOOK[d]],
                     columns=["column", "summary", "label", "definition"]).to_excel(w, sheet_name="codebook", index=False)
        pd.DataFrame({d: pd.Series(v) for d, v in CODEBOOK.items()}).to_excel(w, sheet_name="lists", index=False)

    wb = load_workbook(xlsx)
    ws = wb["annotate"]
    header = [c.value for c in ws[1]]
    yellow, grey = PatternFill("solid", fgColor="FFF2CC"), PatternFill("solid", fgColor="EDEDED")
    for ci, name in enumerate(header, 1):
        letter = ws.cell(1, ci).column_letter
        ws.cell(1, ci).font = Font(bold=True)
        mine = name in ann or name == "notes"
        for r in range(1, n + 2):
            ws.cell(r, ci).fill = yellow if mine else grey
            ws.cell(r, ci).alignment = Alignment(wrap_text=True, vertical="top")
        ws.column_dimensions[letter].width = {"title": 45, "url": 38, "body_excerpt": 80, "notes": 40,
                                              "labels": 22, "fix_pr_urls": 30}.get(name, 16)
        if name in ann:
            li = ann.index(name) + 1
            ll = wb["lists"].cell(1, li).column_letter
            dv = DataValidation(type="list", formula1=f"=lists!${ll}$2:${ll}${len(CODEBOOK[name]) + 1}",
                                allow_blank=True, showErrorMessage=True)
            ws.add_data_validation(dv)
            dv.add(f"{letter}2:{letter}{n + 1}")
    for r in range(2, n + 2):
        ws.row_dimensions[r].height = 110
    ws.freeze_panes = "C2"
    rs = wb["README"]
    rs.column_dimensions["A"].width = 130
    for row in rs.iter_rows(min_row=2):
        row[0].alignment = Alignment(wrap_text=True)
        if str(row[0].value or "").startswith("#"):
            row[0].font = Font(bold=True)
    cb = wb["codebook"]
    for col, wdt in zip("ABCD", [16, 50, 22, 90]):
        cb.column_dimensions[col].width = wdt
    for row in cb.iter_rows():
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical="top")
    wb["lists"].sheet_state = "hidden"
    wb.active = 1
    wb.save(xlsx)
    print(f"wrote {xlsx} ({n} issues), {PKG}/README.md, {OUT}/annotation_key.csv")
    print(key.group.value_counts().to_dict())


if __name__ == "__main__":
    main()
