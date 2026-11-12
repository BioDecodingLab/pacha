<!-- markdownlint-disable MD013 -- table rows cannot wrap at 80 characters, and each paragraph stays on one line of source -->

# ADR-0037: Let Annotation create an organisation's default rule and fields

## Overview

This record gives to Annotation's subscriber the creation of a new organisation's default consensus rule and default observation fields, from its founding record. The founding contract keeps only the organisation and its founder. [D-1098](../decisions.md#design-points-fixed-before-the-code) sets it, and [D-1088](../decisions.md#design-points-fixed-before-the-code) follows the same pattern for the reference distance.

## Background

Codes cite their sources. The following list gives each kind of code that this page uses:

- D-nnnn: a decision of the decision history, cited with its reason in words.
- TC-n: a technical constraint, fixed in advance about the technology or the way the software runs.
- An: an association of the conceptual model.

The following table defines each term this page relies on:

| Term | Definition | Example |
|---|---|---|
| founding record | The first record of an organisation's store, signed by its founder: the organisation's name and its first coordinator; it never changes (glossary). | The founder signs it when founding the organisation. |
| subscriber | A module that registers for a record type and handles each record of that type ([D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | Annotation's subscriber handles the founding record. |
| consensus rule | The weighted vote on the answers to a field, which makes the field Final when its leading option leads far enough and at least three people agree ([D-272](../decisions.md#consensus-and-review), TC-12). | A new organisation starts with the default rule. |
| observation field | Something an observation records about the animals it describes, such as the species, the sex or the behaviour, with the values it may take (glossary). | The default fields hold the species and the count. |
| design contract | The specification of one system operation by its preconditions and postconditions (Object-Oriented Analysis and Design for Information Systems, Ch. 12). | The contract of found_organisation names what the operation leaves true. |
| postcondition | What a system operation leaves true once it succeeds, such as the objects it creates and the links between them (Object-Oriented Analysis and Design for Information Systems, Ch. 12). | A113 and A186 were two postconditions of the founding contract. |

## Status

Accepted from Claude's recommendation. The project lead may reopen it.

## Context

The founding command created the organisation, and also created and linked the default rule and fields of Annotation. Each module gives identifiers only to its own records ([D-348](../decisions.md#phase-2-requirements-september-to-november-2026), [D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)), so the founding command would choose identifiers for records of Annotation.

## Decision

Annotation's subscriber creates the default consensus rule and the default observation fields of a new organisation from its founding record and keeps their links to it (A113, A186). The founding contract keeps the organisation and its founder. The Organisation of Synchronisation and membership loses its two lists of identifiers, as [D-1088](../decisions.md#design-points-fixed-before-the-code) did for the reference distance.

```mermaid
flowchart LR
    F["Founding record"] --> B["Event bus"]
    B --> S["Annotation's subscriber"]
    S --> R["Default consensus rule"]
    S --> D["Default observation fields"]
```

## Consequences

The contract of found_organisation loses the two postconditions of A113 and A186, which become the subscriber's work. The links exist once the founding record is applied. The design departs here from Object-Oriented Analysis and Design for Information Systems, section 12.6.7, page 237, which gives a new object its mandatory links in the same contract.

## Governance

Annotation alone writes the records of its own file ([D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The departure from the book is recorded here, and the project lead may reopen the decision.

## Notes

[D-1088](../decisions.md#design-points-fixed-before-the-code) applies the same pattern: the Field register serves record_reference_distance and writes its own record, and Media reacts to it and writes the distance into its own file ([D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [ADR-0041](0041-field-register-records-the-reference-distance.md)). [D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) gives the subscriber ([ADR-0020](0020-the-record-is-the-event.md)).
