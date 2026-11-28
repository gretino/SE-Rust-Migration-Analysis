"""Regenerate the paper's vector figures from the repository's result files.

Run from the repository root:  python paper_sections/make_figures.py
Writes paper_sections/figures/fig_{frequency,rust_share,categories}.pdf
"""
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "paper_sections" / "figures"
OUT.mkdir(parents=True, exist_ok=True)

# Okabe-Ito colors, safe for color-vision deficiency.
BLUE, ORANGE, GREEN, SKY, GRAY = "#0072B2", "#E69F00", "#009E73", "#56B4E9", "#BBBBBB"
INK, MUTED, GRID = "#111111", "#555555", "#E3E3E3"
SINGLE, DOUBLE = 3.5, 7.16

plt.rcParams.update({
    "font.family": "STIXGeneral", "mathtext.fontset": "stix", "font.size": 8, "axes.titlesize": 8.5,
    "axes.labelsize": 8, "xtick.labelsize": 8, "ytick.labelsize": 8, "legend.fontsize": 8,
    "pdf.fonttype": 42, "axes.linewidth": 0.6, "savefig.bbox": "tight", "savefig.pad_inches": 0.02,
})

RUST_START = pd.Timestamp("2022-02-28")
QISKIT_1 = pd.Timestamp("2024-02-15")
PYDANTIC_V2 = pd.Timestamp("2023-06-30")


def style(ax):
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["left", "bottom"]].set_color(MUTED)
    ax.tick_params(colors=INK, length=2, width=0.5)
    ax.grid(axis="y", color=GRID, linewidth=0.5)
    ax.set_axisbelow(True)


def marker(ax, when, text, y=0.98):
    ax.axvline(when, color=MUTED, linewidth=0.7, linestyle=(0, (3, 2)))
    ax.text(when, y, f" {text}", transform=ax.get_xaxis_transform(), ha="left", va="top", fontsize=7.5, color=INK)


