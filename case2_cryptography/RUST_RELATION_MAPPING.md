# rust_relation mapping for pyca/cryptography

The Qiskit codebook has four `rust_relation` values and no value for C. cryptography has a third layer
(CFFI bindings and C glue over OpenSSL), so C-related bugs are mapped onto the same four values. This keeps the
labels comparable with the Qiskit results.

| Where the defect originates | rust_relation | Why |
|---|---|---|
| Project Rust code (`src/rust/`), including Rust calling OpenSSL through `rust-openssl` | `rust` | The faulty logic is in Rust |
| Project Python code (`src/cryptography/`) | `python` | Non-Rust project code |
| Project CFFI bindings or C glue (`src/_cffi_src/`) | `python` | Project-owned legacy non-Rust layer, the code Rust is replacing |
| Python and Rust logic together, or a Rust-backed object misbehaving only through Python | `mixed` | Crosses the language boundary |
| Rust toolchain or Cargo requirement breaking installation of the Python package | `mixed` | Same rule as the Qiskit codebook |
| Upstream OpenSSL, LibreSSL, BoringSSL or AWS-LC defect | `unclear` | Not in the project's own code |
| User's system library, platform, CI or other third-party package | `unclear` | Not in the project's own code |
| No fix and no evidence locating the fault | `unclear` | Same rule as the Qiskit codebook |

The fix PR counts stay `.rs`, `.py` and other, as in the Qiskit data. C files therefore count as other, and CFFI
binding files under `src/_cffi_src/` that end in `.py` count as Python.
