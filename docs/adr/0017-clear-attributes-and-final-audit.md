<!-- markdownlint-disable MD013 -- table rows cannot wrap at 80 characters, and each paragraph stays on one line of source -->

# ADR-0017: Name attributes by the rules of intent and audit the documents

## Overview

This record requires each attribute of the conceptual model to follow the rules of intent of Robust Python, and orders a final audit of the documents of Phase 2 and Phase 3. [D-1053](../decisions.md#the-model-and-how-it-is-reviewed) sets both. [D-1055](../decisions.md#technology-of-the-modules) decided its one open point, and [D-1063](../decisions.md#rules-of-the-code) names it as the source of the code's names (C2).

## Background

Codes cite their sources. The following list gives each kind of code that this page uses:

- D-nnnn: a decision of the decision history, cited with its reason in words.
- Sn or Cn of a decision: a numbered point inside that decision, such as S5 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) or C52 of [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026).

The following table defines each term this page relies on:

| Term | Definition | Example |
|---|---|---|
| rules of intent | The rules that make code express what it means, so that future maintainers understand it without asking its author (Robust Python, Ch. 1). | A name that spells out the glossary's word follows them. |
| conceptual model | The class diagram of the information a system keeps: its concepts, their attributes and the associations between them, without interface, storage or communication data (Object-Oriented Analysis and Design for Information Systems, Ch. 8 and §8.1). | Version 4 holds 118 concepts and 244 associations. |
| enumeration | A type whose values form a closed list, written in Python as an Enum (Robust Python, Ch. 8). | DeploymentState holds the four states of a deployment. |
| multiplicity | How many objects at one end of an association may link to one object at the other end, such as 1, 0..1 or *. | A batch shows 0..1 survey. |
| ubiquitous language | The one set of words that the people and the software of a bounded context share, with one term per concept and one meaning per term (Learning Domain-Driven Design, Ch. 2). | The glossary says «media» for every photo or video file. |

## Status

Accepted. [D-1055](../decisions.md#technology-of-the-modules) decided its open point.

## Context

The model and the code that follows it must communicate with their future maintainers. Robust Python, Chapters 1, 3, 4, 8, 9 and 10, give the rules of intent.

## Decision

The attributes of the conceptual model must be clear: each name, type, unit and rule follows the rules of intent. Once the rest of Phase 3 is done, a final audit checks every document of Phase 2 and Phase 3 for inconsistencies. Opus 5.5 agents do the work, and Fable acts only as the coordinator.

## Consequences

Two agents review the 501 attributes of model v4 by the rules drawn from the book, which are the following:

- The glossary's word, spelled out, with one name for each meaning.
- Booleans written as statements.
- Dates named by their event.
- Units in the type or the name.
- Enumerations for closed sets.
- Multiplicities that tell the truth.
- A rule that a newcomer understands.

A rename must pay for itself, since it reaches the operations catalog and the documents. The style of the code itself was left to a later decision ([D-1063](../decisions.md#rules-of-the-code), [D-1066](../decisions.md#rules-of-the-code)).

## Governance

C2 of [D-1063](../decisions.md#rules-of-the-code) makes the code take its names from the conceptual model under these rules, and the reviewer checks the names (the coding brief). The audit was a one-time job of Opus 5.5 agents.

## Notes

[D-1053](../decisions.md#the-model-and-how-it-is-reviewed) raised one open point: [D-1050](../decisions.md#technology-of-the-modules) ran Publication and analysis "in its own process", while [D-1049](../decisions.md#technology-of-the-modules) counted three processes. [D-1055](../decisions.md#technology-of-the-modules) decided it ([ADR-0019](0019-publication-runs-inside-the-core.md)). [D-1053](../decisions.md#the-model-and-how-it-is-reviewed) also corrects a count of [D-1040](../decisions.md#technology-of-the-modules): after [D-1041](../decisions.md#technology-of-the-modules) moved the «no público» mark to Annotation, 13 associations cross the Media boundary, not 12 ([ADR-0004](0004-media-is-a-context-of-its-own.md), [ADR-0005](0005-annotation-owns-the-not-public-mark.md)).
