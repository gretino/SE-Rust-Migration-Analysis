## Columns in the `annotate` sheet
Grey columns are information, yellow columns are for you.

| Column | Meaning |
| --- | --- |
| `annotation_id` | Row id |
| `issue`, `url` | The GitHub issue and its link |
| `title`, `body_excerpt` | Issue title and start of its text |
| `created` | Date opened |
| `state`, `state_reason` | Open/closed; `completed` = fixed, `not_planned` = rejected |
| `labels` | GitHub labels |
| `fix_pr_urls` | PRs that fixed the issue |
| `fix_pr_touches_rust` | `True` if the fix changed Rust files |
| `rust_relation`, `bug_type` | **Your labels** (dropdowns) |
| `notes` | **Your notes**, for unclear cases |

## What to do
1. Make a copy of `annotation_sheet.xlsx` named `annotation_<yourname>.xlsx`.
2. For each row, open the `url`, read the issue and skim the discussion. If there is a fix PR, open it
   and look at the "Files changed" tab: which files were changed is the best evidence for `rust_relation`.
3. Choose one value for `rust_relation` and one for `bug_type` from the dropdowns.
4. Write a short note when the choice was not obvious.
5. Work independently. Do not discuss individual issues with the other annotator until both of you are done.
6. Send your file back when every row is filled. Expect about 3 to 5 minutes per issue.

## Labels
### rust_relation: where does the fault live?
- `rust`: Bug is in Rust code.
- `python`: Bug is in Python code.
- `mixed`: Bug involves both Rust and Python.
- `unclear`: Can't tell.

### bug_type: what kind of bug is it?
- `crash`: Errors out or crashes.
- `wrong_behavior`: Runs but does the wrong thing.
- `performance`: Too slow, too much memory, or non-optimal output.
- `environment`: Install, build, dependency or CI problem.
- `documentation`: Docs or messages are wrong or missing.
- `not_a_bug`: Feature request, question, or intended behavior.
