<!-- markdownlint-disable MD013 -- table rows cannot wrap at 80 characters, and each paragraph stays on one line of source -->

# ADR-0016: Leave sound-only recordings out of version 1.0

## Overview

This record keeps recordings that hold only sound outside version 1.0 and says what happens to such a file. [D-1052](../decisions.md#technology-of-the-modules) completes [D-1048](../decisions.md#technology-of-the-modules), which left the question open.

## Background

Codes cite their sources. The following list gives each kind of code that this page uses:

- D-nnnn: a decision of the decision history, cited with its reason in words.
- UC-nn: a use case. Vn is one of its variants, and En is one of its exceptions.

The following table defines each term this page relies on:

| Term | Definition | Example |
|---|---|---|
| media | One image or video file. | A photo and a clip are media. |
| reader | The code that opens one family of formats behind one interface ([D-1048](../decisions.md#technology-of-the-modules)). | A later reader for sound would sit behind the same interface. |
| unreadable | A state of media: the file will not open, even fetched again; it leaves the state when a verified copy restores it, or becomes lost when no copy is left. | A WAV file from an acoustic recorder stays in the store as unreadable. |
| use case | A goal that an actor reaches through the system in one session, written as numbered steps in which information crosses between them (Object-Oriented Analysis and Design for Information Systems, Ch. 6). | UC-01 takes a batch. |

## Status

Accepted from Claude's recommendation. The project lead may reopen it. This decision completes [D-1048](../decisions.md#technology-of-the-modules).

## Context

[D-1048](../decisions.md#technology-of-the-modules) left open whether audio recordings join version 1.0. The 49 use cases cover photos and videos only.

## Decision

Recordings that hold only sound stay out of version 1.0. A sound-only file on a card, such as the WAV file of an acoustic recorder, is kept and marked unreadable, as [D-1048](../decisions.md#technology-of-the-modules) says for any file that no reader opens. A later version may add a reader for sound behind the same interface.

## Consequences

Annotating sound would need spectrograms, models that recognise sounds and use cases of its own, which version 1.0 does not have. The sound inside a video clip stays with the clip. An organisation that also records sound analyses those files elsewhere for now.

## Governance

The 49 use cases cover photos and videos only, so annotating sound needs use cases of its own first. The project lead may reopen the decision.

## Notes

The rule follows [D-1048](../decisions.md#technology-of-the-modules): one reader for each family of formats, and a file that no reader opens is never dropped ([ADR-0012](0012-read-photo-and-video-formats-through-readers.md)).