def fig_frequency():
    m = pd.read_csv(ROOT / "analysis" / "monthly_counts.csv")
    m["date"] = pd.PeriodIndex(m.month, freq="M").to_timestamp()
    fig, ax = plt.subplots(figsize=(SINGLE, 2.05))
    for repo, name, color in (("qiskit", "Qiskit", BLUE), ("cirq", "Cirq (control)", ORANGE)):
        d = m[m.repo_short == repo].set_index("date").sort_index().bug_issues
        smooth = d.rolling(6, center=True).mean()
        d, smooth = d["2020-03":"2026-02"], smooth["2020-03":"2026-02"]
        ax.plot(d.index, d.values, color=color, alpha=0.25, linewidth=0.6)
        ax.plot(smooth.index, smooth.values, color=color, linewidth=1.5, label=name)
    style(ax)
    marker(ax, RUST_START, "first Rust")
    marker(ax, QISKIT_1, "Qiskit 1.0")
    ax.set_ylabel("Bug issues per month")
    ax.set_ylim(0, None)
    ax.xaxis.set_major_locator(mdates.YearLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    ax.legend(frameon=False, loc="upper center", bbox_to_anchor=(0.5, 1.2), ncol=2, handlelength=1.6)
    fig.savefig(OUT / "fig_frequency.pdf")
    plt.close(fig)


def half_year(frame):
    created = pd.to_datetime(frame.created)
    frame = frame.assign(half_mid=pd.to_datetime(created.dt.year.astype(str) + np.where(created.dt.month <= 6, "-04-01", "-10-01")))
    frame["involved"] = frame.rust_relation.isin(["rust", "mixed"])
    frame["merged_fix"] = frame.fix_prs.map(lambda l: any(f["merged"] for f in l))
    frame["rust_fix"] = frame.fix_prs.map(lambda l: any(f["merged"] and f["touches_rust"] for f in l))
    g = frame.groupby("half_mid")
    return pd.DataFrame({"llm": 100 * g.involved.mean(),
                         "fix": 100 * g.rust_fix.sum() / g.merged_fix.sum()})


def load(labels, inputs):
    lab = pd.read_csv(ROOT / labels, encoding="utf-8-sig")[["item_id", "rust_relation", "category"]]
    rows = [json.loads(line) for line in open(ROOT / inputs, encoding="utf-8")]
    inp = pd.DataFrame(rows)[["item_id", "repo", "created", "periods", "fix_prs"]]
    return lab.merge(inp, on="item_id", validate="1:1")


def fig_rust_share(qiskit, pydantic):
    q = half_year(qiskit[qiskit.repo == "Qiskit/qiskit"])
    q = q[q.index < "2026-01-01"]  # Qiskit inputs end 2026-02-12, so 2026H1 holds six weeks.
    p = half_year(pydantic)
    fig, axes = plt.subplots(1, 2, figsize=(DOUBLE, 2.05), sharey=True)
    for ax, d, title in ((axes[0], q, "(a) Qiskit"), (axes[1], p, "(b) pydantic")):
        ax.plot(d.index, d.fix, color=BLUE, marker="o", markersize=3, linewidth=1.4, label="Merged fixes touching Rust")
        ax.plot(d.index, d.llm, color=ORANGE, marker="s", markersize=3, linewidth=1.4, linestyle="--",
                label="LLM label: rust or mixed")
        style(ax)
        ax.set_title(title, loc="left", fontweight="bold")
        ax.xaxis.set_major_locator(mdates.YearLocator())
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
        ax.set_ylim(0, 60)
    marker(axes[0], RUST_START, "first Rust")
    marker(axes[0], QISKIT_1, "Qiskit 1.0", y=0.86)
    marker(axes[1], PYDANTIC_V2, "v2.0")
    axes[0].set_ylabel("Share of issues (%)")
    handles, names = axes[0].get_legend_handles_labels()
    fig.legend(handles, names, frameon=False, loc="upper center", bbox_to_anchor=(0.5, 1.14), ncol=2)
    fig.tight_layout(pad=0.3)
    fig.savefig(OUT / "fig_rust_share.pdf")
    plt.close(fig)


def fig_categories():
    v5 = pd.read_csv(ROOT / "analysis/llm_landscape_v5/period_shares.csv")
    v6 = pd.read_csv(ROOT / "case2_pydantic/analysis/llm_landscape_v6/period_shares.csv")
    v6 = v6[v6.scope == "all"].assign(repo="pydantic")
    data = pd.concat([v5, v6])
    data = data[data.label == "category"]
    periods = ["pre_rust", "early_rust", "rust_heavy"]
    names = ["Before / pre-Rust", "After v2 / early Rust", "Rust-mature / Rust-heavy"]
    colors = [GRAY, SKY, BLUE]
    repos = ["Qiskit", "Cirq", "pydantic"]
    cats = [("functional", "(a) functional"), ("build_dependency", "(b) build_dependency"), ("memory", "(c) memory")]
    fig, axes = plt.subplots(1, 3, figsize=(DOUBLE, 1.95))
    for ax, (cat, title) in zip(axes, cats):
        for i, (per, color, name) in enumerate(zip(periods, colors, names)):
            vals = [data[(data.repo == r) & (data.period == per) & (data.value == cat)].share_pct.iloc[0] for r in repos]
            ax.bar(np.arange(3) + (i - 1) * 0.26, vals, 0.25, color=color, edgecolor=INK, linewidth=0.3, label=name)
        style(ax)
        ax.set_xticks(np.arange(3), repos)
        ax.set_title(title, loc="left", fontweight="bold")
        ax.set_ylim(0, None)
    axes[0].set_ylabel("Share of bug issues (%)")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, frameon=False, loc="upper center", bbox_to_anchor=(0.5, 1.15), ncol=3)
    fig.tight_layout(pad=0.3)
    fig.savefig(OUT / "fig_categories.pdf")
    plt.close(fig)


if __name__ == "__main__":
    qiskit = load("llm_pipeline/experiments/v5/labels_all_v5_final.csv", "llm_pipeline/inputs_all.jsonl")
    pydantic = load("case2_pydantic/llm_pipeline/labels_all_v6_zeroshot_think.csv", "case2_pydantic/llm_pipeline/inputs_all.jsonl")
    fig_frequency()
    fig_rust_share(qiskit, pydantic)
    fig_categories()
    print("wrote", sorted(f.name for f in OUT.glob("*.pdf")))
