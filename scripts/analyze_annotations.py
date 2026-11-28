"""Join the returned annotations with the hidden period key and compare label distributions.
Input: the round-1 verification workbook (path in ROUND1_SHEET), analysis/annotation_key.csv
       Its first annotator's columns are '<ANNOTATOR_A_PREFIX> language' and '<ANNOTATOR_A_PREFIX> bug type'.
Output: analysis/annotation_by_period.csv, analysis/annotation_tests.csv
Usage:  python scripts/analyze_annotations.py
"""
import math
import os
import pandas as pd

SRC = os.environ.get("ROUND1_SHEET", "annotated/round1_verification.xlsx")
A = os.environ.get("ANNOTATOR_A_PREFIX", "Annotator A")
GROUPS = ["pre_rust", "early_rust", "rust_heavy"]
LABEL_SETS = {"AnnotatorA": (f"{A} language", f"{A} bug type"),
              "Verified": ("Proposed language", "Proposed bug type")}


def fisher(a, b, c, d):
    """Two-sided Fisher exact test for [[a, b], [c, d]]."""
    n, r1, c1 = a + b + c + d, a + b, a + c
    p = lambda x: math.comb(r1, x) * math.comb(n - r1, c1 - x) / math.comb(n, c1)
    p0 = p(a)
    return sum(p(x) for x in range(max(0, c1 - (n - r1)), min(r1, c1) + 1) if p(x) <= p0 + 1e-12)


def main():
    v = pd.read_excel(SRC, sheet_name="Verification")
    key = pd.read_csv("analysis/annotation_key.csv", encoding="utf-8-sig")
    v = v.merge(key[["annotation_id", "item_id", "group"]], left_on="ID", right_on="annotation_id")
    assert len(v) == 45 and (v.Issue == v.item_id).all()
    tables, tests = [], []
    for name, (lang, btype) in LABEL_SETS.items():
        for dim, col in [("language", lang), ("bug_type", btype)]:
            t = pd.crosstab(v[col], v.group).reindex(columns=GROUPS, fill_value=0)
            t.insert(0, "dimension", dim); t.insert(0, "labels", name)
            tables.append(t.rename_axis("label").reset_index())
        flags = {"rust_involved (rust or mixed)": v[lang].isin(["rust", "mixed"])}
        for b in ["crash", "wrong_behavior", "not_a_bug"]:
            flags[b] = v[btype] == b
        for fname, f in flags.items():
            c = int(f[v.group == "pre_rust"].sum())
            for g in ["early_rust", "rust_heavy"]:
                a = int(f[v.group == g].sum())
                tests.append(dict(labels=name, measure=fname, comparison=f"pre_rust vs {g}",
                                  pre_rust=f"{c}/15", other=f"{a}/15", fisher_p=round(fisher(a, 15 - a, c, 15 - c), 4)))
    pd.concat(tables).to_csv("analysis/annotation_by_period.csv", index=False)
    pd.DataFrame(tests).to_csv("analysis/annotation_tests.csv", index=False)
    print(pd.concat(tables).to_string()); print(pd.DataFrame(tests).to_string())


if __name__ == "__main__":
    main()
