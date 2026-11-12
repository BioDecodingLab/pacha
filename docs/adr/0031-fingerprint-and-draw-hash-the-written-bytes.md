<!-- markdownlint-disable MD013 -- table rows cannot wrap at 80 characters, and each paragraph stays on one line of source -->

# ADR-0031: Hash the bytes as written, for the fingerprint and for the draw

## Overview

This record fixes what a record's fingerprint hashes and what the draw of the random check and the blank sweep hashes. [D-1092](../decisions.md#design-points-fixed-before-the-code) sets both forms. The page names the exact texts and why no program serialises a record again.

## Background

Codes cite their sources. The following list gives each kind of code that this page uses:

- D-nnnn: a decision of the decision history, cited with its reason in words.
- Ln: a relation of the context map.

The following table defines each term this page relies on:

| Term | Definition | Example |
|---|---|---|
| fingerprint | The SHA-256 of a record's line as written in the record file, in UTF-8 and without the line end ([D-1092](../decisions.md#design-points-fixed-before-the-code)). | The Rust check hashes the line it reads. |
| record file | A JSON Lines file of records that a computer signs with its key and two time-stamp authorities stamp; it is uploaded once and never changed ([D-581](../decisions.md#records-and-trust)). | Every computer receives the same record file. |
| random check | A sequence that PACHA draws at random, whole, among those with Final fields, for an expert to answer blind (glossary). | A drawn sequence reaches the review queue with that reason. |
| blank sweep | An expert's pass over the blanks of the review queue that someone disputed, and over a random audit sample of the others (glossary). | The sweep draws its sample from the same three values. |
| UUID | A universally unique identifier of 128 bits, written as 32 hexadecimal digits in five groups. The draw writes a sequence's identifier as a canonical lower-case UUID ([D-1092](../decisions.md#design-points-fixed-before-the-code)). | 0190f5a2-7c3e-7d41-9b2a-3f6e1c8d4a57 |
| RFC 3161 | The standard of the notary stamps, which PACHA takes as the time-stamp authorities define it (L22 of the context map). | The arrival stamp comes from an RFC 3161 token. |

## Status

Accepted from Claude's recommendation. The project lead may reopen it.

## Context

[D-1085](../decisions.md#design-points-fixed-before-the-code) makes every computer pick the same sequences for the random check and the blank sweep. Every computer holds the three values of the draw: the sequence's identifier, the version of the consensus rule in force and the arrival stamp of the record that made the sequence's last field Final. The Python writer and the Rust check of [D-1046](../decisions.md#technology-of-the-modules) must hash the same bytes.

## Decision

The fingerprint of a record is the SHA-256 of its line as written in the record file, in UTF-8 and without the line end. A program that checks a record hashes the bytes it reads and never serialises the record again. The draw of the random check and the blank sweep ([D-1085](../decisions.md#design-points-fixed-before-the-code)) hashes three texts joined by "|":

- the sequence's identifier as a canonical lower-case UUID;
- the rule's version as a decimal number;
- the arrival stamp in UTC, in the RFC 3339 form at the precision of the notary token.

## Consequences

The Python writer and the Rust check of [D-1046](../decisions.md#technology-of-the-modules) hash the same bytes, because nothing is serialised twice. The record file is the one copy that every computer receives ([D-581](../decisions.md#records-and-trust)). A program must keep the original line to check a record, and a blanked answer keeps its fingerprint ([D-953](../decisions.md#records-and-trust)). The class Record of Synchronisation and membership and the definition "drawn" in get_sequence_view state the two forms. The glossary's "seal (of a record)" names the bytes of the fingerprint.

## Governance

Every program that checks a record hashes the bytes it reads and never a new serialisation ([D-1092](../decisions.md#design-points-fixed-before-the-code)). The check itself exists once, in Rust ([D-1046](../decisions.md#technology-of-the-modules)). The project lead may reopen the decision.

## Notes

The draw reads the rule version in force at the arrival of the record that made the last field Final ([D-1095](../decisions.md#design-points-fixed-before-the-code), [ADR-0034](0034-draw-reads-the-rule-version-in-force.md)). [D-1085](../decisions.md#design-points-fixed-before-the-code) turns the hash of the three texts into the draw ([ADR-0040](0040-the-draw-uses-values-every-computer-holds.md)). The checkpoint uses the same arrival stamp ([ADR-0030](0030-checkpoint-is-the-arrival-position.md)).
