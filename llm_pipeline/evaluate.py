"""Compare LLM labels with the hand annotations on the 100-issue sample.

  python evaluate.py --llm labels_sample100_<model>.csv --human annotation_sheet_100_checked.xlsx

Prints and saves (evaluation_<model>.csv) percent agreement and Cohen's kappa per label for:
each annotator vs the LLM, annotator vs annotator, and the LLM vs the annotators' consensus
(rows where both annotators agree). Also writes confusion matrices to evaluation_<model>_confusion.txt.
Needs pandas and openpyxl.
"""
import argparse
import os
import pandas as pd

DIMS = ["rust_relation", "category"]


def kappa(a, b):
    m = a.notna() & b.notna() & (a.astype(str) != "") & (b.astype(str) != "")
    a, b = a[m].astype(str), b[m].astype(str)
    if len(a) == 0:
        return float("nan"), float("nan"), 0
    po = (a == b).mean()
    pe = sum((a == l).mean() * (b == l).mean() for l in set(a) | set(b))
    return po, (po - pe) / (1 - pe) if pe < 1 else float("nan"), len(a)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--llm", required=True)
    ap.add_argument("--human", nargs="+", required=True, help="returned annotation_sheet_<name>.xlsx files")
    args = ap.parse_args()
    llm = pd.read_csv(args.llm, encoding="utf-8-sig").set_index("item_id")
    humans = {}
    for p in args.human:
        name = os.path.splitext(os.path.basename(p))[0].replace("annotation_sheet_100_", "").replace("annotation_sheet_", "")
        h = pd.read_excel(p, sheet_name="annotate").set_index("issue")
        humans[name] = h
        print(f"{name}: {len(h)} rows, filled: " + ", ".join(f"{d} {h[d].notna().sum()}" for d in DIMS))
    ids = sorted(set(llm.index).intersection(*[set(h.index) for h in humans.values()]))
    rows, conf = [], []
    names = list(humans)
    pairs = [(n, "LLM") for n in names] + [(names[i], names[j]) for i in range(len(names)) for j in range(i + 1, len(names))]
    get = lambda n, d: (llm[d] if n == "LLM" else humans[n][d]).reindex(ids)
    for d in DIMS:
        for a, b in pairs:
            po, k, n = kappa(get(a, d), get(b, d))
            rows.append(dict(label=d, pair=f"{a} vs {b}", n=n, agreement=round(po, 3), kappa=round(k, 3)))
        if len(names) >= 2:
            hs = pd.concat([get(n, d) for n in names], axis=1)
            both = hs.notna().all(axis=1) & (hs.nunique(axis=1) == 1)
            cons = hs.iloc[:, 0].where(both)
            po, k, n = kappa(cons, get("LLM", d))
            rows.append(dict(label=d, pair="consensus vs LLM", n=n, agreement=round(po, 3), kappa=round(k, 3)))
            conf.append(f"== {d}: consensus (rows) vs LLM (columns)\n" +
                        pd.crosstab(cons.dropna(), get("LLM", d).reindex(cons.dropna().index)).to_string())
    res = pd.DataFrame(rows)
    model = str(llm["model"].iloc[0]).replace(":", "_").replace("/", "_")
    res.to_csv(f"evaluation_{model}.csv", index=False)
    open(f"evaluation_{model}_confusion.txt", "w", encoding="utf-8").write("\n\n".join(conf))
    print(res.to_string(index=False))
    print("\nRule of thumb: kappa >= 0.6 substantial, >= 0.8 almost perfect. Compare LLM-vs-human with human-vs-human.")


if __name__ == "__main__":
    main()
