"""Score model labels against the adjudicated 4-class gold set (annotation_package_100/adjudication/gold_100.csv).
  python score_gold.py   (needs pandas)
Reports agreement and Cohen's kappa on all 100 issues and on the 81 issues not used as few-shot examples
(fewshot_ids.json). 7-class model outputs are mapped to the 4-class codebook first."""
import json
import os
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
CAT7 = {"wrong_behavior": "functional", "crash": "functional", "memory": "memory", "environment": "build_dependency",
        "documentation": "other", "not_a_bug": "other", "performance": "other"}
RUNS = {
    "v1 (4-class, original)": "llm_pipeline/labels_sample100_qwen3.5-9b.csv",
    "v3 (7-class)": "llm_pipeline/experiments/labels_v3_base.csv",
    "v4 rules + thinking (7-class)": "llm_pipeline/experiments/labels_v4_rules_think.csv",
    "v5 rules (4-class)": "llm_pipeline/experiments/v5/labels_v5_rules4.csv",
    "v5 rules + thinking": "llm_pipeline/experiments/v5/labels_v5_rules4_think.csv",
    "v5 few-shot": "llm_pipeline/experiments/v5/labels_v5_fewshot.csv",
    "v5 few-shot + thinking": "llm_pipeline/experiments/v5/labels_v5_fewshot_think.csv",
}


def kappa(a, b):
    a, b = a.astype(str), b.astype(str)
    po = (a == b).mean()
    pe = sum((a == k).mean() * (b == k).mean() for k in set(a) | set(b))
    return round(po, 3), round((po - pe) / (1 - pe), 3) if pe < 1 else float("nan")


g = pd.read_csv(os.path.join(ROOT, "annotation_package_100/adjudication/gold_100.csv"), index_col=0)
fewshot = set(json.load(open(os.path.join(HERE, "fewshot_ids.json"))))
rows = []
for name, path in RUNS.items():
    p = os.path.join(ROOT, path)
    if not os.path.exists(p):
        continue
    l = pd.read_csv(p, encoding="utf-8-sig").set_index("item_id")
    cat = l.category.map(lambda c: CAT7.get(c, c))
    for subset, idx in [("all 100", g.index), ("81 held out", [i for i in g.index if i not in fewshot])]:
        r = {"model": name, "subset": subset, "errors": int((l.status.reindex(idx) != "ok").sum())}
        r["rr_agree"], r["rr_kappa"] = kappa(g.G_rr.reindex(idx), l.rust_relation.reindex(idx))
        r["cat_agree"], r["cat_kappa"] = kappa(g.G_cat.reindex(idx), cat.reindex(idx))
        ri = lambda s: s.isin(["rust", "mixed"])
        r["rust_inv_agree"], r["rust_inv_kappa"] = kappa(ri(g.G_rr.reindex(idx)), ri(l.rust_relation.reindex(idx)))
        rows.append(r)
out = pd.DataFrame(rows)
out.to_csv(os.path.join(HERE, "scores_vs_gold.csv"), index=False)
pd.set_option("display.width", 200)
print(out.to_string(index=False))
