<!-- markdownlint-disable MD013 -- table rows cannot wrap at 80 characters, and each paragraph stays on one line of source -->

# ADR-0034: Draw with the rule version in force when the sequence became Final

## Overview

This record says which version of the consensus rule the draw of the random check and the blank sweep reads: the version in force when the record that made the sequence's last field Final arrived. [D-1095](../decisions.md#design-points-fixed-before-the-code) sets it. A sequence therefore keeps its draw when a coordinator signs a new version.

## Background

Codes cite their sources. The following list gives each kind of code that this page uses:

- D-nnnn: a decision of the decision history, cited with its reason in words.
- Cnn of the conceptual model: a concept, such as C38 for NotPublicMark.
- TC-n: a technical constraint, fixed in advance about the technology or the way the software runs.
- Tn: a row of architecture_c4, one for each pair of parts that meet at a boundary ([D-1080](../decisions.md#the-model-and-how-it-is-reviewed)).

The following table defines each term this page relies on:

| Term | Definition | Example |
|---|---|---|
| random check | A sequence that PACHA draws at random, whole, among those with Final fields, for an expert to answer blind (glossary). | A drawn sequence enters the review queue. |
| blank sweep | An expert's pass over the blanks of the review queue that someone disputed, and over a random audit sample of the others (glossary). | A blank enters the sweep by the same draw. |
| consensus rule | The weighted vote on the answers to a field, which makes the field Final when its leading option leads far enough and at least three people agree ([D-272](../decisions.md#consensus-and-review), TC-12). | A coordinator signs a new version of the rule. |
| version in force | A version of the rule is in force from its arrival until the next version's arrival ([D-1095](../decisions.md#design-points-fixed-before-the-code), ConsensusRule.arrivedAt, C12). | Version 3 stays in force until version 4 arrives. |
| arrival stamp | The later notary stamp of a record's file, which fixes when the record arrived ([D-1085](../decisions.md#design-points-fixed-before-the-code), [D-371](../decisions.md#records-and-trust)). | The stamp exists only once the notaries stamp the file. |
| Final | The state of one field of a sequence once the consensus rule is met for it (glossary). | A field becomes Final when its leading option leads far enough. |

## Status

Accepted from Claude's recommendation. The project lead may reopen it.

## Context

The draw ([D-1085](../decisions.md#design-points-fixed-before-the-code)) reads three values that every computer holds: the sequence's identifier, the rule's version in force and the arrival stamp of the record that made its last field Final. A coordinator can sign a new version of the rule at any time, so the draw needs one moment at which it reads the version.

## Decision

The draw of the random check and the blank sweep ([D-1085](../decisions.md#design-points-fixed-before-the-code)) reads the version of the consensus rule in force when the record that made the sequence's last field Final arrived. A version is in force from its arrival until the next version's arrival (ConsensusRule.arrivedAt, C12). A sequence therefore keeps its draw when a coordinator signs a new version.

## Consequences

A sequence already in an expert's random check stays there, so the experts' review batches stay stable. The query path of get_sequence_view asks find_rule_in_force for the version in force at that arrival. The rules of ConsensusRule.randomCheckShare, ConsensusRule.blankAuditShare and ReviewQueueEntry.reason in the conceptual model, the glossary's "random check" and the pair T21 of architecture_c4 name the moment.

## Governance

Every computer reads the same arrival stamp and the same versions, so every computer draws the same sequences ([D-1085](../decisions.md#design-points-fixed-before-the-code)). The project lead may reopen the decision.

## Notes

[D-1092](../decisions.md#design-points-fixed-before-the-code) fixes the three texts that the draw hashes ([ADR-0031](0031-fingerprint-and-draw-hash-the-written-bytes.md)). [D-1085](../decisions.md#design-points-fixed-before-the-code) holds the draw itself: PACHA gains no record for it, and nobody can tell before answering which sequences the draw picks ([ADR-0040](0040-the-draw-uses-values-every-computer-holds.md)).
