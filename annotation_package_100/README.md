For each of the 100 issues in the `annotate` sheet, fill in the two yellow columns,
`rust_relation` and `category`, by choosing from the dropdowns. Open the issue link and any fix PR to decide.
Rows A01 to A45 already have `rust_relation` from the first round, so they only need `category`.
The annotator fills in the sheet first; the checker then reviews a copy and changes any label they disagree with.

rust_relation:
- `rust`: Bug is in Rust code.
- `python`: Bug is in Python code.
- `mixed`: Bug involves both Rust and Python.
- `unclear`: Can't tell.

category:
- `functional`: A feature or logic doesn't work as intended.
- `memory`: Memory leak, high memory use, memory corruption or segfault.
- `build_dependency`: Build, packaging, platform or third-party dependency problem.
- `other`: Anything else: docs, numerical precision, concurrency, not a bug.
