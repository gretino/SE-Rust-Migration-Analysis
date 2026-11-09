# Bug-issue frequency before vs after the Rust migration (first pass)

Scripts: `scripts/config.py`, `scripts/frequency_analysis.py`, `scripts/sample_annotation.py`.
Outputs in `analysis/`. Bot-authored items excluded. Last partial month (2026-10) dropped from monthly series.

## Migration start
2022-02-28 21:49 UTC: PR #7658 ("Implement multithreaded stochastic swap in rust") merged, adding the first
`Cargo.toml`, `.rs` files and `setuptools-rust` (commit `ccc371f8f`). First release with Rust: 0.20.0 (2022-03-31).

## Primary windows (2 years each side)
Before 2020-02-28 to 2022-02-28, after 2022-02-28 to 2024-02-28.

| Metric | Qiskit before | Qiskit after | Cirq before | Cirq after |
|---|---|---|---|---|
| Bug issues | 738 | 650 | 195 | 165 |
| Bug issues / month | 30.8 | 27.1 | 8.1 | 6.9 |
| Bug share of all issues | 49.9% | 51.2% | 25.6% | 47.3% |
| Bug issues per 100 merged PRs | 43.7 | 36.6 | 15.4 | 17.8 |
| Median days to close a bug | 23.0 | 13.7 | 9.2 | 12.7 |
| Bugs closed as not_planned | 3.3% | 9.2% | 2.1% | 3.0% |

- Qiskit bug volume fell 12% (rate ratio 0.88, 95% CI 0.79-0.98, p=0.02), but Cirq fell about as much (0.85, p=0.11).
  Qiskit vs Cirq difference-in-differences: 1.04 (0.82-1.31, p=0.74), so **no change in bug volume attributable to Rust**.
- Same conclusion with 1-year (DiD 0.95, p=0.74) and 3-year windows (DiD 0.89, p=0.25).
- Interrupted time series (segmented OLS, HC0 errors): no significant level jump at the migration in any window. With 2-3 year
  windows Qiskit's monthly bug count bends from a rising to a falling trend (trend change -0.6 bugs/month per month, p<0.05),
  but Cirq shows the same bend (-0.86 / -0.52, p<0.001), so this looks field-wide rather than Rust-driven.
- Relative to development activity Qiskit improved (bugs per 100 merged PRs 43.7 -> 36.6 while Cirq rose), and bugs close faster (median 23 -> 14 days).

## Version 2: pre-Rust vs Rust-heavy (2 years each)
Before 2020-02-28 to 2022-02-28, after 2024-02-15 (Qiskit 1.0) to 2026-02-15.

| Metric | Qiskit before | Qiskit after | Cirq before | Cirq after |
|---|---|---|---|---|
| Bug issues | 738 | 506 | 195 | 116 |
| Bug issues / month | 30.8 | 21.1 | 8.1 | 4.8 |
| Bug share of all issues | 49.9% | 44.3% | 25.6% | 41.7% |
| Bug issues per 100 merged PRs | 43.7 | 31.7 | 15.4 | 14.1 |
| Median days to close a bug | 23.0 | 10.4 | 9.2 | 20.2 |

- Qiskit bug volume fell 31% (rate ratio 0.69, 0.61-0.77), but Cirq fell 40% (0.60). DiD 1.15 (0.89-1.49, p=0.28): again no significant Rust effect on volume.
- Qiskit's bug share fell (49.9% -> 44.3%, p=0.004) while Cirq's rose, bugs per 100 merged PRs fell 28% while Cirq's was flat,
  and median time to close halved while Cirq's doubled. These point toward a lighter bug burden per unit of development in Qiskit,
  though they are not causal estimates.

## Caveats
1. **Little Rust in the 2-year after window.** Share of merged Qiskit PRs touching Rust: 9% (2022H1), 7% (2023H1), 17% (2024H1),
   39% (2024H2), 57-59% (2025H2-2026). Share of `Changelog: Fixed` PRs touching Rust: 2% (2022), 4% (2023), 17% (2024), 40% (2025), 62% (2026).
   The after window mostly measures a still-Python codebase. Qiskit 1.0 (2024-02-15) is the natural start of the Rust-heavy phase.
2. **Labeling practice changed.** Bug share climbs from ~10% to ~50% in Qiskit during 2018-2020 and in Cirq during 2020-2022, which is label
   adoption, not more bugs. Cirq's bug share is therefore a poor control; bug counts are more trustworthy than shares. The 3-year window reaches back into this ramp.
3. Qiskit started closing more bug reports as not_planned after 2022 (3% -> 9%), a triage change that lowers "real" bug counts slightly.
4. Collector caveat: `linked_items` can contain PRs from other repos stored under this repo's number (GitHub returns cross-repo closing PRs).
   The sampler keeps only PRs that link back to the issue.

## Annotation samples (seed 42, non-bot Qiskit `bug` issues)
- Version 1 `analysis/annotation_sample.xlsx`: 15 before (pool 738) + 15 after first Rust code, 2022-02-28 to 2024-02-28 (pool 650).
  None of the after issues has a fix PR touching Rust.
- Version 2 `analysis/annotation_sample_rust_heavy.xlsx`: the same 15 before + 15 from 2024-02-15 to 2026-02-15 (pool 506).
  5 of the 8 after issues with a linked fix PR have a fix touching Rust.
- The before half is identical in both, so 45 unique issues need annotating.
- Regenerate: `python scripts/sample_annotation.py` and `python scripts/sample_annotation.py --rust-heavy`.
- Codebook: `rust_relation` (rust_code / python_rust_boundary / python_only / unclear) and `bug_type`
  (crash / wrong_behavior / performance / environment / documentation / not_a_bug), plus confidence and notes, for annotators A and B.
