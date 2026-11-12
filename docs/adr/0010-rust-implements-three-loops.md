<!-- markdownlint-disable MD013 -- table rows cannot wrap at 80 characters, and each paragraph stays on one line of source -->

# ADR-0010: Implement three loops in Rust and call them from Python

## Overview

This record adds Rust to a Python code base for three loops: the check of a record file, the consensus vote and the digests of media files. Python calls them through PyO3. [D-1046](../decisions.md#technology-of-the-modules) amends [D-1042](../decisions.md#phase-3-domain-modelling-november-2026) and [D-1037](../decisions.md#the-model-and-how-it-is-reviewed), and [D-1051](../decisions.md#technology-of-the-modules) settles the library for the digests.

## Background

Codes cite their sources. The following list gives each kind of code that this page uses:

- D-nnnn: a decision of the decision history, cited with its reason in words.
- TC-n: a technical constraint, fixed in advance about the technology or the way the software runs.

The following table defines each term this page relies on:

| Term | Definition | Example |
|---|---|---|
| Rust crate | The package that holds PACHA's Rust code; PACHA keeps one ([D-1046](../decisions.md#technology-of-the-modules)). | The crate holds the three loops. |
| PyO3 | The bridge through which Python calls the Rust code ([D-1046](../decisions.md#technology-of-the-modules)). | The core calls the consensus vote through PyO3. |
| maturin | The tool that builds the crate into one package per system ([D-1046](../decisions.md#technology-of-the-modules)). | One package per operating system carries the crate. |
| record file | A JSON Lines file of records that a computer signs with its key and two time-stamp authorities stamp; it is uploaded once and never changed ([D-581](../decisions.md#records-and-trust)). | A new computer checks every record file it receives. |
| consensus rule | The weighted vote on the answers to a field, which makes the field Final when its leading option leads far enough and at least three people agree ([D-272](../decisions.md#consensus-and-review), TC-12). | The vote adds the points of every answer to a field. |
| digest | A hash computed over the bytes of a file ([D-1046](../decisions.md#technology-of-the-modules), [D-1051](../decisions.md#technology-of-the-modules)). | Media computes a digest of each file it imports. |
| Rust tests | cargo test, proptest, cargo-fuzz and cargo-mutants, the tests that [D-1046](../decisions.md#technology-of-the-modules) names for the Rust code. | A property test runs the vote on random answers. |

## Status

Accepted. This decision amends [D-1042](../decisions.md#phase-3-domain-modelling-november-2026) and [D-1037](../decisions.md#the-model-and-how-it-is-reviewed).

## Context

[D-1042](../decisions.md#phase-3-domain-modelling-november-2026) kept Python everywhere until a measurement failed. [D-1046](../decisions.md#technology-of-the-modules) chooses Rust for three loops, for speed, without waiting for that measurement.

## Decision

PACHA is written in Python, and Rust implements three loops from the start:

- the check of a record file in Synchronisation and membership;
- the consensus vote in Annotation;
- the digests of media files in Media.

Python calls them through PyO3. Each rule exists once, so no Python copy of a Rust function is kept. The Rust code never opens the database: it takes bytes and arrays and returns arrays.

```mermaid
flowchart LR
    PY["Python core"] -->|"bytes and arrays, through PyO3"| RS["Rust crate"]
    RS -->|"arrays"| PY
    RS --- L1["Record-file check"]
    RS --- L2["Consensus vote"]
    RS --- L3["Media digests"]
    DB[("SQLite files")] -. "never opened by Rust" .- RS
```

## Consequences

The three loops are Rust from the first day, and every other part waits for the measurement of the first week, as [D-1042](../decisions.md#phase-3-domain-modelling-november-2026) says. One crate holds the three, and maturin builds it into one package per system. The digests of the Rust code replace the library quickxorhash. The Rust code has its own tests.

## Governance

The Rust tests run on every change, with rustfmt and clippy with warnings denied ([D-1046](../decisions.md#technology-of-the-modules), [D-1105](../decisions.md#rules-of-the-code)). The rule that Rust never opens a database binds the models worker too ([D-1058](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)).

## Notes

[D-1051](../decisions.md#technology-of-the-modules) records the reason for the digests: quickxorhash has had no release since 2022, so QuickXorHash is written in PACHA's Rust code and checked against the hashes OneDrive reports for the same files ([ADR-0015](0015-every-dependency-well-maintained.md)). [D-1042](../decisions.md#phase-3-domain-modelling-november-2026) holds the measurement rule ([ADR-0006](0006-build-every-context-in-python-first.md)).
