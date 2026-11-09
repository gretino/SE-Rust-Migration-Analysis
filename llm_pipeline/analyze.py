"""Bug landscape by period from the machine labels on all issues.

  python analyze.py --llm labels_all_<model>.csv

Writes landscape_<model>.csv: for each repo, period and label value, the count and share of issues,
and prints Qiskit-vs-Cirq tables. An issue opened between 2024-02-15 and 2024-02-28 counts in both
early_rust and rust_heavy (the windows overlap by two weeks). Needs pandas.
"""
import argparse
import pandas as pd

DIMS = ["rust_relation", "category"]
ORDER = ["pre_rust", "early_rust", "rust_heavy"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--llm", required=True)
    args = ap.parse_args()
    df = pd.read_csv(args.llm, encoding="utf-8-sig")
    df = df[df.status == "ok"].copy()
    df["period"] = df.periods.str.split(";")
    df = df.explode("period")
    rows = []
    for d in DIMS:
        t = df.groupby(["repo", "period", d]).size().rename("count").reset_index()
        tot = df.groupby(["repo", "period"]).size().rename("total")
        t = t.join(tot, on=["repo", "period"])
        t["share_pct"] = (100 * t["count"] / t.total).round(1)
        t.insert(0, "label", d)
        rows.append(t.rename(columns={d: "value"}))
    out = pd.concat(rows)
    model = str(df["model"].iloc[0]).replace(":", "_").replace("/", "_")
    out.to_csv(f"landscape_{model}.csv", index=False)
    pd.set_option("display.width", 200)
    for d in DIMS:
        for repo in sorted(df.repo.unique()):
            if d == "rust_relation" and repo != "Qiskit/qiskit":
                continue
            s = out[(out.label == d) & (out.repo == repo)]
            print(f"\n== {repo} | {d}: count (share %)")
            c = s.pivot(index="value", columns="period", values="count").reindex(columns=ORDER).fillna(0).astype(int)
            p = s.pivot(index="value", columns="period", values="share_pct").reindex(columns=ORDER).fillna(0)
            print((c.astype(str) + " (" + p.astype(str) + "%)").to_string())


if __name__ == "__main__":
    main()
