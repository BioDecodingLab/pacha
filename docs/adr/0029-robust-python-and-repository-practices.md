<!-- markdownlint-disable MD013 -- table rows cannot wrap at 80 characters, and each paragraph stays on one line of source -->

# ADR-0029: Follow twenty practices of Robust Python and of the repository

## Overview

This record holds twenty points, C7 to C26, that Claude settled for the code and the repository. Twelve apply Robust Python (C7 to C18), and eight shape the repository (C19 to C26). [D-1066](../decisions.md#rules-of-the-code) sets them, each reopenable by its number, and [D-1105](../decisions.md#rules-of-the-code) makes the Robust Python practices mandatory.

## Background

Codes cite their sources. The following list gives each kind of code that this page uses:

- D-nnnn: a decision of the decision history, cited with its reason in words.
- Sn or Cn of a decision: a numbered point inside that decision, such as S5 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) or C52 of [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026).
- Cnn of the conceptual model: a concept, such as C38 for NotPublicMark.

The following table defines each term this page relies on:

| Term | Definition | Example |
|---|---|---|
| NewType | A Python type that gives a base type a new name, so a type checker refuses one kind of identifier where another belongs (Robust Python, Ch. 4). | BatchId = NewType("BatchId", str) keeps a batch's identifier out of a parameter that takes a PersonId. |
| enumeration | A type whose values form a closed list, written in Python as an Enum (Robust Python, Ch. 8). | DeploymentState holds the four states of a deployment. |
| data class | A Python class, marked @dataclass, that holds a record of named fields (Robust Python, Ch. 9). | A frozen data class holds a plain value. |
| invariant | A rule about a context's data that holds at all times, which the context that owns the data guards. | A class guards a rule that its constructor checks. |
| with block | The Python block that closes or undoes a resource when it ends (C10 of [D-1066](../decisions.md#rules-of-the-code)). | A with block closes a file. |
| composition | Building a class from the objects it holds, and using inheritance only where the child can replace its parent everywhere (C11 of [D-1066](../decisions.md#rules-of-the-code)). | A service holds a repository object instead of inheriting from it. |
| protocol | The interface that an outside service gets, so that tests plug in fakes (C12 of [D-1066](../decisions.md#rules-of-the-code)). | A fake time-stamp authority replaces the real one in a test. |
| import-linter | A static-analysis tool that checks the allowed directions of imports between modules (C14 of [D-1066](../decisions.md#rules-of-the-code)). | It refuses an import across modules. |
| event bus | A component that hands each new event to the parts that subscribe to its type, so the part that writes the event does not know who listens. | The bus of [D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) is built as the book's simple events (C16). |
| Strategy and Template Method | The Strategy pattern serves what varies, and the Template Method pattern serves fixed sequences (C17 of [D-1066](../decisions.md#rules-of-the-code)). | A rule that varies by organisation is a strategy. |
| trunk-based development | A way of working in which every change reaches one main branch soon, through a short branch (C20 of [D-1066](../decisions.md#rules-of-the-code)). | A branch lives for one task and merges by pull request when every check passes. |
| Semantic Versioning | A numbering of versions as major.minor.patch, in which the part that grows says whether a version breaks, extends or only fixes what came before (C24 of [D-1066](../decisions.md#rules-of-the-code)). | Version 1.3.0 adds a feature that 1.2.4 lacked, and its version tag builds the installers and a release. |

## Status

Accepted from Claude's recommendation. The project lead may reopen any point.

## Context

[D-1063](../decisions.md#rules-of-the-code) left open which practices of Robust Python the code follows. Claude listed them in the first two rounds of the coding talk, and each practice cites its chapter.

## Decision

The following table gives the practices of Robust Python, C7 to C18:

| Point | Rule | Source |
|---|---|---|
| C7 | A type of its own for each kind of identifier, and an empty value only where none is a real case. | Robust Python, Ch. 4 |
| C8 | Enumerations for fixed lists of values and immutable data classes for plain values. | Ch. 8 and 9 |
| C9 | A class only to protect a rule that must always hold, which its constructor checks. | Ch. 10 |
| C10 | Interfaces easy to use correctly, a with block for whatever must be closed or undone, and each module's README written before its code. | Ch. 11 |
| C11 | Composition over inheritance, with inheritance only where the child can replace its parent everywhere. | Ch. 12 |
| C12 | A protocol for each outside service a module uses, so that tests plug in fakes. | Ch. 13 |
| C13 | Extension by a new class and one line in a table, without editing working code. | Ch. 15 |
| C14 | The allowed directions between modules checked by import-linter, and a required order forced by the structure of the code. | Ch. 16 |
| C15 | Retries, timing, logging and progress kept apart from the business rules. | Ch. 17 |
| C16 | The event bus of [D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) built as the book's simple events. | Ch. 18 |
| C17 | The Strategy pattern for what varies and the Template Method pattern for fixed sequences, with no outside code loaded at run time. | Ch. 19 |
| C18 | Tests that arrange, act, assert and clean up. | Ch. 21 |

The following table gives the points of the repository, C19 to C26:

| Point | Rule |
|---|---|
| C19 | One repository for the window, the core, the worker, the Rust code, the job kit, the documents and the ADRs. |
| C20 | Trunk-based development, with short branches merged by pull request when every check passes. |
| C21 | No direct pushes to the main branch, and one Conventional Commit per pull request. |
| C22 | Nothing private enters, checked by a secret scanner and a list of forbidden paths before every commit and in CI. |
| C23 | No model weights or real media in the repository. |
| C24 | Semantic Versioning, with a version tag that builds the installers and a release. |
| C25 | The files of a serious open-source project before the repository goes public. |
| C26 | Two-factor sign-in for every account that can change the code, and keys only in GitHub's encrypted secrets. |

## Consequences

C22 keeps the Word and draw.io files of Drive out of the repository, while [D-1067](../decisions.md#repository-release-and-documents) brings concise versions of the important deliverables into `docs/`. [D-1069](../decisions.md#repository-release-and-documents) later brought the decision records into `docs/` too. The coding agents receive these points with their briefs, and the reviewing agent checks the code against them.

## Governance

The practices of Robust Python are mandatory ([D-1105](../decisions.md#rules-of-the-code)). import-linter enforces C14. gitleaks and the list of forbidden paths enforce C22 ([D-1105](../decisions.md#rules-of-the-code), section 2 of the coding rules). commitlint enforces the Conventional Commits of C6 and C21. The project lead may reopen any point by its number.

## Notes

[D-1084](../decisions.md#repository-release-and-documents) adds that no branch is ever deleted, and [D-1104](../decisions.md#repository-release-and-documents) builds every installer on GitHub's machines. The numbers C1 to C6 belong to [D-1063](../decisions.md#rules-of-the-code) ([ADR-0026](0026-comments-state-their-reason-and-cite-the-adr.md)).
