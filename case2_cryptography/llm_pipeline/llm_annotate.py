"""Annotate bug issues with a local LLM. Standard library only (Python 3.8+).

Works with Ollama (default) or any OpenAI-compatible server (LM Studio, llama.cpp server, vLLM).
Results are appended to a JSONL file as they arrive, so an interrupted run resumes where it stopped.

Examples
  python llm_annotate.py --input inputs_sample100.jsonl --model qwen2.5:14b
  python llm_annotate.py --input inputs_all.jsonl --model qwen2.5:14b --output labels_all.jsonl
  python llm_annotate.py --input inputs_sample100.jsonl --api openai --base-url http://localhost:1234/v1 --model my-model
"""
import argparse
import csv
import json
import os
import re
import sys
import time
import urllib.request

LABELS = {
    "rust_relation": ["rust", "python", "mixed", "unclear"],
    "category": ["wrong_behavior", "crash", "performance", "memory", "documentation", "environment", "not_a_bug"],
}

SYSTEM_PROMPT = """You are a software engineering researcher labeling GitHub bug reports from quantum computing libraries.
Qiskit is a Python library that has moved performance-critical code to Rust since 2022 (the Rust code lives in
crates/*.rs and is exposed to Python as qiskit._accelerate; Qiskit also has a C API built on the Rust code).
Cirq is pure Python and has no Rust code.

Read the issue, its comments and the linked fix PRs, then assign exactly one value for each label.

rust_relation - where does the fault live?
- rust: bug is in Rust code (e.g. the fix changes .rs files but not Python source; a Rust panic / PanicException).
- python: bug is in Python code (or docs/config) and no Rust is involved. Always use python for Cirq.
- mixed: bug involves both Rust and Python (the fix changes Rust and Python source, or a Rust-backed object
  misbehaves when used from Python: pickling, copying, type conversion).
- unclear: can't tell (no fix and no evidence).
Changes to tests or release notes do not count as Python source.

category - what kind of problem is it? Pick the one that fits best:
- wrong_behavior: runs but does the wrong thing: incorrect results, invalid transpiler or circuit output,
  logic that contradicts the spec or documentation.
- crash: errors out or crashes: an unhandled exception or traceback, a Rust panic, a segfault, a process failure.
- performance: too slow, poor scaling, or non-optimal output (e.g. more gates than needed).
- memory: memory leak, uncollected references, or excessive RAM use.
- documentation: docstrings, API docs, examples or messages are wrong or missing.
- environment: install, build, compilation, packaging, third-party dependency, operating-system/platform or CI problem.
- not_a_bug: feature request, question, user misunderstanding, intended behavior, or not reproducible.

Answer with a single JSON object and nothing else:
{"rust_relation": "...", "category": "...", "reason": "<one short sentence>"}"""


V6_ZEROSHOT_PROMPT = """You are a software engineering researcher labeling GitHub issues from an open-source
Python cryptography library. It has three code layers: Python code, CFFI bindings and C glue over OpenSSL, and a Rust
core that has taken over parsing and much of the OpenSSL access. The user message states where each layer lives.
Some issues may not be bugs: the issue set was selected by labels, linked fixes and title keywords.

Read the issue, its comments and the linked fix PRs, then assign exactly one value for each label.

rust_relation - where does the defect originate?
- rust: the defect is in the project's Rust code, including Rust code calling OpenSSL, e.g. the fix changes .rs
  files, or there is a Rust panic / PanicException. A fix that also edits Python only for tests or a thin wrapper
  is still rust.
- python: the defect is in the project's own non-Rust code: its Python modules, or its CFFI bindings and C glue,
  and nothing points at Rust.
- mixed: the defect spans the Python-Rust boundary: the fix changes both Rust and Python logic, a Rust-backed
  object misbehaves only through Python (pickling, copying, type conversion, cross-language serialization), or the
  Rust toolchain or Cargo requirement breaks installation of the Python package.
- unclear: no fault in the project's own code is located. Use unclear when there is no merged fix PR and no
  traceback, panic or maintainer comment naming the faulty module; when the report turns out to be intended
  behaviour, a question, not reproducible, or a documentation typo; and when the cause is an upstream defect in
  OpenSSL, LibreSSL, BoringSSL or AWS-LC, another third-party package, the CI platform or the user's environment.
  Do not choose python only because Rust is not mentioned.
Test and release-note changes do not count as source changes.

category - what kind of problem is it? Pick one:
- functional: a feature or logic of the project doesn't work as intended: wrong results, invalid output, an
  unhandled exception or crash on valid input, a broken error path, a feature that ignores its documented options.
- memory: a confirmed memory leak, high memory use, memory corruption or segfault. An unreproduced memory report
  is other.
- build_dependency: build, packaging, installation, platform/CI support or third-party dependency problems,
  including a broken local install, a missing toolchain or an incompatible OpenSSL version.
- other: anything else, in particular: intended or by-design behaviour explained by maintainers, user error or a
  retracted report, unconfirmed or unreproduced symptoms, documentation and typos, feature requests, deprecation
  or policy discussions, and questions.

Answer with a single JSON object and nothing else:
{"rust_relation": "...", "category": "...", "reason": "<one short sentence>"}"""

