<!-- markdownlint-disable MD013 -- table rows cannot wrap at 80 characters, and each paragraph stays on one line of source -->

# ADR-0030: Define a module's checkpoint as the arrival position of its last record

## Overview

This record says what the checkpoint of a module is: the arrival position of the last record it handled. C52 of [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) says that each module keeps "the number of the last record it handled", and [D-1091](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) gives those words their exact meaning. The page gives the key, its order and the effect on repeated records.

## Background

Codes cite their sources. The following list gives each kind of code that this page uses:

- D-nnnn: a decision of the decision history, cited with its reason in words.
- Sn or Cn of a decision: a numbered point inside that decision, such as S5 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) or C52 of [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026).
- TC-n: a technical constraint, fixed in advance about the technology or the way the software runs.
- Tn: a row of architecture_c4, one for each pair of parts that meet at a boundary ([D-1080](../decisions.md#the-model-and-how-it-is-reviewed)).

The following table defines each term this page relies on:

| Term | Definition | Example |
|---|---|---|
| checkpoint (of a module) | The arrival position of the last record a module handled: the later notary stamp of the record's file, with the record's identifier to break ties ([D-1091](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The module keeps it in its own file and catches up from it at every start. | After a power cut, the Field register reads the records that arrived after its checkpoint. |
| notary stamp | A signed time certificate from an outside time-stamp authority; the later of a record file's two stamps fixes when the file arrived (TC-16). | Two notaries stamp every record file. |
| record file | A JSON Lines file of records that a computer signs with its key and two time-stamp authorities stamp; it is uploaded once and never changed ([D-581](../decisions.md#records-and-trust)). | Each exchange packs the new records of a folder into one record file. |
| ArrivalKey | The pair of the notary stamp and the record's identifier, in which the subscriber classes of the design keep the checkpoint ([D-1091](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | Two records with the same stamp differ by their identifiers. |
| subscriber | A module that registers for a record type and handles each record of that type ([D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | Each module that reacts to records is a subscriber. |

## Status

Accepted from Claude's recommendation. The project lead may reopen it.

## Context

C52 of [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) says that each module that reacts to records keeps the number of the last record it handled, catches up from the record files at every start and handles a record twice without effect. A record has no number, and a count kept on one computer would differ on another computer and after a rebuild of the module's file (S2 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)).

## Decision

The checkpoint of every module that reacts to records is the arrival position of the last record it handled. That position is the later notary stamp of the record's file ([D-371](../decisions.md#records-and-trust)), with the record's identifier to order two records with the same stamp. Every computer shares this order ([D-694](../decisions.md#phase-2-requirements-september-to-november-2026)). Each module keeps the checkpoint in its own file. A record whose file still waits for its stamp is handled once the stamp arrives.

```mermaid
flowchart LR
    F["Record file waits for its notary stamp"] -->|"stamp arrives"| K["Arrival key: later stamp, then identifier"]
    K --> Q{"After the checkpoint?"}
    Q -->|"yes"| H["Module handles the record and moves its checkpoint"]
    Q -->|"no"| S["Already handled: no effect"]
```

## Consequences

A record seen again lies at or before the checkpoint, so handling it twice has no effect. The subscriber class of each module in the design class diagrams keeps the checkpoint as an ArrivalKey. Page 4 of the C4 drawing, its legend, the pairs T15 and T16 of architecture_c4 and the shared glossary's "checkpoint (of a module)" say "arrival position".

## Governance

Each module keeps its checkpoint in its own file ([D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). Handling a record twice must have no effect (C52 of [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The project lead may reopen the decision.

## Notes

The checkpoint of a module differs from the checkpoint of a training run, the saved state of a model at an epoch ([D-815](../decisions.md#phase-2-requirements-september-to-november-2026)). [D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) gives the subscribers ([ADR-0020](0020-the-record-is-the-event.md)). [D-1092](../decisions.md#design-points-fixed-before-the-code) and [D-1095](../decisions.md#design-points-fixed-before-the-code) use the same arrival stamp for the draw of the random check ([ADR-0031](0031-fingerprint-and-draw-hash-the-written-bytes.md), [ADR-0034](0034-draw-reads-the-rule-version-in-force.md)).
