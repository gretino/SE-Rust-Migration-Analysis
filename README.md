# SE Rust Migration Analysis

Data collection for a study on whether bug reports change when a Python project
moves to Rust. We collect every issue, pull request and comment from
[Qiskit/qiskit](https://github.com/Qiskit/qiskit), which adopted Rust in 2022, and
[quantumlib/Cirq](https://github.com/quantumlib/Cirq), which has no Rust and serves as a control group.
The snapshot cutoff is 2026-10-23.

## Running the collector

Requirements: Python 3.9+ (standard library only) and a GitHub token. The GraphQL API
does not accept anonymous requests.

1. Create a token at https://github.com/settings/tokens. A fine-grained token with
   "Public repositories (read-only)" access and no other permissions is enough.
2. Run the collector from this folder:

   ```
   set GITHUB_TOKEN=<your token>        # Windows cmd
   $env:GITHUB_TOKEN="<your token>"     # PowerShell
   python scripts/collect.py
   ```

   If the GitHub CLI is installed and logged in (`gh auth login`), you can skip the token.

The run prints its progress and should take a few hours. Most of that time is the
comment download and waiting on the API rate limit (5,000 requests per hour).
If the run stops, run the same command again and it resumes where it left off.
To rebuild the CSVs from the cached data without downloading again, run
`python scripts/collect.py --build-only`.

## Output

| File | Contents |
| --- | --- |
| `data/processed/items.csv` | One row per issue or PR, from both repos |
| `data/processed/comments.csv` | One row per comment, review or review comment |
| `data/processed/bug_items.csv` | Only the items with a bug label (`bug` in Qiskit, `kind/bug-report` in Cirq) |
| `data/processed/bug_comments.csv` | Comments on those bug items |
| `data/processed/labels.csv` | Every label in each repo, with usage counts and the bug flag |
| `data/processed/releases.csv` | Release tags and dates for both repos |
| `data/raw/` | Cached API responses (git-ignored) |

The columns are described in [docs/data_dictionary.md](docs/data_dictionary.md).

## Note on the later analysis code

The repository holds the code only. Collected data, LLM inputs and labels, annotation sheets,
adjudicated labels, results, slides and paper text stay on the analysis machine and are not committed.
Scripts that read them expect the files at the paths given below or in each script's docstring.

| Folder | What it does |
| --- | --- |
| `case2_pydantic/` | Second case study (pydantic v2, Rust core from 2023-06-30): collector, LLM-input builder, zero-shot 4-class prompt (`v6_zeroshot`), GPU job and landscape analysis |
| `case2_cryptography/` | The same pipeline for pyca/cryptography. It was prepared, then dropped because that repo rarely labels bugs |
| `data_fix_comments/` | Recovers Qiskit issue comments beyond GitHub's 30,000-item listing cap, which the original collector missed |
| `llm_pipeline/experiments/` | Prompt versions v3 to v5, few-shot example IDs, GPU jobs and scoring against the human labels |
| `analysis/llm_landscape.py`, `paper_sections/make_figures.py` | Landscape tables and the paper figures |

### Running the LLM jobs

The `run_*.sh` job scripts start a local vLLM server for Qwen3.5-9B and label the inputs. They `cd` to their own folder
and take machine-specific settings from the environment:

| Variable | Default | Meaning |
| --- | --- | --- |
| `PY_BIN` | folder of `python3` on `PATH` | Folder holding the `python` and `vllm` executables |
| `HF_HOME` | `~/.cache/huggingface` | Hugging Face cache with the model |
| `HF_HUB_OFFLINE` | `1` | Set to `0` to download the model on first use |
| `CUDA_HOME` | `/usr/local/cuda` | CUDA toolkit |
| `PORT` | different per script | Port for the vLLM server |

Thinking-mode runs (`:think`) send `enable_thinking: true` with temperature 0.6, top_p 0.95, seed 42 and at most
8,000 output tokens. Non-thinking runs use temperature 0 and JSON mode.

`case2_pydantic/scripts/run_collect.sh` reads the GitHub token from `GITHUB_TOKEN`, or from `~/.github_token` if that is unset.

### Annotation inputs

Annotator names are kept out of the code. The scripts that read the human annotation workbooks take their paths from
the environment or the command line:

- `llm_pipeline/experiments/score.py [sheet.xlsx]` or `ANNOTATION_SHEET`: the first annotator's 100-issue sheet.
- `scripts/analyze_annotations.py` and `scripts/build_annotation_100.py`: `ROUND1_SHEET` for the round-1 verification workbook.
  `ANNOTATOR_A_PREFIX` sets the column prefix of the first annotator's labels in it (default `Annotator A`).
