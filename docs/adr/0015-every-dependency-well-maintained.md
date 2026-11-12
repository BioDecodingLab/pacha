<!-- markdownlint-disable MD013 -- table rows cannot wrap at 80 characters, and each paragraph stays on one line of source -->

# ADR-0015: Accept only well-maintained dependencies

## Overview

This record requires every dependency of PACHA to have a release in the last twelve months, and names the four choices that changed because of it. [D-1051](../decisions.md#technology-of-the-modules) sets the rule under the project lead's rule on maintenance. The page amends [D-1037](../decisions.md#the-model-and-how-it-is-reviewed), [D-1047](../decisions.md#rules-of-the-code) and [D-1050](../decisions.md#technology-of-the-modules).

## Background

Codes cite their sources. The following list gives each kind of code that this page uses:

- D-nnnn: a decision of the decision history, cited with its reason in words.

The following table defines each term this page relies on:

| Term | Definition | Example |
|---|---|---|
| well-maintained dependency | A dependency with a release in the last twelve months, as PyPI, npm and crates.io showed on 10 November 2026 ([D-1051](../decisions.md#technology-of-the-modules)). | The rclone release v1.76.0 of 6 November 2026 meets the rule. |
| PyPI, npm and crates.io | The public registries of Python, JavaScript and Rust packages ([D-1051](../decisions.md#technology-of-the-modules)). | A Python library is checked on PyPI. |
| pytest-bdd | The runner that executes the Gherkin files inside pytest, in place of behave ([D-1051](../decisions.md#technology-of-the-modules)). | A scenario runs as a pytest test. |
| behave | The runner that [D-1047](../decisions.md#rules-of-the-code) named for the Gherkin files; its last release dates from 4 September 2025 ([D-1051](../decisions.md#technology-of-the-modules)). | PACHA no longer uses it. |
| mccabe | The complexity checker that [D-1047](../decisions.md#rules-of-the-code) named; its last release dates from January 2022 ([D-1051](../decisions.md#technology-of-the-modules)). | The complexity rule of Ruff replaces it. |
| XlsxWriter | The library that writes the spreadsheets, in place of openpyxl, because PACHA only writes them ([D-676](../decisions.md#privacy-and-storage), [D-1051](../decisions.md#technology-of-the-modules)). | An export writes one spreadsheet. |
| requests | The library that makes PACHA's own HTTP calls, in place of httpx ([D-1051](../decisions.md#technology-of-the-modules)). | The core downloads a public model with requests. |
| httpx | The HTTP library whose last stable release dates from December 2024; it stays only as the test client of FastAPI ([D-1051](../decisions.md#technology-of-the-modules)). | A test calls the local API through httpx. |

## Status

Accepted from Claude's recommendation, under the project lead's rule that PACHA's repositories be well maintained. The project lead may reopen it. This decision amends [D-1037](../decisions.md#the-model-and-how-it-is-reviewed), [D-1047](../decisions.md#rules-of-the-code) and [D-1050](../decisions.md#technology-of-the-modules).

## Context

[D-1037](../decisions.md#the-model-and-how-it-is-reviewed), [D-1047](../decisions.md#rules-of-the-code) and [D-1050](../decisions.md#technology-of-the-modules) chose many libraries. The registries showed on 10 November 2026 which of them had no recent release.

## Decision

Every dependency of PACHA must be well maintained: a release in the last twelve months. Four choices change:

- pytest-bdd runs the Gherkin files in place of behave, whose last release dates from 4 September 2025.
- The complexity rule of Ruff replaces mccabe, whose last release dates from January 2022.
- XlsxWriter writes the spreadsheets in place of openpyxl, whose last release dates from June 2024. PACHA only writes spreadsheets ([D-676](../decisions.md#privacy-and-storage)).
- requests makes PACHA's own HTTP calls in place of httpx, whose last stable release dates from December 2024. httpx stays only as the test client of FastAPI.

## Consequences

The Gherkin files are those of [D-1047](../decisions.md#rules-of-the-code), written in the language Robust Python teaches. Only the runner changes, and it runs inside pytest, so mutation testing and coverage count the acceptance tests too. The library quickxorhash had no release since 2022 and left with [D-1046](../decisions.md#technology-of-the-modules). QuickXorHash is written in PACHA's Rust code and checked against the hashes OneDrive reports for the same files. keyring stays and is watched, with one release in twelve months. Every other dependency had a release in the last twelve months. PACHA's own repository is kept to the same standard.

## Governance

The pull request that adds a dependency states its last release date (section 2 of the coding rules). pip-audit, cargo-deny and pip-licenses check the dependencies ([D-1047](../decisions.md#rules-of-the-code)). The project lead may reopen the decision.

## Notes

The rule applies to Python, npm and Rust packages alike. keyring stays under watch because it has one release in twelve months. [D-1046](../decisions.md#technology-of-the-modules) explains why quickxorhash left the list ([ADR-0010](0010-rust-implements-three-loops.md)).
