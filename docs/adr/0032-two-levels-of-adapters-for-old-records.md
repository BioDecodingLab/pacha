<!-- markdownlint-disable MD013 -- table rows cannot wrap at 80 characters, and each paragraph stays on one line of source -->

# ADR-0032: Read old records through two levels of adapters

## Overview

This record fixes how PACHA reads records written by an older version: one adapter per old format of the record file, and one adapter per old version of each record type. [D-1093](../decisions.md#design-points-fixed-before-the-code) sets it. The page names who owns each level and how the release gate tests it.

## Background

Codes cite their sources. The following list gives each kind of code that this page uses:

- D-nnnn: a decision of the decision history, cited with its reason in words.
- Sn or Cn of a decision: a numbered point inside that decision, such as S5 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) or C52 of [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026).

The following table defines each term this page relies on:

| Term | Definition | Example |
|---|---|---|
| adapter | The code that serves a port; here, the code that reads one old form of a file or a record ([D-1093](../decisions.md#design-points-fixed-before-the-code), ports and adapters). | An adapter reads the first format of the record file. |
| record file | A JSON Lines file of records that a computer signs with its key and two time-stamp authorities stamp; it is uploaded once and never changed ([D-581](../decisions.md#records-and-trust)). | A new version of PACHA still reads an old record file. |
| record type | A kind of record, such as an answer or a flag, owned by one module that writes it ([D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | The answer record belongs to Annotation. |
| release gate | The check that a version passes before release; it tests both levels of adapters with files from every earlier release ([D-1093](../decisions.md#design-points-fixed-before-the-code), [D-592](../decisions.md#phase-2-requirements-september-to-november-2026)). | A new version fails the gate if it cannot read an earlier release's file. |

## Status

Accepted. The project lead made this decision, option 3 of the third design point of Phase 5, as recommended.

## Context

A record file is never changed after upload ([D-581](../decisions.md#records-and-trust)), and a new version of PACHA must still read the files and records that an older version wrote.

## Decision

PACHA reads records written by an older version at two levels. Synchronisation and membership keeps one adapter per old format of the record file. Each module keeps one adapter per old version of each record type it owns. The release gate tests both with files from every earlier release ([D-592](../decisions.md#phase-2-requirements-september-to-november-2026)).

## Consequences

A change to the file layout and a change to one record type stay independent, and each has one owner. The record files belong to Synchronisation and membership, and only the module that writes a type knows its old versions ([D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The class RecordFile and the subscriber class of each module in the design class diagrams carry the rule.

## Governance

The release gate tests both levels with files from every earlier release ([D-592](../decisions.md#phase-2-requirements-september-to-november-2026)). The project lead made the decision.

## Notes

[D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) gives each module its own file, so each module owns its adapters ([ADR-0021](0021-one-sqlite-file-per-module.md)). C13 of [D-1066](../decisions.md#rules-of-the-code) adds a new adapter as a new class and one line in a table, without editing working code ([ADR-0029](0029-robust-python-and-repository-practices.md)).
