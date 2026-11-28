"""Export non-bot bug issues of the case repositories as self-contained JSONL for the LLM pipeline.

  <llm_dir>/inputs_all.jsonl       one record per issue, same schema as the Qiskit inputs
  <llm_dir>/input_counts.json      issues per window and the exclusions applied

Windows, anchored on each repository's rust_start: pre_rust (window_years before), early_rust
(window_years after), rust_heavy (window_years from mature_start). Issues labelled only with an
old-line label (pydantic: "bug V1") are bugs in the pure-Python line, so they are removed from the
two post-migration windows and counted. Issues in the pre_rust window carrying a new-line label
(pydantic: "bug V2", pre-release reports against the Rust core) are also removed by default, so the
baseline is pure Python; pass --include-prerelease-v2 to keep them. Both counts are recorded.

Each record also carries bug_sources (label, fix_pr, keyword), so results can be re-cut per bug definition.
input_counts.json also reports counts per definition and for the sensitivity cutoffs in the config.

Usage:  python case2_cryptography/scripts/prepare_llm_inputs.py [--config PATH]
"""
import argparse
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
BODY_CHARS = 4000
N_COMMENTS = 6
COMMENT_CHARS = 700
POST = ("early_rust", "rust_heavy")


def periods_of(ts, cut, years, mature):
    off = pd.DateOffset(years=years)
    p = []
    if cut - off <= ts < cut:
        p.append("pre_rust")
    if cut <= ts < cut + off:
        p.append("early_rust")
    if mature <= ts < mature + off:
        p.append("rust_heavy")
    return p


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default=str(ROOT / "case_config.json"))
    ap.add_argument("--include-prerelease-v2", action="store_true",
                    help="keep pre_rust issues that carry a new-line label such as bug V2")
    args = ap.parse_args()
    cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))
    data, llm = ROOT / cfg["out_dir"], ROOT / cfg["llm_dir"]
    llm.mkdir(parents=True, exist_ok=True)
    mature = pd.Timestamp(cfg["mature_start"])

    items = pd.read_csv(data / "items.csv", encoding="utf-8-sig", parse_dates=["created_at"])
    cross = pd.read_csv(data / "cross_repo_prs.csv", encoding="utf-8-sig", parse_dates=["created_at"])
    prs = pd.concat([items[items.type == "pr"], cross] if len(cross) else [items[items.type == "pr"]]).set_index("item_id")
    bugs = items[(items.type == "issue") & (items.is_bug == True) & (items.author_is_bot != True)].copy()

    flags = pd.read_csv(data / "bug_definition_flags.csv", encoding="utf-8-sig")
    sources = {r.item_id: [n for n, v in (("label", r.by_label), ("fix_pr", r.by_fix_pr), ("keyword", r.by_keyword))
                           if v == True] for r in flags.itertuples()}
    counts = {}
    keep = []
    for repo, g in bugs.groupby("repo"):
        rc = cfg["repos"][repo]
        cut = pd.Timestamp(rc["rust_start"])
        old = set(rc.get("old_line_only_labels", []))
        new = set(rc["bug_labels"]) - old if old else set()  # only repos with parallel release lines
        g = g.copy()
        sens = {}
        for name, when in cfg.get("sensitivity_cutoffs", {}).items():
            ts, off = pd.Timestamp(when), pd.DateOffset(years=cfg["window_years"])
            sens[name] = {"cutoff": when, "before": int(((g.created_at >= ts - off) & (g.created_at < ts)).sum()),
                          "after": int(((g.created_at >= ts) & (g.created_at < ts + off)).sum())}
        g["periods"] = g.created_at.map(lambda t: periods_of(t, cut, cfg["window_years"], mature))
        g = g[g.periods.map(len) > 0]
        labs = g.bug_labels.fillna("").map(lambda s: set(s.split(";")) - {""})
        old_only = labs.map(lambda s: bool(s) and s <= old)
        excl = {p: int((old_only & g.periods.map(lambda l: p in l)).sum()) for p in POST}
        new_line = labs.map(lambda s: bool(s & new))
        n_prerelease = int((new_line & g.periods.map(lambda l: "pre_rust" in l)).sum())
        drop_pre = not args.include_prerelease_v2
        g["periods"] = [[p for p in l if not (o and p in POST) and not (drop_pre and nl and p == "pre_rust")]
                        for l, o, nl in zip(g.periods, old_only, new_line)]
        dropped = int((g.periods.map(len) == 0).sum())
        g = g[g.periods.map(len) > 0]
        n = {p: int(g.periods.map(lambda l: p in l).sum()) for p in ("pre_rust",) + POST}
        counts[repo] = {"issues_per_window": n, "unique_issues": int(len(g)),
                        "excluded_old_line_only": excl, "issues_removed_entirely": dropped,
                        "pre_rust_with_new_line_label": n_prerelease,
                        "pre_rust_new_line_excluded": 0 if args.include_prerelease_v2 else n_prerelease,
                        "include_prerelease_v2": bool(args.include_prerelease_v2),
                        "sensitivity_cutoffs": sens,
                        "per_definition": {p: {s: int(g[g.periods.map(lambda l: p in l)].item_id.map(
                            lambda i: s in sources.get(i, [])).sum()) for s in ("label", "fix_pr", "keyword")}
                            for p in ("pre_rust",) + POST}}
        keep.append(g)
    bugs = pd.concat(keep) if keep else bugs.assign(periods=[])

    com = pd.read_csv(data / "comments.csv", encoding="utf-8-sig",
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

    n_all = 0
    with open(llm / "inputs_all.jsonl", "w", encoding="utf-8") as fa:
        for _, r in bugs.iterrows():
            cs = by_item.get(r.item_id)
            rec = dict(
                item_id=r.item_id, repo=r.repo, created=r.created_at.strftime("%Y-%m-%d"), periods=r.periods,
                title=r.title, state=r.state, state_reason=r.state_reason if isinstance(r.state_reason, str) else "",
                labels=r.labels if isinstance(r.labels, str) else "",
                body=str(r.body if isinstance(r.body, str) else "")[:BODY_CHARS],
                comments=[] if cs is None else [
                    dict(author_role=c.author_association, body=str(c.body)[:COMMENT_CHARS]) for c in cs.itertuples()],
                fix_prs=fix_info(r), bug_sources=sources.get(r.item_id, []),
            )
            fa.write(json.dumps(rec, ensure_ascii=False) + "\n")
            n_all += 1
    (llm / "input_counts.json").write_text(json.dumps(counts, indent=1), encoding="utf-8")
    print(f"inputs_all.jsonl: {n_all} issues")
    print(json.dumps(counts, indent=1))


if __name__ == "__main__":
    main()
