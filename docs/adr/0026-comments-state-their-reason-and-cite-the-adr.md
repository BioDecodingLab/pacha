<!-- markdownlint-disable MD013 -- table rows cannot wrap at 80 characters, and each paragraph stays on one line of source -->

# ADR-0026: Write every comment with its reason and cite the ADR

## Overview

This record requires every comment in PACHA's code to state its reason in words and to cite the ADR that keeps the history of the decision. It also makes the writing directive mandatory for every text a person reads, and holds the six coding points C1 to C6. [D-1063](../decisions.md#rules-of-the-code) sets it.

## Background

Codes cite their sources. The following list gives each kind of code that this page uses:

- D-nnnn: a decision of the decision history, cited with its reason in words.
- Sn or Cn of a decision: a numbered point inside that decision, such as S5 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) or C52 of [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026).

The following table defines each term this page relies on:

| Term | Definition | Example |
|---|---|---|
| architecture decision record (ADR) | A short record of one decision of the architecture, with its context, the decision and its consequences. | This page is one ADR. |
| docstring | The text at the head of a module, class or function that says what it is for; PACHA uses Google's format (C4 of [D-1063](../decisions.md#rules-of-the-code)). | A public function opens with a Google-style docstring. |
| writing directive, channel 2 | The part of the project lead's writing directive for technical writing: terms defined at first use, short common words, one clause of logic per sentence, the active voice, no hype, and an example where prose would stay vague ([D-1063](../decisions.md#rules-of-the-code)). | A commit message that states its reason in one active sentence follows it. |
| mypy | The static type checker, run in strict mode ([D-1047](../decisions.md#rules-of-the-code)). | It refuses a value without a declared type. |
| Pydantic 2 | The library that checks the data at every boundary of PACHA, in strict mode ([D-1047](../decisions.md#rules-of-the-code)). | A record with a wrong field type is refused. |
| data class | A Python class, marked @dataclass, that holds a record of named fields (Robust Python, Ch. 9). | A frozen data class holds a value that never changes. |
| Conventional Commits | The format of commit messages that commitlint checks (C6 of [D-1063](../decisions.md#rules-of-the-code), section 2 of the coding rules). | docs(adr): record the architecture decisions |

## Status

Accepted. This decision amends option 2 of the first coding round.

## Context

A developer who reads only the code needs to know why the code does what it does. The decision log stays private, so the repository keeps its own public ADRs for the decisions that the code enforces.

## Decision

Every comment in PACHA's code states its reason in words, so that a developer who reads only the code understands why the code does what it does, and it cites the ADR that keeps the history of that decision. The project lead's writing directive, in its channel for technical writing, is mandatory for comments, docstrings, documentation, ADRs and commit messages. The following six points stand, numbered C1 to C6 for the coding talk only:

| Point | Rule |
|---|---|
| C1 | Code, names, comments and commit messages are in English, with Spanish only in the screen-text files. |
| C2 | Names come from the conceptual model, under the rules of [D-1053](../decisions.md#the-model-and-how-it-is-reviewed). |
| C3 | Every value has a declared type, with mypy and Pydantic 2 in strict mode and immutable data classes inside the modules. |
| C4 | Comments say why and what must stay true, and every public module, class and function has a docstring in Google's format. |
| C5 | Formatting and checks run on every commit. |
| C6 | Commits follow Conventional Commits. |

## Consequences

A comment reads, for example, "Votes add whole millionths, so every computer reaches the same total (ADR-0008).", and never the reference alone. Head First Software Architecture, Ch. 3, gives the ADR its form. Each coding agent receives the directive with its brief, and a reviewing agent checks every comment and docstring against it.

## Governance

A text that breaks the directive fails review as a failing test does ([D-1105](../decisions.md#rules-of-the-code)). Vale checks the prose of `docs/` with rules taken from the banned list of the directive (section 2 of the coding rules). commitlint checks the commit messages.

## Notes

[D-1066](../decisions.md#rules-of-the-code) adds the practices C7 to C26 ([ADR-0029](0029-robust-python-and-repository-practices.md)). [D-1105](../decisions.md#rules-of-the-code) extends the directive to every text a person reads ([ADR-0038](0038-lint-and-format-every-file.md)). The ADR numbers of this folder follow the order of the decisions, so ADR-0008 records [D-1044](../decisions.md#technology-of-the-modules).
