<!-- markdownlint-disable MD013 -- table rows cannot wrap at 80 characters, and each paragraph stays on one line of source -->

# PACHA's Rust loops

This crate holds the three loops that Rust implements for the Python core: the check of a record file for Synchronisation and membership, the consensus vote for Annotation and the digests of a media file for Media ([ADR-0010](../docs/adr/0010-rust-implements-three-loops.md)). The loops never open a database: they take bytes and arrays and return arrays. maturin builds the crate into the Python package `pacha_loops`, which `uv sync` installs in the core's environment. The media digests have their body; the record-file check and the consensus vote raise `NotImplementedError` until their module's task writes them.

The following commands run from the repository's root:

| Command | What it does |
| --- | --- |
| `uv sync` | Builds the wheel with maturin and installs it in `.venv`. |
| `cargo test --manifest-path rust/Cargo.toml` | Runs the unit and property tests, without Python. |
| `cargo clippy --manifest-path rust/Cargo.toml --all-targets --all-features -- -D warnings` | Lints the loops and their Python binding. |
| `cargo deny --manifest-path rust/Cargo.toml check` | Checks flaws, licences, banned crates and sources. |
| `bash scripts/check.sh` | Runs every pull-request check, the Rust ones included. |

[docs/repository-layout.md](../docs/repository-layout.md) describes each file, the pull-request checks and the nightly run.
