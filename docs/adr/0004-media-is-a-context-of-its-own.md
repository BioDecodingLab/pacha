<!-- markdownlint-disable MD013 -- table rows cannot wrap at 80 characters, and each paragraph stays on one line of source -->

# ADR-0004: Keep Media a bounded context of its own

## Overview

This record keeps Media as a bounded context separate from Annotation. Ruling R5 of the context map took option 1 ([D-1040](../decisions.md#technology-of-the-modules)). The resumable import of a season (IFR-1) justifies the split, and [D-1053](../decisions.md#the-model-and-how-it-is-reviewed) corrects the count of associations that cross the boundary.

## Background

Codes cite their sources. The following list gives each kind of code that this page uses:

- D-nnnn: a decision of the decision history, cited with its reason in words.
- IFR-n: an influential functional requirement, a class of functions that poses one architectural problem.
- UC-nn: a use case. Vn is one of its variants, and En is one of its exceptions.
- Rn: a ruling of the context map, prepared with its options for the project lead.
- An: an association of the conceptual model.

The following table defines each term this page relies on:

| Term | Definition | Example |
|---|---|---|
| bounded context | A part of the domain inside which one model and its words stay consistent (Learning Domain-Driven Design, Ch. 3). | Media owns cards, media and sequences. |
| association | A link between two concepts of the conceptual model, with a role and a multiplicity at each end (Object-Oriented Analysis and Design for Information Systems, §8.4). | A29 links Organisation and Person: an organisation has many members, and a person record belongs to one organisation. |
| conceptual model | The class diagram of the information a system keeps: its concepts, their attributes and the associations between them, without interface, storage or communication data (Object-Oriented Analysis and Design for Information Systems, Ch. 8 and §8.1). | The model holds 118 concepts and 244 associations (version 4). |
| sequence | The media of one deployment taken close together, grouped at import by the grouping interval; it is the unit that people annotate. | A burst of three photos from one camera firing is one sequence. |

## Status

Accepted from Claude's recommendation. The project lead may reopen it.

## Context

Ruling R5 of the context map asked whether Media is a context of its own or belongs to Annotation. Many links of the model would cross the boundary between them.

## Decision

Media is a bounded context of its own, and Annotation reads sequences and media through one relation.

## Consequences

The map stays as drawn. Twelve associations of the conceptual model and five operations of Annotate sequence (UC-02) cross the boundary between Media and Annotation. The import of 4 TB, which must resume after a stop (IFR-1), is the requirement that justifies the split.

## Governance

import-linter keeps Media and Annotation apart ([D-1039](../decisions.md#technology-of-the-modules)), and Annotation reads Media through views ([D-1038](../decisions.md#technology-of-the-modules)). The project lead may reopen the decision.

## Notes

[D-1053](../decisions.md#the-model-and-how-it-is-reviewed) corrects the count: after [D-1041](../decisions.md#technology-of-the-modules) moved the «no público» mark to Annotation, its association with Media crosses the boundary too, so 13 associations cross it ([ADR-0017](0017-clear-attributes-and-final-audit.md), [ADR-0005](0005-annotation-owns-the-not-public-mark.md)). [D-1087](../decisions.md#design-points-fixed-before-the-code) gives Media the same mapping as the Field register, Peewee over its own SQLite file.
