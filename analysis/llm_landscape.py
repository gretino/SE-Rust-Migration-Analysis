"""Bug landscape over time from the LLM labels (Qwen3.5-9B, v1 prompt) on all bug issues.

  python analysis/llm_landscape.py [--labels llm_pipeline/labels_all_qwen3.5-9b.csv]

Joins the labels with the creation dates in llm_pipeline/inputs_all.jsonl and writes to analysis/llm_landscape/:
  half_year_shares.csv        count and share of each label value per repo and half-year
  period_shares.csv           the same per study period (pre_rust / early_rust / rust_heavy)
  period_tests.csv            pre_rust vs rust_heavy share change per repo (two-proportion z test)
                              and Qiskit-minus-Cirq difference-in-differences of that change
  fig1_qiskit_rust_relation.png, fig2_category_trend.png, fig3_period_bars.png, fig4_qiskit_counts.png
Half-year trend figures leave out 2026H1 (data end 2026-02-12). Issues opened 2024-02-15..2024-02-28 belong to both early_rust and rust_heavy and count in both.
Needs pandas, scipy, matplotlib.
"""
import argparse
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import norm

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "analysis", "llm_landscape")
PERIODS = ["pre_rust", "early_rust", "rust_heavy"]
PERIOD_NAME = {"pre_rust": "Pre-Rust\n2020-02 to 2022-02", "early_rust": "Early Rust\n2022-02 to 2024-02",
               "rust_heavy": "Rust-heavy\n2024-02 to 2026-02"}
RR = ["rust", "mixed", "python", "unclear"]
CAT = ["functional", "other", "build_dependency", "memory"]  # v1 scheme; the old 7-class scheme is picked up automatically
CAT_OLD = ["wrong_behavior", "crash", "performance", "memory", "documentation", "environment", "not_a_bug"]
REPO = {"Qiskit/qiskit": "Qiskit", "quantumlib/Cirq": "Cirq"}
RUST_START = pd.Timestamp("2022-02-28")
RUST_HEAVY = pd.Timestamp("2024-02-15")

# Reference categorical palette (validated order), light mode.
C = {"blue": "#2a78d6", "orange": "#eb6834", "aqua": "#1baf7a", "yellow": "#eda100", "violet": "#6250d6"}
INK, INK2, GRID = "#0b0b0b", "#52514e", "#e4e3df"
SERIES = {"Qiskit": C["blue"], "Cirq": C["orange"], "rust": C["blue"], "mixed": C["orange"],
          "functional": C["blue"], "other": C["orange"], "build_dependency": C["aqua"], "memory": C["yellow"]}


def style(ax):
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["left", "bottom"]].set_color(GRID)
    ax.tick_params(colors=INK2, labelsize=9, length=0)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def milestones(ax, label=True):
    for x, t in [(RUST_START, "first Rust code"), (RUST_HEAVY, "Qiskit 1.0")]:
        ax.axvline(x, color=INK2, linewidth=1, linestyle=(0, (3, 3)))
        if label:
            ax.text(x, 1.0, " " + t, transform=ax.get_xaxis_transform(), va="top", ha="left", fontsize=8, color=INK2)


def load(labels):
    lab = pd.read_csv(labels, encoding="utf-8-sig")
    lab = lab[lab.status == "ok"]
    inp = pd.DataFrame([json.loads(l) for l in open(os.path.join(ROOT, "llm_pipeline", "inputs_all.jsonl"), encoding="utf-8")])
    df = lab.drop(columns=["periods", "repo"]).merge(inp[["item_id", "repo", "created", "periods"]], on="item_id")
    df["repo"] = df.repo.map(REPO)
    df["created"] = pd.to_datetime(df.created)
    df["half"] = df.created.dt.year.astype(str) + "H" + np.where(df.created.dt.month <= 6, "1", "2")
    df["half_mid"] = pd.to_datetime(df.created.dt.year.astype(str) + np.where(df.created.dt.month <= 6, "-04-01", "-10-01"))
    df["rust_involved"] = df.rust_relation.isin(["rust", "mixed"])
    return df


def shares(df, by, dims):
    rows = []
    for d, vals in dims.items():
        t = df.groupby(by)[d].value_counts().unstack(fill_value=0).reindex(columns=vals, fill_value=0)
        n = t.sum(axis=1)
        for v in vals:
            for idx, c in t[v].items():
                idx = idx if isinstance(idx, tuple) else (idx,)
                rows.append(dict(zip(by, idx), label=d, value=v, count=int(c), total=int(n[idx if len(idx) > 1 else idx[0]]),
                                 share_pct=round(100 * c / n[idx if len(idx) > 1 else idx[0]], 1)))
    return pd.DataFrame(rows)


def ztest(x1, n1, x2, n2):
    p1, p2 = x1 / n1, x2 / n2
    p = (x1 + x2) / (n1 + n2)
    se = np.sqrt(p * (1 - p) * (1 / n1 + 1 / n2))
    z = (p2 - p1) / se if se > 0 else np.nan
    return p2 - p1, 2 * norm.sf(abs(z))


