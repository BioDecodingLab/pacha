<!-- markdownlint-disable MD013 -- table rows cannot wrap at 80 characters, and each paragraph stays on one line of source -->

# ADR-0011: Build a safety net of static checks and tests

## Overview

This record lists the static checks and the test layers that every change passes, and says who writes and measures the tests. [D-1047](../decisions.md#rules-of-the-code) sets the layers. [D-1051](../decisions.md#technology-of-the-modules) changes two tools, and [D-1105](../decisions.md#rules-of-the-code) later names the tools that run before every commit.

## Background

Codes cite their sources. The following list gives each kind of code that this page uses:

- D-nnnn: a decision of the decision history, cited with its reason in words.
- Sn or Cn of a decision: a numbered point inside that decision, such as S5 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) or C52 of [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026).

The following table defines each term this page relies on:

| Term | Definition | Example |
|---|---|---|
| mypy | The static type checker, run in strict mode ([D-1047](../decisions.md#rules-of-the-code)). | It refuses a parameter that takes a PersonId when the caller passes a BatchId. |
| Pydantic 2 | The library that checks the data at every boundary of PACHA, in strict mode ([D-1047](../decisions.md#rules-of-the-code)). | A record that reaches the core with a wrong field type is refused. |
| import-linter | A static-analysis tool that checks the allowed directions of imports between modules (C14 of [D-1066](../decisions.md#rules-of-the-code), [D-1047](../decisions.md#rules-of-the-code)). | It fails the check when one module imports another's code. |
| Ruff | The Python linter and formatter; its complexity rule replaces mccabe ([D-1051](../decisions.md#technology-of-the-modules), section 2 of the coding rules). | A function over the complexity limit fails the check. |
| pytest | The runner of the Python tests ([D-1047](../decisions.md#rules-of-the-code)). | A unit test of one rule runs under pytest. |
| Hypothesis | The library for generative tests, whose inputs the tool generates ([D-1047](../decisions.md#rules-of-the-code)). | A generative test of the consensus vote draws random answers. |
| integration test | A test against the real SQLite, record files, rclone, media and models ([D-1047](../decisions.md#rules-of-the-code)). | A test imports a card from a real folder. |
| Gherkin | The plain-language format of the acceptance tests, written from the scenarios of the use cases ([D-1047](../decisions.md#rules-of-the-code)). | One scenario of a use case becomes one Gherkin scenario. |
| pytest-bdd | The runner that executes the Gherkin files inside pytest, in place of behave ([D-1051](../decisions.md#technology-of-the-modules)). | Mutation testing and coverage count the acceptance tests because they run inside pytest. |
| acceptance test | A Gherkin test run against the service layer ([D-1047](../decisions.md#rules-of-the-code)). | The scenario of a use case runs against the service layer, not the screens. |
| service layer | The layer of a module between its screens and its active records, through which each operation passes ([D-1050](../decisions.md#technology-of-the-modules)). | The acceptance tests call the service layer directly. |
| end-to-end test | A test of one journey of a feature from start to end; one exists for each feature ([D-1047](../decisions.md#rules-of-the-code)). The screens use Playwright with axe (section 2 of the coding rules). | A journey that imports media and annotates a batch runs in the window. |
| mutation testing | A check of the tests themselves, run with mutmut ([D-1047](../decisions.md#rules-of-the-code)). | A test suite that survives a changed line of code is too weak. |

## Status

Accepted. [D-1051](../decisions.md#technology-of-the-modules) amends it: pytest-bdd replaces behave, and the complexity rule of Ruff replaces mccabe.

## Context

PACHA needs a safety net that checks the code and the tests. [D-1047](../decisions.md#rules-of-the-code) draws it from Robust Python, Part IV, and from the test layers of Architecture Patterns with Python.

## Decision

PACHA runs the following checks and tests:

- Static analysis: mypy in strict mode, Pylint, mccabe, Bandit and import-linter.
- Unit tests with pytest and Hypothesis.
- Integration tests against the real SQLite, record files, rclone, media and models.
- Acceptance tests written in Gherkin from the scenarios of the use cases, run against the service layer (behave in [D-1047](../decisions.md#rules-of-the-code), pytest-bdd after [D-1051](../decisions.md#technology-of-the-modules)).
- End-to-end tests, one journey per feature.
- Benchmarks of the quality attributes with pytest-benchmark.
- The same tests on Windows, macOS and Linux.

Pydantic 2, in strict mode, checks the data at every boundary.

```mermaid
flowchart LR
    UC["Approved use cases"] --> QA["QA agent writes the Gherkin files"]
    QA --> RUN["pytest-bdd runs them inside pytest"]
    RUN --> SL["Service layer"]
```

## Consequences

The tests are checked too. A QA agent that never sees the code writes the Gherkin files from the approved use cases, and the coding agent may not change them. Each scenario carries its use case and flow as tags. Mutation testing (mutmut) and coverage (coverage.py) measure the tests, with coverage as a floor only. Generative testing runs with Hypothesis, its stateful tests and Schemathesis. Allure Report shows every run. pip-audit, cargo-deny and pip-licenses check the dependencies, and pre-commit runs the static checks before each commit. The scenarios of the use cases are the basis of the test cases.

## Governance

A failing check fails review ([D-1105](../decisions.md#rules-of-the-code)). The coding agent may not edit the Gherkin files. The tests run on Windows, Linux and macOS, with macOS in CI a few times a week, the pace that the private repository's free minutes set ([D-1065](../decisions.md#repository-release-and-documents)). The repository has been public since 1 December 2026, and those runs cost nothing ([ADR-0044](0044-make-the-repository-public.md)).

## Notes

[D-1051](../decisions.md#technology-of-the-modules) keeps the Gherkin files of this decision, written in the language Robust Python teaches, and changes only the runner ([ADR-0015](0015-every-dependency-well-maintained.md)). [D-1105](../decisions.md#rules-of-the-code) lists Ruff, mypy and import-linter as the Python checks and names neither Pylint nor Bandit, which this decision lists ([ADR-0038](0038-lint-and-format-every-file.md)). [D-1066](../decisions.md#rules-of-the-code) gives the rule for tests that arrange, act, assert and clean up (C18, [ADR-0029](0029-robust-python-and-repository-practices.md)).
