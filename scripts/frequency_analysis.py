"""Bug-issue frequency before vs after the Rust migration start, with Cirq as a control.

Outputs (analysis/):
  monthly_counts.csv        bug issues, all issues, merged PRs per repo and month
  window_comparison.csv     before/after totals and rates for 1/2/3-year windows
  its_results.csv           interrupted time series (segmented regression) on monthly counts
  rust_share_by_year.csv    share of Qiskit merged PRs / bug-fix PRs that touch Rust
  frequency_over_time.png   monthly bug issues and bug share, both repos
Usage:  python scripts/frequency_analysis.py
"""
import math
import os
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from config import DATA, OUT, RUST_START, RUST_HEAVY_START, SENSITIVITY_YEARS, WINDOW_YEARS, window

SNAPSHOT_END = pd.Timestamp("2026-10-01", tz="UTC")  # drop the partial last month


def p_from_z(z):
    return math.erfc(abs(z) / math.sqrt(2))


def load():
    it = pd.read_csv(f"{DATA}/items.csv", encoding="utf-8-sig",
                     usecols=["item_id", "repo", "type", "created_at", "closed_at", "is_bug", "author_is_bot",
                              "merged", "pr_touches_rust", "labels", "days_to_close", "state_reason"],
                     parse_dates=["created_at", "closed_at"])
    it = it[it.author_is_bot != True]
    it["repo_short"] = it.repo.map({"Qiskit/qiskit": "qiskit", "quantumlib/Cirq": "cirq"})
    return it


def monthly(it):
    it = it[it.created_at < SNAPSHOT_END].copy()
    it["month"] = it.created_at.dt.tz_localize(None).dt.to_period("M")
    iss = it[it.type == "issue"]
    pr = it[(it.type == "pr") & (it.merged == True)]
    g = pd.DataFrame({
        "bug_issues": iss[iss.is_bug == True].groupby(["repo_short", "month"]).size(),
        "all_issues": iss.groupby(["repo_short", "month"]).size(),
        "merged_prs": pr.groupby(["repo_short", "month"]).size(),
    }).fillna(0).astype(int).reset_index()
    g["bug_share"] = g.bug_issues / g.all_issues.replace(0, np.nan)
    return g


def window_table(it):
    rows = []
    iss = it[it.type == "issue"]
    pr = it[(it.type == "pr") & (it.merged == True)]
    variants = [(f"first_rust_{y}y", y, *window(y)) for y in SENSITIVITY_YEARS]
    s0, c0, _ = window(WINDOW_YEARS)
    variants.append((f"pre_rust_vs_rust_heavy_{WINDOW_YEARS}y", WINDOW_YEARS, s0, c0, RUST_HEAVY_START,
                     RUST_HEAVY_START + (c0 - s0)))
    for v in variants:
        if len(v) == 5:
            label, yrs, start, cut, end = v
            a_start = cut
        else:
            label, yrs, start, cut, a_start, end = v
        res = {}
        for repo in ["qiskit", "cirq"]:
            for per, (a, b) in {"before": (start, cut), "after": (a_start, end)}.items():
                i = iss[(iss.repo_short == repo) & (iss.created_at >= a) & (iss.created_at < b)]
                bug = i[i.is_bug == True]
                p = pr[(pr.repo_short == repo) & (pr.created_at >= a) & (pr.created_at < b)]
                res[(repo, per)] = dict(
                    bug_issues=len(bug), all_issues=len(i), merged_prs=len(p),
                    bug_per_month=len(bug) / (12 * yrs),
                    bug_share=len(bug) / max(len(i), 1),
                    bugs_per_100_merged_prs=100 * len(bug) / max(len(p), 1),
                    median_days_to_close=bug.days_to_close.median(),
                    pct_closed_not_planned=100 * (bug.state_reason == "not_planned").mean(),
                )
        for repo in ["qiskit", "cirq"]:
            b, a = res[(repo, "before")], res[(repo, "after")]
            rr = a["bug_issues"] / b["bug_issues"]
            se = math.sqrt(1 / a["bug_issues"] + 1 / b["bug_issues"])
            # share difference, two-proportion z test
            p1, n1, p2, n2 = b["bug_share"], b["all_issues"], a["bug_share"], a["all_issues"]
            pp = (b["bug_issues"] + a["bug_issues"]) / (n1 + n2)
            z = (p2 - p1) / math.sqrt(pp * (1 - pp) * (1 / n1 + 1 / n2))
            row = dict(comparison=label, window_years=yrs, repo=repo,
                       window=f"before {start.date()} to {cut.date()} | after {a_start.date()} to {end.date()}")
            for k in b:
                row[f"before_{k}"] = round(b[k], 3)
                row[f"after_{k}"] = round(a[k], 3)
            row.update(rate_ratio=round(rr, 3),
                       rate_ratio_ci95=f"{math.exp(math.log(rr) - 1.96 * se):.2f}-{math.exp(math.log(rr) + 1.96 * se):.2f}",
                       rate_ratio_p=round(p_from_z(math.log(rr) / se), 4),
                       share_diff_pp=round(100 * (p2 - p1), 2), share_diff_p=round(p_from_z(z), 4))
            rows.append(row)
        # difference-in-differences on log counts (ratio of rate ratios), Qiskit vs Cirq
        q = [res[("qiskit", p)]["bug_issues"] for p in ("before", "after")]
        c = [res[("cirq", p)]["bug_issues"] for p in ("before", "after")]
        rrr = (q[1] / q[0]) / (c[1] / c[0])
        se = math.sqrt(sum(1 / x for x in q + c))
        rows.append(dict(comparison=label, window_years=yrs, repo="qiskit_vs_cirq (DiD)", window="",
                         rate_ratio=round(rrr, 3),
                         rate_ratio_ci95=f"{math.exp(math.log(rrr) - 1.96 * se):.2f}-{math.exp(math.log(rrr) + 1.96 * se):.2f}",
                         rate_ratio_p=round(p_from_z(math.log(rrr) / se), 4)))
    return pd.DataFrame(rows)


