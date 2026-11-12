<!-- markdownlint-disable MD013 -- table rows cannot wrap at 80 characters, and each paragraph stays on one line of source -->

# ADR-0021: Keep each module's data in a SQLite file that only it writes

## Overview

This record gives each module of the Python core its own SQLite file, which only that module writes. Other modules read it through views. [D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) sets the rule, with Head First Software Architecture as the reason. S2 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) adds how an update rebuilds a file.

## Background

Codes cite their sources. The following list gives each kind of code that this page uses:

- D-nnnn: a decision of the decision history, cited with its reason in words.
- Sn or Cn of a decision: a numbered point inside that decision, such as S5 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) or C52 of [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026).
- QA-n: a quality attribute of the ASR workbook.

The following table defines each term this page relies on:

| Term | Definition | Example |
|---|---|---|
| SQLite | The relational database that each module keeps in one file of its own ([D-265](../decisions.md#records-and-trust), [D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | The Field register keeps its read models in its own file. |
| read-only view | The part of a module's data that it offers the other modules to read, from its file opened read-only. | Publication and analysis reads the Field register's deployments through a view. |
| record file | A JSON Lines file of records that a computer signs with its key and two time-stamp authorities stamp; it is uploaded once and never changed ([D-581](../decisions.md#records-and-trust)). | Each computer rebuilds a module's file from the record files. |
| domain-partitioned topology | An architecture with one database per domain (Head First Software Architecture, Ch. 11). | Seven modules keep seven files. |
| quality attribute | A property the system must have beyond its functions; the ASR workbook states each one with a code QA-n. | QA-8 allows one hour to re-derive the states of 100,000 sequences. |

## Status

Accepted.

## Context

The seven modules of the Python core run on one computer and could write each other's tables. Each module needs one boundary that no other module can cross.

## Decision

Each module of the Python core keeps its data in a SQLite file of its own, which only that module writes. Another module reads that data only through the module's views, from its file opened read-only ([D-1038](../decisions.md#technology-of-the-modules)).

```mermaid
flowchart LR
    A["Module A"] -->|"writes"| FA[("File of A")]
    B["Module B"] -->|"writes"| FB[("File of B")]
    B -->|"reads through the views of A, file opened read-only"| FA
```

## Consequences

Head First Software Architecture, Ch. 7, asks that each module read and write only its own tables, and Ch. 11 calls one database per domain a domain-partitioned topology. Here the boundary is a file that no other module can write. SQLite lets one writer change a file at a time, so separate files add that two modules write at the same moment without waiting for each other. An update of PACHA that changes a module's tables rebuilds only that module's file from the record files (S2 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-265](../decisions.md#records-and-trust)). A first start after such an update may take up to the hour that QA-8 allows for re-deriving the states of 100,000 sequences.

## Governance

Only the owner opens its file for writing, and every other module opens it read-only. import-linter refuses any other read ([D-1038](../decisions.md#technology-of-the-modules), [D-1039](../decisions.md#technology-of-the-modules)). The integration tests run against the real SQLite ([D-1047](../decisions.md#rules-of-the-code)). The project lead made the decision from Claude's recommendation.

## Notes

[D-1091](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) adds that each module keeps its checkpoint in its own file ([ADR-0030](0030-checkpoint-is-the-arrival-position.md)). [D-1087](../decisions.md#design-points-fixed-before-the-code) gives Media and the Field register active records over their own files.
