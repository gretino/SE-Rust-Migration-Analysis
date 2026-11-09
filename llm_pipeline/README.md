# LLM annotation pipeline

Copy this folder to the machine that runs the model. Nothing else from the repository is needed.

| File | What it is |
| --- | --- |
| `inputs_sample100.jsonl` | The 100 hand-annotated Qiskit issues, used to check the model against people |
| `inputs_all.jsonl` | All 2,353 non-bot bug issues in the three periods: Qiskit 1,879, Cirq 474 (17 opened in late February 2024 belong to two overlapping periods) |
| `llm_annotate.py` | Sends each issue to the model and saves its labels. Standard library only |
| `evaluate.py` | Compares the model's labels with the hand annotations (needs pandas, openpyxl) |
| `analyze.py` | Counts and shares of each label by repo and period (needs pandas) |

Each input line holds the issue's title, labels, state, the first 4,000 characters of its body, up to six
non-bot comments, and the linked fix PRs with how many Rust, Python and other files they changed.
Prompts are at most about 3,000 tokens, so an 8k context window is enough.

## 1. Set up a model
With [Ollama](https://ollama.com): install it, then `ollama pull <model>` (for example `qwen2.5:14b` or `llama3.1:8b`).
Any OpenAI-compatible server (LM Studio, llama.cpp server, vLLM) also works with `--api openai --base-url ...`.

## 2. Check the model on the 100 sample issues
```
python llm_annotate.py --input inputs_sample100.jsonl --model qwen2.5:14b --limit 5   # quick test
python llm_annotate.py --input inputs_sample100.jsonl --model qwen2.5:14b
python evaluate.py --llm labels_sample100_qwen2.5_14b.csv --human annotation_sheet_100_checked.xlsx
```
`evaluate.py` prints agreement and Cohen's kappa for each label between the checked hand labels and the model.
Put the returned sheet next to it. Pass both the annotated and the checked sheet to also see how much the checker
changed (`--human annotation_sheet_100_annotated.xlsx annotation_sheet_100_checked.xlsx`).
Use a label for the large run only if the model's kappa is about 0.6 or higher. Try another model or adjust `SYSTEM_PROMPT` in `llm_annotate.py` if not.

## 3. Label everything
```
python llm_annotate.py --input inputs_all.jsonl --model qwen2.5:14b
python analyze.py --llm labels_all_qwen2.5_14b.csv
```
Results are saved after every issue. If the run stops, run the same command again and it continues;
issues that failed (bad JSON, timeout) are retried on the next run. `analyze.py` writes `landscape_<model>.csv`.

## Options for llm_annotate.py
| Option | Default | Meaning |
| --- | --- | --- |
| `--model` | required | Model name as the server knows it |
| `--api` | `ollama` | `ollama` or `openai` |
| `--base-url` | `http://localhost:11434` / `http://localhost:1234/v1` | Server address |
| `--num-ctx` | 8192 | Ollama context window |
| `--temperature` | 0 | Keep 0 for reproducible labels |
| `--limit` | all | Only the first N issues |
| `--output` | `labels_<input>_<model>.jsonl` | Results file (a `.csv` with the same name is written too) |

For Cirq, `rust_relation` is always set to `python`, since Cirq has no Rust.
