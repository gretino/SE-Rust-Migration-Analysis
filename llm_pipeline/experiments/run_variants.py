"""Run prompt variants over an input file against one OpenAI-compatible server, with concurrent requests.
  python run_variants.py --base-url http://127.0.0.1:PORT/v1 --model NAME --input ../inputs_sample100.jsonl \
      --variant v4_rules:prompt_v4_rules.txt:nothink ... --workers 16
Each variant writes labels_<variant>.jsonl / .csv here. Thinking variants send enable_thinking=true and no JSON mode;
the reply after </think> is parsed."""
import argparse, json, sys, time, urllib.request, concurrent.futures as cf, csv, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import llm_annotate as m

def call(base, model, system, user, think, timeout=900):
    payload = {"model": model, "temperature": 0.6 if think else 0, "top_p": 0.95 if think else 1, "seed": 42,
               "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
               "chat_template_kwargs": {"enable_thinking": think},
               "max_tokens": 8000 if think else 400}
    if not think:
        payload["response_format"] = {"type": "json_object"}
    req = urllib.request.Request(base.rstrip('/') + '/chat/completions', data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        d = json.load(r)
    return d["choices"][0]["message"]["content"] or "", d.get("usage", {})

def one(args, name, system, think, rec):
    user = m.build_user_prompt(rec)
    raw, err, res, usage = "", "", None, {}
    for _ in range(3):
        try:
            raw, usage = call(args.base_url, args.model, system, user, think)
            txt = raw.split("</think>")[-1]
            res = m.parse(txt)
            break
        except Exception as e:
            err = f"{type(e).__name__}: {e}"
    row = {"item_id": rec["item_id"], "repo": rec["repo"], "periods": rec["periods"], "variant": name}
    if res:
        if rec["repo"] != "Qiskit/qiskit":
            res["rust_relation"] = "python"
        row.update(res, status="ok", completion_tokens=usage.get("completion_tokens"))
    else:
        row.update(status="error", error=err, raw=raw[-1500:])
    return row

ap = argparse.ArgumentParser()
ap.add_argument("--base-url", required=True); ap.add_argument("--model", required=True)
ap.add_argument("--input", required=True); ap.add_argument("--variant", action="append", required=True)
ap.add_argument("--workers", type=int, default=16)
ap.add_argument("--scheme", choices=["4", "7"], default="7", help="category labels: 4-class codebook or the old 7 classes")
args = ap.parse_args()
if args.scheme == "4":
    m.LABELS["category"] = ["functional", "memory", "build_dependency", "other"]
recs = [json.loads(l) for l in open(args.input, encoding="utf-8")]
for v in args.variant:
    name, pfile, mode = v.split(":")
    system = open(pfile, encoding="utf-8").read(); think = mode == "think"
    t0 = time.time()
    with cf.ThreadPoolExecutor(args.workers) as ex:
        rows = list(ex.map(lambda r: one(args, name, system, think, r), recs))
    with open(f"labels_{name}.jsonl", "w", encoding="utf-8") as f:
        for r in rows: f.write(json.dumps(r, ensure_ascii=False) + "\n")
    with open(f"labels_{name}.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["item_id", "repo", "periods", "variant", "status", "rust_relation", "category", "reason", "error"], extrasaction="ignore")
        w.writeheader(); [w.writerow({**r, "periods": ";".join(r["periods"])}) for r in rows]
    nerr = sum(r["status"] != "ok" for r in rows)
    toks = [r.get("completion_tokens") or 0 for r in rows]
    print(f"{name}: {len(rows)} rows, {nerr} errors, {time.time()-t0:.0f}s, mean completion tokens {sum(toks)/len(toks):.0f}", flush=True)