PROMPTS = {
    "v6_zeroshot": (V6_ZEROSHOT_PROMPT, ["functional", "memory", "build_dependency", "other"]),
    "legacy_7class": (SYSTEM_PROMPT, LABELS["category"]),
}

# Where each migrated project keeps its Rust code; shown to the model in the user message.
RUST_CONTEXT = {
    "pyca/cryptography": "pyca/cryptography keeps Python code in src/cryptography/, CFFI bindings and C glue over OpenSSL "
                         "in src/_cffi_src/, and Rust code in src/rust/ (exposed as cryptography.hazmat.bindings._rust). "
                         "Rust became a build requirement around version 3.4 (2021); version 35.0.0 (2021-09-29) moved "
                         "X.509 parsing to Rust, and versions 40 to 42 moved much OpenSSL access to rust-openssl.",
}


def build_user_prompt(rec):
    context = RUST_CONTEXT.get(rec["repo"])
    parts = ([f"Project context: {context}"] if context else []) + [f"Repository: {rec['repo']}", f"Issue: {rec['item_id']}  (opened {rec['created']})",
             f"Title: {rec['title']}", f"GitHub labels: {rec['labels'] or 'none'}",
             f"State: {rec['state']} {rec['state_reason']}".strip(), "", "Issue body:", rec["body"] or "(empty)"]
    if rec["comments"]:
        parts += ["", "First comments:"]
        for c in rec["comments"]:
            parts.append(f"- [{c['author_role']}] {c['body']}")
    parts += ["", "Linked fix PRs:"]
    if rec["fix_prs"]:
        for p in rec["fix_prs"]:
            parts.append(f"- {p['pr']} \"{p['title']}\" merged={p['merged']} files changed: "
                         f"{p['rust_files']} Rust, {p['python_files']} Python, {p['other_files']} other; "
                         f"touches Rust/Cargo files: {p['touches_rust']}")
    else:
        parts.append("- none linked")
    return "\n".join(parts)


