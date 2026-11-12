<!-- markdownlint-disable MD013 -- table rows cannot wrap at 80 characters, and each paragraph stays on one line of source -->

# ADR-0020: Let the saved record be the event between modules

## Overview

This record makes the saved record the event by which modules tell each other that something happened. [D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) sets it, with Head First Software Architecture as the source of the trade-off. The page gives the example of an imported card and names the cost.

## Background

Codes cite their sources. The following list gives each kind of code that this page uses:

- D-nnnn: a decision of the decision history, cited with its reason in words.
- Sn or Cn of a decision: a numbered point inside that decision, such as S5 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) or C52 of [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026).

The following table defines each term this page relies on:

| Term | Definition | Example |
|---|---|---|
| record | A signed entry that states one act and never changes; a change is a newer record that supersedes it ([D-265](../decisions.md#records-and-trust)). | An answer to a field is one record. |
| event bus | A component that hands each new event to the parts that subscribe to its type, so the part that writes the event does not know who listens. | The bus hands a card record to every module that subscribes to cards. |
| subscriber | A module that registers for a record type and handles each record of that type ([D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | The Desktop shell subscribes to card records. |
| read-only view | The part of a module's data that it offers the other modules to read, from its file opened read-only. | A subscriber reads another module's data through its views. |
| modular monolith | One program, installed and run as a whole, whose code is split into modules by domain that talk only through public interfaces (Head First Software Architecture, Ch. 7). | The seven modules run in one Python core. |

## Status

Accepted.

## Context

Every act is already a record ([D-265](../decisions.md#records-and-trust)). The modules of the Python core need a way to tell each other that something happened without depending on each other.

## Decision

The modules of the Python core tell each other that something happened through events. The record is the event: the module that writes it does not know who listens. Each module that must react subscribes to its type, whether the record was written on this computer or arrived from another. A module still reads another's data only through its views ([D-1038](../decisions.md#technology-of-the-modules)).

```mermaid
flowchart LR
    M["Media writes a card record"] --> B["Event bus"]
    B --> T["Models and datasets"]
    B --> F["Field register"]
    B --> D["Desktop shell"]
```

## Consequences

When Media announces a card imported, Models and datasets runs the current model on it ([D-833](../decisions.md#phase-2-requirements-september-to-november-2026)), the Field register updates the deployment and the Desktop shell lists the task, each on its own. A later reaction is one more subscriber. Head First Software Architecture, Ch. 4, names the trade-off: the knowledge of a workflow is spread across the modules that react, so no single function shows it, while a change to one reaction never risks the module that caused it. Ch. 11 adds that events make a design easy to extend. Inside one process the events pass in order and without a network.

## Governance

import-linter refuses an import from one module into another ([D-1039](../decisions.md#technology-of-the-modules)). C16 of [D-1066](../decisions.md#rules-of-the-code) builds the bus as the book's simple events. The project lead made the decision from Claude's recommendation.

## Notes

[D-1091](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) gives each subscriber its checkpoint ([ADR-0030](0030-checkpoint-is-the-arrival-position.md)). C52 of [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) adds that a subscriber catches up from the record files at every start and handles a record twice without effect.
