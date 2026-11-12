<!-- markdownlint-disable MD013 -- table rows cannot wrap at 80 characters, and each paragraph stays on one line of source -->

# ADR-0041: Let the Field register record the reference distance

## Overview

This record gives the act record_reference_distance to the Field register, which writes its own record of the act. Media reacts to that record and writes the distance into its own file. [D-1088](../decisions.md#design-points-fixed-before-the-code) sets it, and [D-1098](../decisions.md#design-points-fixed-before-the-code) later applies the same pattern to the defaults of a new organisation.

## Background

Codes cite their sources. The following list gives each kind of code that this page uses:

- D-nnnn: a decision of the decision history, cited with its reason in words.
- UC-nn: a use case. Vn is one of its variants.
- Ln: a relation of the context map.

The following table defines each term this page relies on:

| Term | Definition | Example |
|---|---|---|
| reference distance | The known distance at which a photo of a deployment was taken, which calibrates the camera; Media keeps it in metres (UC-13 V7, [D-1088](../decisions.md#design-points-fixed-before-the-code)). | A coordinator records 5 m for a photo of a pole placed 5 m from the camera. |
| subscriber | A module that registers for a record type and handles each record of that type ([D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | Media subscribes to the record of the reference distance. |
| design contract | The specification of one system operation by its preconditions and postconditions (Object-Oriented Analysis and Design for Information Systems, Ch. 12). | The contract of record_reference_distance makes Media apply the distance as a subscriber. |

## Status

Accepted. The project lead made this decision, option 1 of the fourth question of the audit of [D-1081](../decisions.md#repository-release-and-documents), as recommended.

## Context

A coordinator records the reference distance of a photo while managing a deployment (UC-13 V7). The deployment belongs to the Field register, and the photo belongs to Media. Each module writes only its own file ([D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)).

## Decision

The Field register serves record_reference_distance, the act by which a coordinator records the known distance at which a photo of a deployment was taken (UC-13 V7). The Field register writes its own record of the act. Media reacts to that record and writes the distance into its own file, as [D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) and [D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) allow.

```mermaid
flowchart LR
    C["Coordinator"] --> F["Field register writes the record"]
    F --> B["Event bus"]
    B --> M["Media writes the distance into its own file"]
```

## Consequences

The relation L11 between the Field register and Media says so. The operations catalog keeps the operation in the Field register. Its design contract already makes Media apply the distance as a subscriber.

## Governance

Each module writes only its own file ([D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)), and Media learns of the act only from the record ([D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The project lead made the decision.

## Notes

[D-1098](../decisions.md#design-points-fixed-before-the-code) removes the founding contract's links to Annotation's defaults in the same way ([ADR-0037](0037-annotation-creates-the-default-rule-and-fields.md)). [D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) gives the subscribers ([ADR-0020](0020-the-record-is-the-event.md)), and [D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) gives each module its own file ([ADR-0021](0021-one-sqlite-file-per-module.md)).
