<!-- markdownlint-disable MD013 -- table rows cannot wrap at 80 characters, and each paragraph stays on one line of source -->

# ADR-0001: Take the recommended option for each ruling of the context map

## Overview

This record settles the eight rulings of the bounded context map with the option Claude recommended for each, and moves the project lead's review from the map to the architecture. Eight records follow it, ADR-0002 to ADR-0009, one per ruling. [D-1037](../decisions.md#the-model-and-how-it-is-reviewed) records the decision.

## Background

Codes cite their sources. The following list gives each kind of code that this page uses:

- D-nnnn: a decision of the decision history, cited with its reason in words.
- Rn: a ruling of the context map, prepared with its options for the project lead.
- Ln: a relation of the context map.

The following table defines each term this page relies on:

| Term | Definition | Example |
|---|---|---|
| ruling | A choice that neither the book nor an earlier decision makes, prepared with its options for the project lead to decide. | Ruling R5 asked whether Media stays a context of its own, and option 1 said yes ([D-1040](../decisions.md#technology-of-the-modules)). |
| bounded context | A part of the domain inside which one model and its words stay consistent (Learning Domain-Driven Design, Ch. 3). | Annotation is one of PACHA's seven bounded contexts. |
| context map | A drawing of the bounded contexts and the relations between them, each relation named by its integration pattern (Learning Domain-Driven Design, Ch. 4). | The map draws seven contexts and 25 relations, L1 to L25. |

## Status

Accepted. This decision supersedes [D-1035](../decisions.md#the-model-and-how-it-is-reviewed) in part: the project lead no longer reviews the context map. [D-1046](../decisions.md#technology-of-the-modules), [D-1048](../decisions.md#technology-of-the-modules), [D-1050](../decisions.md#technology-of-the-modules) and [D-1051](../decisions.md#technology-of-the-modules) amend it.

## Context

Phase 3 ended with eight open rulings on the context map. [D-1035](../decisions.md#the-model-and-how-it-is-reviewed) had kept the review of the map for the project lead and given the review of the models to an audit. The technology of each context still had to follow the map ([D-1028](../decisions.md#phase-3-domain-modelling-november-2026)).

## Decision

Each of the eight rulings takes the option that Claude recommended, and the project lead reviews only the architecture and the component diagram. Claude gives the project lead a tour of Phase 3. The four library choices of the bounded contexts document stand as written.

## Consequences

The technology of each bounded context is chosen, so the architecture and the component diagram come next. The bounded contexts document shows each ruling as decided.

## Governance

The project lead made this decision. Each outcome is its own record with its own status, and the project lead may reopen any outcome that carries the status "may reopen it".

## Notes

The following table maps each ruling to its record:

| Ruling | Question | Decision | Record |
|---|---|---|---|
| R11 | How a context reads another's data | [D-1038](../decisions.md#technology-of-the-modules) | [ADR-0002](0002-read-other-contexts-through-read-only-views.md) |
| R1 | How the contexts sit in the application | [D-1039](../decisions.md#technology-of-the-modules) | [ADR-0003](0003-one-package-per-context-in-one-application.md) |
| R5 | Whether Media is a context | [D-1040](../decisions.md#technology-of-the-modules) | [ADR-0004](0004-media-is-a-context-of-its-own.md) |
| R12 | Who owns the «no público» mark | [D-1041](../decisions.md#technology-of-the-modules) | [ADR-0005](0005-annotation-owns-the-not-public-mark.md) |
| R2 | The language of the contexts | [D-1042](../decisions.md#phase-3-domain-modelling-november-2026) | [ADR-0006](0006-build-every-context-in-python-first.md) |
| R3 | The toolkit for the screens | [D-1043](../decisions.md#phase-3-domain-modelling-november-2026) | [ADR-0007](0007-draw-the-screens-with-pyside6-superseded.md) |
| R4 | How the consensus rule adds points | [D-1044](../decisions.md#technology-of-the-modules) | [ADR-0008](0008-store-consensus-points-as-integers.md) |
| R6 | How models train and run | [D-1045](../decisions.md#phase-3-domain-modelling-november-2026) | [ADR-0009](0009-pytorch-trains-and-onnx-runtime-infers.md) |
