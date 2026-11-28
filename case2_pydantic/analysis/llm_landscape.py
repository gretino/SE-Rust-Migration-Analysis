"""Bug landscape for pydantic from the zero-shot v6 LLM labels (Qwen3.5-9B, thinking), in the format of analysis/llm_landscape_v5.

  python case2_pydantic/analysis/llm_landscape.py

Writes to case2_pydantic/analysis/llm_landscape_v6/:
  half_year_shares.csv   count and share of each label value per half-year
  period_shares.csv      the same per window, for all issues and for issues not labelled `other`
  period_tests.csv       pre_rust vs early_rust and pre_rust vs rust_heavy, two-proportion z test, Holm-adjusted
  fix_evidence.csv       LLM rust/mixed labels against the file types of linked fix PRs
  summary_tables.txt     the tables above as text
  fig1_rust_relation.png, fig2_category_trend.png, fig3_period_bars.png, fig4_counts.png

`other` mixes non-bugs (questions, intended behaviour, unreproduced reports, docs), so its share is not a finding. Scope
`bug_like` drops it. early_rust and rust_heavy overlap by one year and are each compared with pre_rust, never each other.
There is no control repository and no human validation for this case.
"""
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import norm

CASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(CASE, "analysis", "llm_landscape_v6")
LABELS = os.path.join(CASE, "llm_pipeline", "labels_all_v6_zeroshot_think.csv")
INPUTS = os.path.join(CASE, "llm_pipeline", "inputs_all.jsonl")
PERIODS = ["pre_rust", "early_rust", "rust_heavy"]
PERIOD_SHORT = ["Before v2", "After v2", "Rust-mature"]
RR = ["rust", "mixed", "python", "unclear"]
CAT = ["functional", "other", "build_dependency", "memory"]
V2 = pd.Timestamp("2023-06-30")

C = {"blue": "#2a78d6", "orange": "#eb6834", "aqua": "#1baf7a", "yellow": "#eda100"}
INK, INK2, GRID = "#0b0b0b", "#52514e", "#e4e3df"
SERIES = {"rust": C["blue"], "mixed": C["orange"], "python": C["aqua"], "unclear": C["yellow"],
          "functional": C["blue"], "other": C["orange"], "build_dependency": C["aqua"], "memory": C["yellow"]}


def style(ax):
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["left", "bottom"]].set_color(GRID)
    ax.tick_params(colors=INK2, labelsize=9, length=0)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def milestone(ax, label=True):
    ax.axvline(V2, color=INK2, linewidth=1, linestyle=(0, (3, 3)))
    if label:
        ax.text(V2, 1.0, " v2.0 (Rust core)", transform=ax.get_xaxis_transform(), va="top", ha="left", fontsize=8, color=INK2)


def load():
    lab = pd.read_csv(LABELS, encoding="utf-8")
    assert (lab.status == "ok").all()
    inp = pd.DataFrame([json.loads(l) for l in open(INPUTS, encoding="utf-8")])
    df = lab.drop(columns=["periods", "repo"]).merge(inp[["item_id", "created", "periods", "fix_prs"]], on="item_id", validate="1:1")
    assert len(df) == len(inp)
    df["created"] = pd.to_datetime(df.created)
    df["half"] = df.created.dt.year.astype(str) + "H" + np.where(df.created.dt.month <= 6, "1", "2")
    df["half_mid"] = pd.to_datetime(df.created.dt.year.astype(str) + np.where(df.created.dt.month <= 6, "-04-01", "-10-01"))
    df["rust_involved"] = df.rust_relation.isin(["rust", "mixed"])
    df["has_fix"] = df.fix_prs.map(bool)
    df["has_merged_fix"] = df.fix_prs.map(lambda l: any(f["merged"] for f in l))
    df["fix_touches_rust"] = df.fix_prs.map(lambda l: any(f["merged"] and f["touches_rust"] for f in l))
    return df


def shares(df, by, dims):
    rows = []
    for key, g in df.groupby(by):
        key = key if isinstance(key, tuple) else (key,)
        for d, vals in dims.items():
            for v in vals:
                c = int((g[d] == v).sum())
                rows.append({**dict(zip(by, key)), "label": d, "value": v, "count": c, "total": len(g),
                             "share_pct": round(100 * c / len(g), 1) if len(g) else np.nan})
    return pd.DataFrame(rows)


def ztest(x1, n1, x2, n2):
    p = (x1 + x2) / (n1 + n2)
    se = np.sqrt(p * (1 - p) * (1 / n1 + 1 / n2))
    if se == 0:
        return x2 / n2 - x1 / n1, np.nan
    d = x2 / n2 - x1 / n1
    return d, 2 * norm.sf(abs(d / se))


