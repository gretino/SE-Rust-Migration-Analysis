"""Score each labels_<variant>.csv here against the first annotator's 7-class annotations.
  python score.py [annotation_sheet.xlsx]   (needs pandas + openpyxl)
The sheet path can also be set with ANNOTATION_SHEET. Annotation files are not in the repository.
Reports agreement and Cohen's kappa on all 100 issues and on round 2 only (the 55 issues not used as few-shot examples)."""
import glob
import json
import os
import sys
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
SHEET = (sys.argv[1] if len(sys.argv) > 1 else
         os.environ.get("ANNOTATION_SHEET", os.path.join(HERE, "..", "..", "annotations_annotator_A.xlsx")))


def kappa(a, b):
    po = (a == b).mean()
    pe = sum((a == k).mean() * (b == k).mean() for k in set(a) | set(b))
    return round(po, 3), round((po - pe) / (1 - pe), 3) if pe < 1 else float("nan")


h = pd.read_excel(SHEET, sheet_name="Annotations").set_index("issue")
fewshot = set(json.load(open(os.path.join(HERE, "fewshot_ids.json"))))
rows = []
for f in sorted(glob.glob(os.path.join(HERE, "labels_*.csv"))):
    name = os.path.basename(f)[7:-4]
    l = pd.read_csv(f).set_index("item_id")
    d = h[["rust_relation", "category", "round"]].join(l[["rust_relation", "category", "status"]], rsuffix="_llm")
    for subset, x in [("all 100", d), ("round 2 (held out)", d[d["round"] == 2]),
                      ("all minus few-shot examples", d[~d.index.isin(fewshot)])]:
        r = {"variant": name, "subset": subset, "n": len(x), "errors": int((x.status != "ok").sum())}
        for c in ["rust_relation", "category"]:
            r[c + "_agree"], r[c + "_kappa"] = kappa(x[c].astype(str), x[c + "_llm"].astype(str))
        rows.append(r)
    for c in ["category", "rust_relation"]:
        ct = pd.crosstab(d[c], d[c + "_llm"], rownames=["annotator_A"], colnames=[name])
        ct.to_csv(os.path.join(HERE, f"confusion_{c}_{name}.csv"))
out = pd.DataFrame(rows)
out.to_csv(os.path.join(HERE, "scores.csv"), index=False)
pd.set_option("display.width", 200)
print(out.to_string(index=False))
