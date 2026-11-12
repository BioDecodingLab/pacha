<!-- markdownlint-disable MD013 -- table rows cannot wrap at 80 characters, and each paragraph stays on one line of source -->

# ADR-0008: Store and add consensus points as integers

## Overview

This record makes every computer add whole numbers when it applies the consensus rule, so all computers reach the same total. Ruling R4 of the context map took option 1 ([D-1044](../decisions.md#technology-of-the-modules)). The page gives the unit, the rounding bound and what it protects.

## Background

Codes cite their sources. The following list gives each kind of code that this page uses:

- D-nnnn: a decision of the decision history, cited with its reason in words.
- QA-n: a quality attribute of the ASR workbook.
- TC-n: a technical constraint, fixed in advance about the technology or the way the software runs.
- Rn: a ruling of the context map, prepared with its options for the project lead.

The following table defines each term this page relies on:

| Term | Definition | Example |
|---|---|---|
| consensus rule | The weighted vote on the answers to a field, which makes the field Final when its leading option leads far enough and at least three people agree ([D-272](../decisions.md#consensus-and-review), TC-12). | An annotator's answer adds points to the species field of a sequence. |
| points | What each answer adds to the vote on a field, weighted by its author's reliability and kept as a log-odds value ([D-272](../decisions.md#consensus-and-review)). | A reliable author adds more points than a less reliable one. |
| calibration | The record that sets each person's reliability per species group and field, and each model's precision per category. | A new calibration changes the points that a person's answers add. |
| fingerprint | The SHA-256 of a record's line as written in the record file ([D-1092](../decisions.md#design-points-fixed-before-the-code)). | Each record's fingerprint is the same on every computer. |

## Status

Accepted from Claude's recommendation. The project lead may reopen it.

## Context

Ruling R4 of the context map asked how the consensus rule stores and adds its points. Every computer runs the rule on the same answers, and the fingerprints that TC-12 and QA-4 compare must match.

## Decision

The consensus rule stores and adds integer points. Whoever signs a rule version or a calibration stores every log-odds value in it as a whole number of millionths of a point, and every computer adds integers.

## Consequences

In Annotation, a rule version and a calibration store their points as integers, so the fingerprints that TC-12 and QA-4 compare match by construction. A value of 2.94 points, for example, is stored as 2,940,000. The rounding is at most half a millionth of a point per answer, against a target of 2.94 points ([D-691](../decisions.md#phase-2-requirements-september-to-november-2026)).

## Governance

The consensus vote runs in the Rust crate ([D-1046](../decisions.md#technology-of-the-modules)), which has its own tests (cargo test, proptest, cargo-fuzz and cargo-mutants). The project lead may reopen the decision.

## Notes

[D-1050](../decisions.md#technology-of-the-modules) lists integer points among the technology of Annotation and of Synchronisation and membership ([ADR-0014](0014-technology-of-each-bounded-context.md)). [D-1095](../decisions.md#design-points-fixed-before-the-code) fixes which version of the rule the draw of the random check reads ([ADR-0034](0034-draw-reads-the-rule-version-in-force.md)).
