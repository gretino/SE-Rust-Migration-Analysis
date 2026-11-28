"""Recover Qiskit issue comments lost to GitHub's 30,000-item listing cap and build corrected LLM inputs.

The original listing stopped at 2023-10-10. This fetches later comments with since= windows, caches the pages in
data_fix_comments/raw/, and writes new files only:
  data_fix_comments/qiskit_issue_comments_tail.csv
  llm_pipeline/inputs_all_fixedcomments.jsonl
  llm_pipeline/inputs_sample100_fixedcomments.jsonl
  data_fix_comments/fix_report.json
Only the `comments` field of Qiskit records changes. Cirq records are copied as they are.

Usage (from the project root):  GITHUB_TOKEN=... python data_fix_comments/fix_comments.py [--build-only]
"""
import argparse
import csv
import json
import os
import sys
import urllib.parse
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
HERE = ROOT / "data_fix_comments"
RAW = HERE / "raw"
sys.path.insert(0, str(ROOT / "case2_pydantic" / "scripts"))
from collect import GitHub, REST_PAGE_CAP, REST_URL, load_json, save_json  # noqa: E402

CUTOFF = "2026-10-23T23:59:59Z"
START = "2023-10-10T10:13:30Z"  # newest Qiskit issue comment in data/processed/comments.csv
PATH = "/repos/Qiskit/qiskit/issues/comments"
BOTS = {"qiskit-bot", "mergify", "dependabot", "github-actions", "codecov", "coveralls", "claassistant",
        "pre-commit-ci", "renovate"}
N_COMMENTS, COMMENT_CHARS = 6, 700
FIELDS = ["item_id", "repo", "comment_id", "kind", "author_login", "author_association", "author_is_bot",
          "created_at", "review_state", "path", "body"]


def is_bot(kind, login):
    if not login:
        return False
    l = login.lower()
    return kind == "Bot" or l.endswith("[bot]") or l.replace("[bot]", "") in BOTS


def fetch(gh):
    state_file = RAW / "_state.json"
    state = load_json(state_file, {"page": 0, "since": START, "next_url": None, "round_pages": 0, "done": False})
    while not state["done"]:
        start = state["next_url"] or (f"{REST_URL}{PATH}?" + urllib.parse.urlencode(
            {"per_page": 100, "sort": "created", "direction": "asc", "since": state["since"]}))
        last = state["since"]
        for data, next_url in gh.rest_pages(start):
            state["page"] += 1
            state["round_pages"] += 1
            save_json(RAW / f"page_{state['page']:05d}.json", data)
            state["next_url"] = next_url
            save_json(state_file, state)
            last = data[-1]["created_at"] if data else last
            print(f"page {state['page']} (up to {last})", flush=True)
        if state["round_pages"] < REST_PAGE_CAP:
            state["done"] = True
        elif last <= state["since"]:
            raise RuntimeError(f"no progress past {last}")
        else:
            state.update(since=last, next_url=None, round_pages=0)
        save_json(state_file, state)


def tail_rows():
    rows, seen = [], set()
    for f in sorted(RAW.glob("page_*.json")):
        for c in load_json(f):
            if c["id"] in seen or c["created_at"] > CUTOFF:
                continue
            seen.add(c["id"])
            u = c.get("user") or {}
            rows.append({"item_id": "qiskit#" + c["issue_url"].rstrip("/").rsplit("/", 1)[-1], "repo": "Qiskit/qiskit",
                         "comment_id": c["id"], "kind": "issue_comment", "author_login": u.get("login", "ghost"),
                         "author_association": c.get("author_association", ""),
                         "author_is_bot": is_bot(u.get("type"), u.get("login")), "created_at": c["created_at"],
                         "review_state": "", "path": "", "body": c.get("body") or ""})
    return rows


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--build-only", action="store_true")
    args = ap.parse_args()
    if not args.build_only:
        fetch(GitHub(os.environ["GITHUB_TOKEN"].strip()))

    rows = tail_rows()
    with open(HERE / "qiskit_issue_comments_tail.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, quoting=csv.QUOTE_NONNUMERIC)
        w.writeheader()
        w.writerows(rows)

    use = ["item_id", "repo", "comment_id", "kind", "author_association", "author_is_bot", "created_at", "body"]
    old = pd.read_csv(ROOT / "data/processed/comments.csv", encoding="utf-8-sig", usecols=use)
    old = old[(old.repo == "Qiskit/qiskit") & (old.kind == "issue_comment")]
    new = pd.read_csv(HERE / "qiskit_issue_comments_tail.csv", encoding="utf-8-sig", usecols=use)
    n_old = len(old)
    merged = pd.concat([old, new[~new.comment_id.isin(set(old.comment_id))]], ignore_index=True)
    got = merged.groupby("item_id").size()
    items = pd.read_csv(ROOT / "data/processed/items.csv", encoding="utf-8-sig", usecols=["item_id", "repo", "comments_count"])
    q = items[items.repo == "Qiskit/qiskit"].set_index("item_id").comments_count
    old_got = old.groupby("item_id").size()

    humans = merged[merged.author_is_bot != True].sort_values("created_at", kind="stable").groupby("item_id").head(N_COMMENTS)
    by_item = {k: [dict(author_role=c.author_association, body=str(c.body)[:COMMENT_CHARS]) for c in g.itertuples()]
               for k, g in humans.groupby("item_id")}

    report = {"qiskit_comments_original": int(n_old), "qiskit_comments_after_fix": int(len(merged)),
              "qiskit_expected_from_item_totals": int(q.sum()),
              "qiskit_shortfall": int((q - got.reindex(q.index).fillna(0)).clip(lower=0).sum()), "files": {}}
    for src, dst in (("inputs_all.jsonl", "inputs_all_fixedcomments.jsonl"),
                     ("inputs_sample100.jsonl", "inputs_sample100_fixedcomments.jsonl")):
        changed = unexpected = n = 0
        per = {}
        with open(ROOT / "llm_pipeline" / src, encoding="utf-8") as fi, \
             open(ROOT / "llm_pipeline" / dst, "w", encoding="utf-8") as fo:
            for line in fi:
                r = json.loads(line)
                n += 1
                if r["repo"] == "Qiskit/qiskit":
                    was_complete = old_got.get(r["item_id"], 0) >= q.get(r["item_id"], 0)
                    fixed = by_item.get(r["item_id"], [])
                    if fixed != r["comments"]:
                        changed += 1
                        unexpected += bool(was_complete)
                        if not was_complete:
                            r["comments"] = fixed
                    for p in r["periods"]:
                        s = per.setdefault(p, {"issues": 0, "with_comments": 0, "github_has_comments_input_none": 0})
                        s["issues"] += 1
                        s["with_comments"] += bool(r["comments"])
                        s["github_has_comments_input_none"] += bool(q.get(r["item_id"], 0) > 0 and not r["comments"])
                fo.write(json.dumps(r, ensure_ascii=False) + "\n")
        report["files"][dst] = {"records": n, "qiskit_records_changed": changed,
                                "changed_but_previously_complete_kept_original": unexpected, "qiskit_per_window": per}
    (HERE / "fix_report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
