"""Overwrite the model's labels for the 100 hand-annotated issues with the annotators' agreed (gold) labels.
  python apply_gold.py [--labels labels_all_v5_fewshot_think.csv] [--out labels_all_v5_final.csv]
Adds a column `label_source` = gold | model. Needs pandas."""
import argparse
import os
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
ap = argparse.ArgumentParser()
ap.add_argument("--labels", default=os.path.join(HERE, "labels_all_v5_fewshot_think.csv"))
ap.add_argument("--out", default=os.path.join(HERE, "labels_all_v5_final.csv"))
a = ap.parse_args()
l = pd.read_csv(a.labels).set_index("item_id")
g = pd.read_csv(os.path.join(ROOT, "annotation_package_100/adjudication/gold_100.csv"), index_col=0)
l["label_source"] = "model"
ids = [i for i in g.index if i in l.index]
changed = ((l.loc[ids, "rust_relation"] != g.loc[ids, "G_rr"]) | (l.loc[ids, "category"] != g.loc[ids, "G_cat"])).sum()
l.loc[ids, "rust_relation"] = g.loc[ids, "G_rr"]
l.loc[ids, "category"] = g.loc[ids, "G_cat"]
l.loc[ids, "status"] = "ok"
l.loc[ids, "reason"] = "gold label (annotator agreement)"
l.loc[ids, "label_source"] = "gold"
l.reset_index().to_csv(a.out, index=False)
print(f"{len(ids)} issues set to gold labels ({changed} differed from the model); wrote {a.out}")