def holm(p):
    p = np.asarray(p, float)
    out = np.full(len(p), np.nan)
    ok = np.where(~np.isnan(p))[0]
    order = ok[np.argsort(p[ok])]
    running = 0
    for rank, i in enumerate(order):
        running = max(running, min(1, (len(order) - rank) * p[i]))
        out[i] = running
    return out


def tests(pe):
    rows = []
    for scope, data in (("all", pe), ("bug_like", pe[pe.category != "other"])):
        spec = {"rust_relation": RR, "rust_involved": [True],
                "category": CAT if scope == "all" else [c for c in CAT if c != "other"]}
        for d, vals in spec.items():
            for v in vals:
                a = data[data.period == "pre_rust"]
                for after in ("early_rust", "rust_heavy"):
                    b = data[data.period == after]
                    x1, n1, x2, n2 = int((a[d] == v).sum()), len(a), int((b[d] == v).sum()), len(b)
                    diff, pv = ztest(x1, n1, x2, n2)
                    rows.append(dict(scope=scope, label=d, value=str(v), comparison=f"pre_rust vs {after}", pre_count=x1, n_pre=n1,
                                     post_count=x2, n_post=n2, pre_share_pct=round(100 * x1 / n1, 1),
                                     post_share_pct=round(100 * x2 / n2, 1), change_pts=round(100 * diff, 1),
                                     p_value=pv, finding_eligible=not (d == "category" and v == "other")))
    t = pd.DataFrame(rows)
    t["p_holm"] = np.nan
    mask = t.finding_eligible
    t.loc[mask, "p_holm"] = holm(t.loc[mask, "p_value"].values)
    t["p_value"] = t.p_value.round(4)
    t["p_holm"] = t.p_holm.round(4)
    return t


def evidence(pe):
    rows = []
    for p in PERIODS:
        g = pe[pe.period == p]
        ri, ft = g.rust_involved, g.fix_touches_rust
        rows.append(dict(period=p, issues=len(g), with_linked_fix=int(g.has_fix.sum()), with_merged_fix=int(g.has_merged_fix.sum()),
                         merged_fix_touches_rust=int(ft.sum()),
                         pct_merged_fixes_touching_rust=round(100 * ft.sum() / max(g.has_merged_fix.sum(), 1), 1),
                         llm_rust_or_mixed=int(ri.sum()), llm_rust_or_mixed_with_rust_fix=int((ri & ft).sum()),
                         llm_rust_or_mixed_no_merged_fix=int((ri & ~g.has_merged_fix).sum()),
                         rust_fix_labelled_rust_or_mixed=int((ri & ft).sum()),
                         pct_rust_fixes_labelled_rust_or_mixed=round(100 * (ri & ft).sum() / max(ft.sum(), 1), 1)))
    return pd.DataFrame(rows)


def wilson(x, n, z=1.96):
    p = x / n
    c = (p + z * z / (2 * n)) / (1 + z * z / n)
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return c - h, c + h


