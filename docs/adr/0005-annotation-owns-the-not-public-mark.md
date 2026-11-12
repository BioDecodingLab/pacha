<!-- markdownlint-disable MD013 -- table rows cannot wrap at 80 characters, and each paragraph stays on one line of source -->

# ADR-0005: Let Annotation own the «no público» mark

## Overview

This record gives the mark «no público» to Annotation, so that an answer and its mark are written in one act. Ruling R12 of the context map took option 1 ([D-1041](../decisions.md#technology-of-the-modules)). The page also lists what moves with the mark.

## Background

Codes cite their sources. The following list gives each kind of code that this page uses:

- D-nnnn: a decision of the decision history, cited with its reason in words.
- Cnn of the conceptual model: a concept, such as C38 for NotPublicMark.
- Rn: a ruling of the context map, prepared with its options for the project lead.

The following table defines each term this page relies on:

| Term | Definition | Example |
|---|---|---|
| not public mark | The mark «no público» on one medium that holds a person or a vehicle, which keeps its file out of every package for publication. Only a coordinator's signed act lifts it ([D-966](../decisions.md#phase-2-requirements-september-to-november-2026)). | An annotator answers "person" on a medium, and the mark appears with that answer. |
| invariant | A rule about a context's data that holds at all times, which the context that owns the data guards. | The mark stays set until a coordinator signs its lift. |
| conceptual model | The class diagram of the information a system keeps: its concepts, their attributes and the associations between them, without interface, storage or communication data (Object-Oriented Analysis and Design for Information Systems, Ch. 8 and §8.1). | The concept NotPublicMark (C38) carries the mark. |

## Status

Accepted from Claude's recommendation. The project lead may reopen it.

## Context

Ruling R12 of the context map asked which context owns the mark «no público», the mark that keeps a medium out of publication.

## Decision

Annotation owns the mark. The answer and its mark are written in one act inside one context, and Publication and analysis reads the marks.

## Consequences

The concept NotPublicMark (C38) moves to Annotation with its invariant and three operations: the one that lifts a mark, the one that counts the media that show people, and the one that names the answer that stops a lift. C38 changes subsystem in the conceptual model.

## Governance

Annotation guards the invariant, and Publication and analysis reads the marks only through views ([D-1038](../decisions.md#technology-of-the-modules)). The project lead may reopen the decision.

## Notes

[D-1053](../decisions.md#the-model-and-how-it-is-reviewed) records one effect on the map: the association of the mark with Media now crosses the Media boundary of [D-1040](../decisions.md#technology-of-the-modules) ([ADR-0017](0017-clear-attributes-and-final-audit.md), [ADR-0004](0004-media-is-a-context-of-its-own.md)). The glossary entry of the mark names Annotation as its owner.