def tests(pe):
    rows = []
    for d, vals in {"rust_relation": ["rust", "mixed", "python", "unclear"], "rust_involved": [True],
                    "category": CAT}.items():
        for v in vals:
            res = {}
            for repo in ["Qiskit", "Cirq"]:
                if d in ("rust_relation", "rust_involved") and repo == "Cirq":
                    continue
                s = {p: pe[(pe.repo == repo) & (pe.period == p)] for p in ["pre_rust", "rust_heavy"]}
                x1, n1 = (s["pre_rust"][d] == v).sum(), len(s["pre_rust"])
                x2, n2 = (s["rust_heavy"][d] == v).sum(), len(s["rust_heavy"])
                diff, pv = ztest(x1, n1, x2, n2)
                res[repo] = (x1 / n1, x2 / n2, n1, n2)
                rows.append(dict(label=d, value=str(v), repo=repo, pre_share_pct=round(100 * x1 / n1, 1),
                                 heavy_share_pct=round(100 * x2 / n2, 1), change_pts=round(100 * diff, 1), n_pre=n1,
                                 n_heavy=n2, p_value=round(pv, 4)))
            if len(res) == 2:
                (a1, a2, an1, an2), (b1, b2, bn1, bn2) = res["Qiskit"], res["Cirq"]
                did = (a2 - a1) - (b2 - b1)
                se = np.sqrt(sum(p * (1 - p) / n for p, n in [(a1, an1), (a2, an2), (b1, bn1), (b2, bn2)]))
                rows.append(dict(label=d, value=str(v), repo="Qiskit minus Cirq (DiD)", change_pts=round(100 * did, 1),
                                 ci95_low_pts=round(100 * (did - 1.96 * se), 1), ci95_high_pts=round(100 * (did + 1.96 * se), 1),
                                 p_value=round(2 * norm.sf(abs(did / se)), 4)))
    return pd.DataFrame(rows)


def wilson(x, n, z=1.96):
    p = x / n
    c = (p + z * z / (2 * n)) / (1 + z * z / n)
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return c - h, c + h