def its(m, yrs=3):
    """Segmented OLS on monthly counts: y = b0 + b1*t + b2*post + b3*t_since + e, with HC0 errors."""
    out = []
    start, cut, end = window(yrs)
    cutm = pd.Period(cut.tz_localize(None), "M")
    for repo in ["qiskit", "cirq"]:
        for y in ["bug_issues", "bug_share"]:
            d = m[(m.repo_short == repo) & (m.month >= pd.Period(start.tz_localize(None), "M"))
                  & (m.month < pd.Period(end.tz_localize(None), "M"))].dropna(subset=[y])
            t = np.array([(p - cutm).n for p in d.month], dtype=float)
            post = (t >= 0).astype(float)
            X = np.column_stack([np.ones_like(t), t, post, post * t])
            Y = d[y].to_numpy(float)
            beta, *_ = np.linalg.lstsq(X, Y, rcond=None)
            r = Y - X @ beta
            xtx = np.linalg.inv(X.T @ X)
            cov = xtx @ (X.T * r ** 2) @ X @ xtx
            se = np.sqrt(np.diag(cov))
            for name, b, s in zip(["intercept", "pre_trend_per_month", "level_change_at_rust", "trend_change_per_month"], beta, se):
                out.append(dict(repo=repo, outcome=y, window_years=yrs, months=len(d), term=name,
                                estimate=round(b, 4), se=round(s, 4), p=round(p_from_z(b / s), 4)))
    return pd.DataFrame(out)


def rust_share(it):
    q = it[(it.repo_short == "qiskit") & (it.type == "pr") & (it.merged == True)].copy()
    q["year"] = q.created_at.dt.year
    q["fix"] = q.labels.fillna("").str.contains("Changelog: Fixed", regex=False)
    g = q.groupby("year").agg(merged_prs=("item_id", "size"), rust_prs=("pr_touches_rust", lambda s: (s == True).sum()))
    f = q[q.fix].groupby("year").agg(fix_prs=("item_id", "size"), rust_fix_prs=("pr_touches_rust", lambda s: (s == True).sum()))
    g = g.join(f).fillna(0)
    g["pct_prs_touching_rust"] = (100 * g.rust_prs / g.merged_prs).round(1)
    g["pct_fix_prs_touching_rust"] = (100 * g.rust_fix_prs / g.fix_prs.replace(0, np.nan)).round(1)
    return g.reset_index()


def plot(m):
    fig, axes = plt.subplots(2, 1, figsize=(11, 7), sharex=True)
    colors = {"qiskit": "#6929C4", "cirq": "#1192E8"}
    for repo, d in m.groupby("repo_short"):
        x = d.month.dt.to_timestamp()
        roll = d.set_index(x)
        axes[0].plot(x, d.bug_issues, color=colors[repo], alpha=0.25, lw=1)
        axes[0].plot(x, roll.bug_issues.rolling(6, center=True).mean().values, color=colors[repo], lw=2, label=f"{repo} (6-mo avg)")
        axes[1].plot(x, roll.bug_share.rolling(6, center=True, min_periods=3).mean().values, color=colors[repo], lw=2, label=repo)
    for ax in axes:
        ax.axvline(RUST_START.tz_localize(None), color="#DA1E28", ls="--", lw=1.2)
        for yrs, a in [(2, 0.08)]:
            s, c, e = window(yrs)
            ax.axvspan(s.tz_localize(None), e.tz_localize(None), color="grey", alpha=a)
        ax.spines[["top", "right"]].set_visible(False)
        ax.legend(frameon=False, loc="upper left")
    axes[0].set_ylabel("Bug issues per month")
    axes[1].set_ylabel("Bug issues / all issues")
    axes[0].set_title("Bug-issue frequency (red line = first Rust code in Qiskit, shaded = 2-year windows)", loc="left")
    fig.tight_layout()
    fig.savefig(f"{OUT}/frequency_over_time.png", dpi=150)


def main():
    os.makedirs(OUT, exist_ok=True)
    it = load()
    m = monthly(it)
    m.assign(month=m.month.astype(str)).to_csv(f"{OUT}/monthly_counts.csv", index=False)
    w = window_table(it)
    w.to_csv(f"{OUT}/window_comparison.csv", index=False)
    r = pd.concat([its(m, y) for y in SENSITIVITY_YEARS])
    r.to_csv(f"{OUT}/its_results.csv", index=False)
    rs = rust_share(it)
    rs.to_csv(f"{OUT}/rust_share_by_year.csv", index=False)
    plot(m)
    pd.set_option("display.width", 250, "display.max_columns", 60)
    print(w.T.to_string())
    print(r[r.term != "intercept"].to_string())
    print(rs.to_string())


if __name__ == "__main__":
    main()
