<!-- markdownlint-disable MD013 -- table rows cannot wrap at 80 characters, and each paragraph stays on one line of source -->

# ADR-0040: Draw the random check from three values that every computer holds

## Overview

This record says how PACHA picks the sequences of the random check and the Final blanks of the blank sweep: a value computed from three things that every computer holds falls below the share in force. [D-1085](../decisions.md#design-points-fixed-before-the-code) sets the draw and its function. ADR-0031 fixes the texts that the draw hashes, and ADR-0034 fixes which rule version it reads.

## Background

Codes cite their sources. The following list gives each kind of code that this page uses:

- D-nnnn: a decision of the decision history, cited with its reason in words.
- TC-n: a technical constraint, fixed in advance about the technology or the way the software runs.

The following table defines each term this page relies on:

| Term | Definition | Example |
|---|---|---|
| random check | A sequence that PACHA draws at random, whole, among those with Final fields, for an expert to answer blind (glossary). | A drawn sequence reaches the review queue with that reason. |
| blank sweep | An expert's pass over the blanks of the review queue that someone disputed, and over a random audit sample of the others (glossary). | A Final blank enters the sweep by the same draw. |
| share in force | The fraction of sequences or blanks that the consensus rule in force sends to an expert, a parameter of the rule ([D-721](../decisions.md#phase-2-requirements-september-to-november-2026), [D-277](../decisions.md#consensus-and-review)). | The random check sends 10% of Final sequences by default. |
| arrival stamp | The later notary stamp of a record's file, which fixes when the record arrived ([D-371](../decisions.md#records-and-trust)). | The stamp exists only once the notaries stamp the file. |
| derived information | A value that the conceptual model computes from other information instead of storing it (Object-Oriented Analysis and Design for Information Systems, §8.2.3). | Whether a sequence is drawn is derived, so no record holds it. |

## Status

Accepted. The project lead made this decision, option 1 of the first question of the audit of [D-1081](../decisions.md#repository-release-and-documents), as recommended.

## Context

Every computer runs the consensus rule on its own answers, and no computer is in charge ([D-235](../decisions.md#phase-2-requirements-september-to-november-2026)). The random check and the blank sweep must therefore pick the same sequences on every computer, and an annotator must not know in advance which sequences an expert will check.

## Decision

A sequence enters the random check, and a Final blank enters the blank sweep, when a value computed from three things that every computer holds falls below the share in force ([D-721](../decisions.md#phase-2-requirements-september-to-november-2026), [D-277](../decisions.md#consensus-and-review)). The three things are the following:

- the sequence's identifier;
- the version of the consensus rule in force;
- the arrival stamp of the record that made the sequence's last field Final ([D-371](../decisions.md#records-and-trust)).

Every computer therefore picks the same sequences. Nobody can tell before answering which sequences will be checked, because the arrival stamp exists only once the notaries stamp the record. PACHA gains no record for the draw.

## Consequences

Computers that hold the same records reach the same review queue, as [D-235](../decisions.md#phase-2-requirements-september-to-november-2026) and TC-12 require. A review batch cut on one computer holds only fields that every computer queued. The conceptual model states the draw as derived information in the rules of ConsensusRule.randomCheckShare, ConsensusRule.blankAuditShare and ReviewQueueEntry.reason, as [D-906](../decisions.md#phase-2-requirements-september-to-november-2026) does for the draw of a dataset version. The glossary's "random check" and "blank sweep" say so too. Anyone can work out afterwards why a sequence was drawn, since the rule is public.

The design names the function. It takes the first 8 bytes of the SHA-256 of the three values joined by "|", reads them as an unsigned big-endian integer, divides that integer by 2^64 and compares the result with the share. For example, the texts `0190f5a2-7c3e-7d41-9b2a-3f6e1c8d4a57|3|2026-05-04T14:05:09Z` give the first 8 bytes `404d88fd879e1b5b`, a value of about 0.251. The sequence stays out of a random check of 10% and enters one of 30%.

## Governance

The rule is public, and every computer computes it from the records it holds, so no computer and no record is trusted for the draw. [D-1092](../decisions.md#design-points-fixed-before-the-code) fixes the form of the three texts ([ADR-0031](0031-fingerprint-and-draw-hash-the-written-bytes.md)). The project lead made the decision.

## Notes

[D-1095](../decisions.md#design-points-fixed-before-the-code) reads the rule version in force when the record that made the last field Final arrived, so a sequence keeps its draw when a coordinator signs a new version ([ADR-0034](0034-draw-reads-the-rule-version-in-force.md)). The checkpoint of each module uses the same arrival stamp ([ADR-0030](0030-checkpoint-is-the-arrival-position.md)).