def main():
    global OUT, CAT
    ap = argparse.ArgumentParser()
    ap.add_argument("--labels", default=os.path.join(ROOT, "llm_pipeline", "labels_all_qwen3.5-9b.csv"))
    ap.add_argument("--out", default=OUT, help="output folder (default analysis/llm_landscape)")
    args = ap.parse_args()
    OUT = args.out
    os.makedirs(OUT, exist_ok=True)
    plt.rcParams.update({"font.size": 9, "axes.titlesize": 10, "axes.titleweight": "bold", "text.color": INK,
                         "axes.labelcolor": INK2, "figure.dpi": 100, "savefig.dpi": 200})
    df = load(args.labels)
    if df.category.isin(CAT_OLD).all():
        CAT = CAT_OLD
    pe = df.assign(period=df.periods).explode("period")
    dims = {"rust_relation": RR, "category": CAT}
    shares(df, ["repo", "half"], dims).to_csv(os.path.join(OUT, "half_year_shares.csv"), index=False)
    ps = shares(pe, ["repo", "period"], dims)
    ps.to_csv(os.path.join(OUT, "period_shares.csv"), index=False)
    tt = tests(pe)
    tt.to_csv(os.path.join(OUT, "period_tests.csv"), index=False)

    # Half-year trend lines drop 2026H1: the input data end 2026-02-12, so it holds only six weeks.
    df_full = df
    df = df[df.half != "2026H1"]
    # Fig 1: Qiskit share of rust and mixed bugs per half-year, with 95% Wilson intervals.
    q = df[df.repo == "Qiskit"]
    g = q.groupby("half_mid")
    n = g.size()
    fig, ax = plt.subplots(figsize=(8, 3.6))
    for v in ["rust", "mixed"]:
        x = g.rust_relation.apply(lambda s: (s == v).sum())
        lo, hi = wilson(x, n)
        ax.fill_between(n.index, 100 * lo, 100 * hi, color=SERIES[v], alpha=0.12, linewidth=0)
        ax.plot(n.index, 100 * x / n, color=SERIES[v], linewidth=2, marker="o", markersize=4, label=v)
        ax.annotate(v, (n.index[-1], 100 * x.iloc[-1] / n.iloc[-1]), xytext=(6, 0), textcoords="offset points",
                    va="center", fontsize=9, color=INK)
    style(ax); milestones(ax)
    ax.set_ylabel("% of Qiskit bug issues"); ax.set_ylim(0, None)
    ax.set_title("Qiskit bugs labelled rust or mixed, per half-year (shaded: 95% interval)", loc="left")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    ax.legend(frameon=False, loc="upper left", bbox_to_anchor=(0, 0.9))
    fig.tight_layout(); fig.savefig(os.path.join(OUT, "fig1_qiskit_rust_relation.png")); plt.close(fig)

    # Fig 2: category share per half-year, Qiskit vs Cirq, one panel per category.
    nr = (len(CAT) + 3) // 4
    fig, axes = plt.subplots(nr, 4, figsize=(12, 3.4 * nr), sharex=True, squeeze=False)
    axes = axes.ravel()
    for ax in axes[len(CAT):]:
        ax.set_visible(False)
    for ax, cat in zip(axes, CAT):
        for repo in ["Qiskit", "Cirq"]:
            s = df[df.repo == repo].groupby("half_mid").category
            sh = 100 * s.apply(lambda v: (v == cat).mean())
            ax.plot(sh.index, sh.values, color=SERIES[repo], linewidth=2, marker="o", markersize=3.5, label=repo)
        style(ax); milestones(ax, label=False)
        ax.set_title(cat, loc="left"); ax.set_ylim(0, None)
        ax.xaxis.set_major_locator(mdates.YearLocator(2)); ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    for i in range(0, len(CAT), 4):
        axes[i].set_ylabel("% of bug issues")
    fig.legend(*axes[0].get_legend_handles_labels(), frameon=False, loc="upper right", ncol=2)
    fig.suptitle("Bug category share per half-year (dashed: first Rust code 2022-02, Qiskit 1.0 2024-02)",
                 x=0.01, ha="left", fontsize=10, fontweight="bold")
    fig.tight_layout(); fig.savefig(os.path.join(OUT, "fig2_category_trend.png")); plt.close(fig)

    # Fig 3: per-period shares. Left: Qiskit rust_relation (rust, mixed). Right: category shares, Qiskit vs Cirq.
    nr = (len(CAT) + 1 + 3) // 4
    fig, axes = plt.subplots(nr, 4, figsize=(13, 3.6 * nr), squeeze=False)
    axes = axes.ravel()
    for ax in axes[len(CAT) + 1:]:
        ax.set_visible(False)
    axes = axes[:len(CAT) + 1]
    xs = np.arange(3)
    ax = axes[0]
    for i, v in enumerate(["rust", "mixed"]):
        s = ps[(ps.repo == "Qiskit") & (ps.label == "rust_relation") & (ps.value == v)].set_index("period").reindex(PERIODS)
        b = ax.bar(xs + (i - 0.5) * 0.38, s.share_pct, 0.36, color=SERIES[v], label=v)
        ax.bar_label(b, fmt="%.1f", fontsize=8, color=INK2, padding=2)
    ax.set_title("Qiskit: rust / mixed", loc="left"); ax.legend(frameon=False, loc="upper left")
    for ax, cat in zip(axes[1:], CAT):
        for i, repo in enumerate(["Qiskit", "Cirq"]):
            s = ps[(ps.repo == repo) & (ps.label == "category") & (ps.value == cat)].set_index("period").reindex(PERIODS)
            b = ax.bar(xs + (i - 0.5) * 0.38, s.share_pct, 0.36, color=SERIES[repo], label=repo)
            ax.bar_label(b, fmt="%.1f", fontsize=8, color=INK2, padding=2)
        ax.set_title(cat, loc="left")
    fig.legend(*axes[1].get_legend_handles_labels(), frameon=False, loc="upper right", ncol=2)
    for ax in axes:
        style(ax); ax.set_xticks(xs, ["Pre-Rust", "Early Rust", "Rust-heavy"], fontsize=8)
        ax.margins(y=0.15)
    for i in range(0, len(axes), 4):
        axes[i].set_ylabel("% of bug issues in period")
    fig.suptitle("Share of bug issues per study period (2-year windows)", x=0.01, ha="left", fontsize=10, fontweight="bold")
    fig.tight_layout(); fig.savefig(os.path.join(OUT, "fig3_period_bars.png")); plt.close(fig)

    # Fig 4: Qiskit absolute counts per half-year: all bugs, rust-involved, memory.
    fig, axes = plt.subplots(1, 2, figsize=(11, 3.4))
    tot = g.size()
    axes[0].bar(tot.index, tot.values, width=150, color=C["blue"])
    axes[0].set_title("Qiskit bug issues per half-year", loc="left")
    for col, lab_, color in [("rust_involved", "rust or mixed", C["blue"]), ("memory", "memory category", C["yellow"])]:
        y = g.rust_involved.sum() if col == "rust_involved" else g.category.apply(lambda s: (s == "memory").sum())
        axes[1].plot(y.index, y.values, color=color, linewidth=2, marker="o", markersize=4, label=lab_)
    axes[1].set_title("Qiskit: rust-involved and memory bugs per half-year", loc="left")
    axes[1].legend(frameon=False, loc="upper left", bbox_to_anchor=(0, 0.9))
    for ax in axes:
        style(ax); milestones(ax); ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    axes[0].set_ylabel("issues")
    fig.tight_layout(); fig.savefig(os.path.join(OUT, "fig4_qiskit_counts.png")); plt.close(fig)

    pd.set_option("display.width", 200)
    print(ps.pivot_table(index=["label", "value"], columns=["repo", "period"], values="share_pct").reindex(
        columns=pd.MultiIndex.from_product([["Qiskit", "Cirq"], PERIODS])).to_string())
    print(ps.groupby(["repo", "period"]).total.first().to_string())
    print(tt.to_string(index=False))


if __name__ == "__main__":
    main()
