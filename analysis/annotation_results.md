# Annotation results by period (first pass)

Source: `annotated/Annotation Verification_ALAA/annotation_verification.xlsx`, joined to `analysis/annotation_key.csv`.
Script: `scripts/analyze_annotations.py` (outputs `analysis/annotation_by_period.csv`, `analysis/annotation_tests.csv`).

## Data check
- 45 of 45 rows present; IDs and issue numbers match the hidden key exactly; every label is a valid codebook value.
- **Only one annotator (Demitri) filled in labels.** The Qiang columns are empty for all 45 rows, so inter-rater agreement
  (Cohen's kappa) cannot be computed yet.
- The verification sheet is an AI-assisted review done *after* seeing Demitri's labels, so it is an adjudication, not a second
  independent annotation. Result: 27 supported, 7 evidence corrections with labels kept, 4 label changes, 7 needing adjudication.
- Label changes: A01 #14047 mixed->rust, A31 #14743 mixed->rust (Python side was only tests), A21 #13644 wrong_behavior->crash
  (PanicException), A19 #6645 wrong_behavior->not_a_bug (maintainers explained intended behavior).
- Needs adjudication (mostly language -> unclear): A02 #10780, A03 #11243, A05 #12997, A22 #12165, A29 #12345, A32 #9764, A40 #15655.
- The review flags "14 records before 2022-01-01" against a "2022-01-01 to 2026-10-14 study window". That is not our design: the
  pre-Rust group is meant to be 2020-02 to 2022-02. These rows are valid for this study.
- Codebook gaps the review exposed: (1) which language to give a `not_a_bug` issue; (2) whether Python test changes make a Rust fix `mixed`
  (the review says no). Worth agreeing on both before the second annotator starts.

## Results (n = 15 per period; Demitri labels, verified labels in brackets where different)

Rust involvement (rust or mixed):
| | pre-Rust 2020-22 | early Rust 2022-24 | Rust-heavy 2024-26 |
|---|---|---|---|
| rust | 0 | 0 | 2 [4] |
| mixed | 0 | 0 | 5 [3] |
| python | 15 | 14 [11] | 6 [5] |
| unclear | 0 | 1 [4] | 2 [3] |

Bug type:
| | pre-Rust | early Rust | Rust-heavy |
|---|---|---|---|
| crash | 1 | 3 | 4 |
| wrong_behavior | 9 [8] | 3 | 7 [6] |
| not_a_bug | 1 [2] | 5 [4] | 2 |
| documentation | 1 | 2 | 1 |
| environment | 2 | 1 | 1 [2] |
| performance | 1 | 1 [2] | 0 |

Findings:
1. **Rust bugs appear only in the Rust-heavy period**: 7 of 15 (47%) vs 0 of 15 before (Fisher p = 0.006, same with either label set).
   The early-Rust period (2022-24) looks like pre-Rust: no Rust bugs at all. This matches the PR data (only 2-4% of bug fixes touched Rust then).
2. The 7 Rust-related bugs are mostly logic errors, not memory-safety problems: 3 wrong_behavior (missing equality branch, target checks),
   2 crashes (Rust panics surfacing in Python/C API), 1 environment (rust-numpy dependency bump), 1 not_a_bug.
   Several are Python/Rust boundary issues (a Rust-backed object misbehaving when used from Python).
3. Crashes rise from 1 to 3 to 4 of 15, but this is not significant at n = 15 (p = 0.33).
4. The early-Rust period has fewer wrong_behavior bugs (3 vs 9, p = 0.06) and more not_a_bug reports (5 vs 1); suggestive at best.
5. `unclear` language grows in later periods (0 -> 4 -> 3 with verified labels), mainly because recent issues have less resolution or no fix PR.

## Caveats
- 15 issues per group is a pilot: only very large differences (like finding 1) can be detected.
- Finding 1 partly follows from the definition: Rust bugs cannot exist before Rust code. The meaningful question is the *share* of the
  Rust-heavy bug burden that is Rust-related (~47%, roughly matching the ~40-60% of fix PRs touching Rust in 2025-26) and what kinds they are.
- One annotator plus a non-blind review; the second independent annotation is needed before reporting.
