<!-- markdownlint-disable MD013 -- table rows cannot wrap at 80 characters, and each paragraph stays on one line of source -->

# ADR-0002: Read another context's data only through read-only views

## Overview

This record fixes how one bounded context reads the data of another: through read-only views whose data structures live in the shared kernel. Ruling R11 of the context map took option 2 ([D-1038](../decisions.md#technology-of-the-modules)). The import checker of [D-1039](../decisions.md#technology-of-the-modules) enforces it, and [D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) says which file each view reads.

## Background

Codes cite their sources. The following list gives each kind of code that this page uses:

- D-nnnn: a decision of the decision history, cited with its reason in words.
- Sn or Cn of a decision: a numbered point inside that decision, such as S5 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) or C52 of [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026).
- Rn: a ruling of the context map, prepared with its options for the project lead.
- Ln: a relation of the context map.

The following table defines each term this page relies on:

| Term | Definition | Example |
|---|---|---|
| read-only view | The part of a module's data that it offers the other modules to read, from its file opened read-only. | Publication and analysis reads the Field register's deployments through a view and never writes them. |
| shared kernel | A small model that two or more bounded contexts build against together, kept to what crosses their boundaries (Learning Domain-Driven Design, Ch. 4). | The kernel holds the record envelope, the verdict, the typed identifiers and the read-only views. |
| record envelope | The eight fields that wrap each record in a record file ([D-580](../decisions.md#records-and-trust), [D-953](../decisions.md#records-and-trust)). | An answer record travels in one envelope. |
| import-linter | A static-analysis tool that checks the allowed directions of imports between modules (C14 of [D-1066](../decisions.md#rules-of-the-code), [D-1047](../decisions.md#rules-of-the-code)). | It fails the check when Annotation imports the code of Media instead of a view. |

## Status

Accepted from Claude's recommendation. The project lead may reopen it.

## Context

Ruling R11 of the context map asked how a context may read data that another context owns. Relations L1 to L17 of the map name the shared kernel as their pattern.

## Decision

Each context offers its data to the others as read-only views. The data structures of the views sit in the shared kernel beside the record envelope. The import checker of [D-1039](../decisions.md#technology-of-the-modules) refuses any other read.

## Consequences

The kernel gains one view for each read. The engine of Publication and analysis reads only those views. A change to a view runs the integration tests of every context that reads it.

## Governance

The import checker enforces the rule on every change ([D-1039](../decisions.md#technology-of-the-modules)). The integration tests of the readers of a view run when the view changes. The project lead may reopen the decision.

## Notes

[D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) adds that each module's views read from its SQLite file opened read-only ([ADR-0021](0021-one-sqlite-file-per-module.md)). [D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) repeats the rule for events: a module still reads another's data only through its views ([ADR-0020](0020-the-record-is-the-event.md)). The record envelope is defined in the glossary entries of the record file and the seal of a record.
