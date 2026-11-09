"""Export the issues for the LLM pipeline as self-contained JSONL files, so the machine running the
model needs only llm_pipeline/ (no dataset, no pandas).

  llm_pipeline/inputs_sample100.jsonl  the 100 hand-annotated Qiskit issues (for validation)
  llm_pipeline/inputs_all.jsonl        every non-bot bug issue in the three windows, Qiskit and Cirq
Usage:  python scripts/prepare_llm_inputs.py
"""
import json
import pandas as pd

from config import DATA, OUT, RUST_HEAVY_START, window

BODY_CHARS = 4000
N_COMMENTS = 6
COMMENT_CHARS = 700


def periods_of(ts):
    start, cut, end = window()
    hs, he = RUST_HEAVY_START, RUST_HEAVY_START + (cut - start)
    p = []
    if start <= ts < cut:
        p.append("pre_rust")
    if cut <= ts < end:
        p.append("early_rust")
    if hs <= ts < he:
        p.append("rust_heavy")
    return p


def main():
    items = pd.read_csv(f"{DATA}/items.csv", encoding="utf-8-sig", parse_dates=["created_at"])
    prs = items[items.type == "pr"].set_index("item_id")
    bugs = items[(items.type == "issue") & (items.is_bug == True) & (items.author_is_bot != True)].copy()
    bugs["periods"] = bugs.created_at.map(periods_of)
    bugs = bugs[bugs.periods.map(len) > 0]
    com = pd.read_csv(f"{DATA}/comments.csv", encoding="utf-8-sig",
                      usecols=["item_id", "kind", "author_login", "author_association", "author_is_bot", "created_at", "body"])
    com = com[(com.kind == "issue_comment") & (com.author_is_bot != True) & com.item_id.isin(bugs.item_id)]
    com = com.sort_values("created_at").groupby("item_id").head(N_COMMENTS)
    by_item = {k: g for k, g in com.groupby("item_id")}

    def fix_info(row):
        ids = [x for x in str(row.linked_items).split(";") if x and x in prs.index
               and row.item_id in str(prs.loc[x, "linked_items"]).split(";")]
        out = []
        for i in ids:
            p = prs.loc[i]
            out.append(dict(pr=i, title=p.title, merged=bool(p.merged == True),
                            rust_files=int(p.pr_files_rs or 0), python_files=int(p.pr_files_py or 0),
                            other_files=int(p.pr_files_other or 0), touches_rust=bool(p.pr_touches_rust == True)))
        return out

    sample_ids = set(pd.read_csv(f"{OUT}/annotation_key_100.csv", encoding="utf-8-sig").item_id)
    n_all = n_s = 0
    with open("llm_pipeline/inputs_all.jsonl", "w", encoding="utf-8") as fa, \
         open("llm_pipeline/inputs_sample100.jsonl", "w", encoding="utf-8") as fs:
        for _, r in bugs.iterrows():
            cs = by_item.get(r.item_id)
            rec = dict(
                item_id=r.item_id, repo=r.repo, created=r.created_at.strftime("%Y-%m-%d"), periods=r.periods,
                title=r.title, state=r.state, state_reason=r.state_reason if isinstance(r.state_reason, str) else "",
                labels=r.labels if isinstance(r.labels, str) else "",
                body=str(r.body if isinstance(r.body, str) else "")[:BODY_CHARS],
                comments=[] if cs is None else [
                    dict(author_role=c.author_association, body=str(c.body)[:COMMENT_CHARS]) for c in cs.itertuples()],
                fix_prs=fix_info(r),
            )
            line = json.dumps(rec, ensure_ascii=False) + "\n"
            fa.write(line); n_all += 1
            if r.item_id in sample_ids:
                fs.write(line); n_s += 1
    print(f"inputs_all.jsonl: {n_all} issues; inputs_sample100.jsonl: {n_s} issues")
    print(bugs.groupby("repo").periods.apply(lambda s: pd.Series([p for l in s for p in l]).value_counts().to_dict()))


if __name__ == "__main__":
    main()
