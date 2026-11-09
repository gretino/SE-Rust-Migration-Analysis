"""Shared settings for the before/after Rust migration analysis."""
import pandas as pd

# First Rust code in Qiskit: PR #7658 "Implement multithreaded stochastic swap in rust",
# merged 2022-02-28 21:49:54 UTC (commit ccc371f8f). First release with Rust: 0.20.0 (2022-03-31).
RUST_START = pd.Timestamp("2022-02-28 21:49:54", tz="UTC")

# Primary window length on each side of RUST_START, plus sensitivity checks.
WINDOW_YEARS = 2
SENSITIVITY_YEARS = [1, 2, 3]

SEED = 42
SAMPLE_PER_PERIOD = 15

DATA = "data/processed"
OUT = "analysis"


def window(years=WINDOW_YEARS):
    off = pd.DateOffset(years=years)
    return RUST_START - off, RUST_START, RUST_START + off


# Start of the Rust-heavy phase: Qiskit 1.0.0 release (2024-02-15). Share of merged PRs touching Rust
# rises from ~7-9% (2022-2023) to 17% (2024H1), 39% (2024H2) and ~60% (2025H2 onward).
RUST_HEAVY_START = pd.Timestamp("2024-02-15 20:42:34", tz="UTC")