def figures(df, ps):
    g = df.groupby("half_mid")
    n = g.size()
    fig, ax = plt.subplots(figsize=(8, 3.6))
    for v in ["rust", "mixed"]:
        x = g.rust_relation.apply(lambda s: (s == v).sum())
        lo, hi = wilson(x, n)
        ax.fill_between(n.index, 100 * lo, 100 * hi, color=SERIES[v], alpha=0.12, linewidth=0)
        ax.plot(n.index, 100 * x / n, color=SERIES[v], linewidth=2, marker="o", markersize=4, label=v)
        ax.annotate(v, (n.index[-1], 100 * x.iloc[-1] / n.iloc[-1]), xytext=(6, 0), textcoords="offset points", va="center", fontsize=9, color=INK)
    style(ax); milestone(ax)
    ax.set_ylabel("% of pydantic bug issues"); ax.set_ylim(0, None)
    ax.set_title("Pydantic bugs labelled rust or mixed, per half-year (shaded: 95% interval)", loc="left")
    ax.xaxis.set_major_locator(mdates.YearLocator()); ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    ax.legend(frameon=False, loc="upper left", bbox_to_anchor=(0, 0.9))
    fig.tight_layout(); fig.savefig(os.path.join(OUT, "fig1_rust_relation.png")); plt.close(fig)

    fig, axes = plt.subplots(1, 4, figsize=(12, 3.2), sharex=True)
    for ax, cat in zip(axes, CAT):
        sh = 100 * g.category.apply(lambda v: (v == cat).mean())
        ax.plot(sh.index, sh.values, color=SERIES[cat], linewidth=2, marker="o", markersize=3.5)
        style(ax); milestone(ax, label=False)
        ax.set_title("other (not a finding)" if cat == "other" else cat, loc="left"); ax.set_ylim(0, None)
        ax.xaxis.set_major_locator(mdates.YearLocator()); ax.xaxis.set_major_formatter(mdates.DateFormatter("%y"))
    axes[0].set_ylabel("% of bug issues")
    fig.suptitle("Pydantic bug category share per half-year (dashed: v2.0, 2023-06-30)", x=0.01, ha="left", fontsize=10, fontweight="bold")
    fig.tight_layout(); fig.savefig(os.path.join(OUT, "fig2_category_trend.png")); plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(12, 3.8))
    xs = np.arange(3)
    for ax, (label, vals, title) in zip(axes, (("rust_relation", RR, "Where the defect originates"),
                                               ("category", CAT, "Bug category (`other` is not a finding)"))):
        w = 0.8 / len(vals)
        for i, v in enumerate(vals):
            s = ps[(ps.scope == "all") & (ps.label == label) & (ps.value == v)].set_index("period").reindex(PERIODS)
            b = ax.bar(xs + (i - (len(vals) - 1) / 2) * w, s.share_pct, w * 0.92, color=SERIES[v], label=v)
            ax.bar_label(b, fmt="%.1f", fontsize=7.5, color=INK2, padding=2)
        style(ax); ax.set_xticks(xs, PERIOD_SHORT); ax.set_title(title, loc="left"); ax.margins(y=0.15)
        ax.legend(frameon=False, ncol=4, loc="upper center", bbox_to_anchor=(0.5, -0.09), fontsize=8)
    axes[0].set_ylabel("% of bug issues in window")
    fig.tight_layout(); fig.savefig(os.path.join(OUT, "fig3_period_bars.png")); plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(11, 3.4))
    axes[0].bar(n.index, n.values, width=150, color=C["blue"])
    axes[0].set_title("Pydantic bug issues per half-year", loc="left"); axes[0].set_ylabel("issues")
    series = [("LLM: rust or mixed", g.rust_involved.sum(), C["blue"]), ("merged fix touches Rust", g.fix_touches_rust.sum(), C["orange"])]
    for name, y, color in series:
        axes[1].plot(y.index, y.values, color=color, linewidth=2, marker="o", markersize=4, label=name)
    axes[1].set_title("LLM rust labels vs fixes that touch Rust", loc="left")
    axes[1].legend(frameon=False, loc="upper right")
    axes[1].set_ylim(0, None)
    for ax in axes:
        style(ax); milestone(ax)
        ax.xaxis.set_major_locator(mdates.YearLocator()); ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    fig.tight_layout(); fig.savefig(os.path.join(OUT, "fig4_counts.png")); plt.close(fig)


def main():
    os.makedirs(OUT, exist_ok=True)
    plt.rcParams.update({"font.size": 9, "axes.titlesize": 10, "axes.titleweight": "bold", "text.color": INK,
                         "axes.labelcolor": INK2, "figure.dpi": 100, "savefig.dpi": 200})
    df = load()
    pe = df.assign(period=df.periods).explode("period")
    pe = pe[pe.period.isin(PERIODS)]
    dims = {"rust_relation": RR, "category": CAT}
    shares(df, ["half"], dims).to_csv(os.path.join(OUT, "half_year_shares.csv"), index=False)
    ps = pd.concat([shares(pe, ["period"], dims).assign(scope="all"),
                    shares(pe[pe.category != "other"], ["period"], {"rust_relation": RR, "category": [c for c in CAT if c != "other"]}).assign(scope="bug_like")])
    ps.to_csv(os.path.join(OUT, "period_shares.csv"), index=False)
    tt = tests(pe)
    tt.to_csv(os.path.join(OUT, "period_tests.csv"), index=False)
    ev = evidence(pe)
    ev.to_csv(os.path.join(OUT, "fix_evidence.csv"), index=False)
    figures(df, ps)

    pd.set_option("display.width", 260); pd.set_option("display.max_columns", 40)
    text = []
    for scope in ("all", "bug_like"):
        text.append(f"=== shares, scope={scope}\n" + ps[ps.scope == scope].pivot_table(index=["label", "value"], columns="period", values="share_pct").reindex(columns=PERIODS).to_string())
        text.append(ps[ps.scope == scope].groupby("period").total.first().reindex(PERIODS).to_string())
    text.append("=== tests (Holm over finding-eligible rows; `other` excluded)\n" + tt.drop(columns=["finding_eligible"]).to_string(index=False))
    text.append("=== fix evidence\n" + ev.T.to_string(header=False))
    out = "\n\n".join(text) + "\n"
    open(os.path.join(OUT, "summary_tables.txt"), "w", encoding="utf-8").write(out)
    print(out)


if __name__ == "__main__":
    main()