def call_llm(args, system, user):
    if args.api == "ollama":
        url = args.base_url.rstrip("/") + "/api/chat"
        payload = {"model": args.model, "stream": False, "format": "json",
                   "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                   "options": {"temperature": args.temperature, "num_ctx": args.num_ctx, "seed": args.seed}}
    else:
        url = args.base_url.rstrip("/") + "/chat/completions"
        payload = {"model": args.model, "temperature": args.temperature, "seed": args.seed,
                   "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        if args.json_mode:
            payload["response_format"] = {"type": "json_object"}
    headers = {"Content-Type": "application/json"}
    if args.api_key:
        headers["Authorization"] = f"Bearer {args.api_key}"
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers=headers)
    with urllib.request.urlopen(req, timeout=args.timeout) as resp:
        data = json.load(resp)
    return data["message"]["content"] if args.api == "ollama" else data["choices"][0]["message"]["content"]


def parse(text):
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)  # reasoning models
    m = re.search(r"\{.*\}", text, flags=re.S)
    if not m:
        raise ValueError("no JSON object in reply")
    obj = json.loads(m.group(0))
    out = {}
    for k, allowed in LABELS.items():
        v = str(obj.get(k, "")).strip().lower()
        if v not in allowed:
            raise ValueError(f"invalid {k}: {v!r}")
        out[k] = v
    out["reason"] = str(obj.get("reason", ""))[:500]
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", required=True, help="inputs_sample100.jsonl or inputs_all.jsonl")
    ap.add_argument("--output", help="results JSONL (default: labels_<input name>_<model>.jsonl)")
    ap.add_argument("--model", required=True)
    ap.add_argument("--prompt", choices=sorted(PROMPTS), default="v6_zeroshot")
    ap.add_argument("--api", choices=["ollama", "openai"], default="ollama")
    ap.add_argument("--base-url", default=None, help="default http://localhost:11434 (ollama) or http://localhost:1234/v1")
    ap.add_argument("--api-key", default=os.environ.get("LLM_API_KEY", ""))
    ap.add_argument("--temperature", type=float, default=0.0)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--num-ctx", type=int, default=8192, help="Ollama context window")
    ap.add_argument("--json-mode", action="store_true", help="send response_format=json_object (openai api)")
    ap.add_argument("--timeout", type=int, default=600)
    ap.add_argument("--retries", type=int, default=2)
    ap.add_argument("--limit", type=int, default=0, help="only the first N issues (for a quick test)")
    args = ap.parse_args()
    if args.base_url is None:
        args.base_url = "http://localhost:11434" if args.api == "ollama" else "http://localhost:1234/v1"
    system_prompt, LABELS["category"] = PROMPTS[args.prompt]
    safe_model = re.sub(r"[^A-Za-z0-9._-]+", "_", args.model)
    stem = os.path.splitext(os.path.basename(args.input))[0].replace("inputs_", "")
    out_path = args.output or f"labels_{stem}_{safe_model}.jsonl"

    recs = [json.loads(l) for l in open(args.input, encoding="utf-8")]
    if args.limit:
        recs = recs[:args.limit]
    done = set()
    if os.path.exists(out_path):
        for l in open(out_path, encoding="utf-8"):
            r = json.loads(l)
            if r.get("status") == "ok":
                done.add(r["item_id"])
    todo = [r for r in recs if r["item_id"] not in done]
    print(f"{len(recs)} issues, {len(done)} already done, {len(todo)} to go -> {out_path}", flush=True)

    t0 = time.time()
    with open(out_path, "a", encoding="utf-8") as out:
        for i, rec in enumerate(todo, 1):
            user = build_user_prompt(rec)
            result, raw, err = None, "", ""
            for attempt in range(args.retries + 1):
                try:
                    raw = call_llm(args, system_prompt, user)
                    result = parse(raw)
                    break
                except Exception as e:  # network error, bad JSON or invalid label: retry
                    err = f"{type(e).__name__}: {e}"
            row = {"item_id": rec["item_id"], "repo": rec["repo"], "periods": rec["periods"], "model": args.model}
            if result:
                row.update(result, status="ok")
            else:
                row.update(status="error", error=err, raw=raw[:2000])
            out.write(json.dumps(row, ensure_ascii=False) + "\n")
            out.flush()
            if i % 10 == 0 or i == len(todo):
                rate = (time.time() - t0) / i
                print(f"  {i}/{len(todo)}  {rate:.1f}s/issue  ~{rate * (len(todo) - i) / 60:.0f} min left", flush=True)

    rows = {}
    for l in open(out_path, encoding="utf-8"):
        r = json.loads(l)
        if r["item_id"] not in rows or r["status"] == "ok":
            rows[r["item_id"]] = r
    csv_path = out_path[:-6] + ".csv"
    cols = ["item_id", "repo", "periods", "model", "status", "rust_relation", "category", "reason", "error"]
    with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for r in rows.values():
            w.writerow({**r, "periods": ";".join(r["periods"])})
    errors = sum(r["status"] != "ok" for r in rows.values())
    print(f"wrote {csv_path} ({len(rows)} rows, {errors} errors; re-run the same command to retry errors)")


if __name__ == "__main__":
    sys.exit(main())
