<!-- markdownlint-disable MD013 -- table rows cannot wrap at 80 characters, and each paragraph stays on one line of source -->

# ADR-0036: Keep «release record» for the export and name the update «version record»

## Overview

This record gives each of two similar concepts its own term. A release record is the signed record that each export carries. A version record is the record of a new version of PACHA in the shared folder. [D-1097](../decisions.md#design-points-fixed-before-the-code) sets both, so one term names one concept in every document.

## Background

Codes cite their sources. The following list gives each kind of code that this page uses:

- D-nnnn: a decision of the decision history, cited with its reason in words.
- BCn: one of the seven bounded contexts, BC1 to BC7.

The following table defines each term this page relies on:

| Term | Definition | Example |
|---|---|---|
| release record | The signed record that each export carries, with the rule version and the record files it used ([D-587](../decisions.md#records-and-trust)); Publication and analysis (BC6) owns it. | An exported package carries its release record. |
| version record | The record of a new version of PACHA that the shared folder holds; PACHA reads it to learn whether a newer version exists, then downloads and checks that version ([D-592](../decisions.md#phase-2-requirements-september-to-november-2026), glossary). | PACHA reads it when it opens and every day. |
| shared folder | The folder of the organisation's cloud store shared with every member (glossary). | The version record sits in it. |
| ubiquitous language | The one set of words that the people and the software of a bounded context share, with one term per concept and one meaning per term (Learning Domain-Driven Design, Ch. 2). | A word enters the glossary before it appears anywhere else ([D-110](../decisions.md#phase-11-the-business-model-august-to-september-2026) to [D-113](../decisions.md#phase-11-the-business-model-august-to-september-2026)). |

## Status

Accepted. The project lead made this decision, option 1 of the seventh design point of Phase 5, as recommended.

## Context

The design used the name "release record" for two things: the record of an export and the record of a new version of PACHA ([D-592](../decisions.md#phase-2-requirements-september-to-november-2026)). One term must name one concept.

## Decision

"Release record" keeps its meaning: the signed record each export carries, with the rule version and the record files it used ([D-587](../decisions.md#records-and-trust)), owned by Publication and analysis (BC6). The record of a new version of PACHA in the shared folder ([D-592](../decisions.md#phase-2-requirements-september-to-november-2026)) takes the name "version record", which enters the glossary first ([D-110](../decisions.md#phase-11-the-business-model-august-to-september-2026) to [D-113](../decisions.md#phase-11-the-business-model-august-to-september-2026)).

## Consequences

One term names one concept in every document, as the shared glossary of [D-1083](../decisions.md#repository-release-and-documents) requires. The bounded context map moves "release record" to Publication and analysis and gives the Desktop shell "version record". The Desktop shell's class ReleaseRecord becomes VersionRecord in every design file.

## Governance

The glossary holds both terms, and a new term enters it first ([D-110](../decisions.md#phase-11-the-business-model-august-to-september-2026) to [D-113](../decisions.md#phase-11-the-business-model-august-to-september-2026)). A code name follows the term: the Desktop shell's class is VersionRecord. The project lead made the decision.

## Notes

[D-592](../decisions.md#phase-2-requirements-september-to-november-2026) holds the signed download of a new version. The glossary entry of the version record says that it is not the release record that each export carries.
