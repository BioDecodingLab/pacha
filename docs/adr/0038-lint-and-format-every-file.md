<!-- markdownlint-disable MD013 -- table rows cannot wrap at 80 characters, and each paragraph stays on one line of source -->

# ADR-0038: Lint and format every file before it is committed

## Overview

This record requires every file to be linted and formatted before it is committed, and names the tools for each kind of file. [D-1105](../decisions.md#rules-of-the-code) sets it. The page also makes every text that a person reads follow channel 2 of the writing directive.

## Background

Codes cite their sources. The following list gives each kind of code that this page uses:

- D-nnnn: a decision of the decision history, cited with its reason in words.
- Sn or Cn of a decision: a numbered point inside that decision, such as S5 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) or C52 of [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026).

The following table defines each term this page relies on:

| Term | Definition | Example |
|---|---|---|
| Ruff | The Python linter and formatter; its complexity rule replaces mccabe ([D-1051](../decisions.md#technology-of-the-modules), section 2 of the coding rules). | It reports a function that is too complex. |
| mypy | The static type checker for Python, run in strict mode ([D-1047](../decisions.md#rules-of-the-code)). | It refuses a value without a declared type. |
| import-linter | A static-analysis tool that checks the allowed directions of imports between modules (C14 of [D-1066](../decisions.md#rules-of-the-code)). | It refuses an import across modules. |
| tsc | The TypeScript compiler, run with `--noEmit` in strict mode (section 2 of the coding rules). | It checks the types of the window's code. |
| ESLint | The checker of TypeScript and React code, with typescript-eslint (strict, type-checked), react-hooks and jsx-a11y (strict) (section 2 of the coding rules). | jsx-a11y flags a button without an accessible name. |
| Prettier | The formatter of TypeScript code ([D-1105](../decisions.md#rules-of-the-code)). | It sets one layout for every file. |
| rustfmt and clippy | The formatter of Rust code and its checker, with warnings denied (section 2 of the coding rules). | clippy fails the build on a warning. |
| Vale | The prose checker for `docs/`, with rules taken from the banned list of the writing directive (section 2 of the coding rules). | It flags a hype word in a page. |
| markdownlint | The checker of the Markdown files ([D-1105](../decisions.md#rules-of-the-code)). | It runs on every page of `docs/`. |
| commitlint | The checker of commit messages for Conventional Commits (C6, C21). | It refuses a commit title without a type. |
| gitleaks | The scanner that guards against secrets in the repository ([D-1105](../decisions.md#rules-of-the-code), C22). | It stops a key before the commit. |
| pre-commit | The tool that runs the static checks before each commit ([D-1047](../decisions.md#rules-of-the-code)). | A failing file never leaves the agent's machine. |

## Status

Accepted. The project lead made this decision.

## Context

The project lead asked that every file pass a linter and a formatter before it is committed. He also asked that every text a person reads follow the writing directive.

## Decision

Every file is linted and formatted before it is committed, and every text a person reads follows channel 2 of the writing directive. The following table gives the tools by kind of file:

| Kind of file | Tools |
|---|---|
| Python | Ruff, mypy in strict mode and import-linter |
| TypeScript | tsc, ESLint with its strict type-checked rules, react-hooks and jsx-a11y, and Prettier |
| Rust | rustfmt and clippy |
| Prose and history | Vale, markdownlint and commitlint |
| Secrets | gitleaks |

A text that breaks the directive fails review as a failing test does, and the Robust Python practices of [D-1066](../decisions.md#rules-of-the-code) are mandatory.

## Consequences

pre-commit runs on the agents' machine the same checks that GitHub runs on each pull request, so a failing file never reaches review.

## Governance

No check is silenced without a reason in words on the same line: a bare `# noqa`, `# type: ignore`, `// eslint-disable` or `#[allow(...)]` fails review (section 2 of the coding rules). No agent skips a hook ([D-1103](../decisions.md#repository-release-and-documents)). The project's own checks protect main ([D-1103](../decisions.md#repository-release-and-documents)), and since 1 December 2026 a ruleset on main also refuses any merge without the status pacha/checks ([ADR-0044](0044-make-the-repository-public.md)).

## Notes

[D-1105](../decisions.md#rules-of-the-code) names neither Pylint nor Bandit, which [D-1047](../decisions.md#rules-of-the-code) listed for Python ([ADR-0011](0011-build-a-safety-net-of-static-checks-and-tests.md)). [D-1051](../decisions.md#technology-of-the-modules) replaced mccabe with the complexity rule of Ruff ([ADR-0015](0015-every-dependency-well-maintained.md)). [D-1063](../decisions.md#rules-of-the-code) made the writing directive mandatory for comments and documents ([ADR-0026](0026-comments-state-their-reason-and-cite-the-adr.md)).
