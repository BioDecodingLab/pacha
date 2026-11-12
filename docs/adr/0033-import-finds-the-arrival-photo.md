<!-- markdownlint-disable MD013 -- table rows cannot wrap at 80 characters, and each paragraph stays on one line of source -->

# ADR-0033: Let the import find the arrival photo in the two open cases

## Overview

This record lets the import find the arrival photo itself in the two cases that [D-1036](../decisions.md#the-model-and-how-it-is-reviewed) left open. [D-1094](../decisions.md#design-points-fixed-before-the-code) sets the rule for each case, a test before it ships and a fallback. The page uses the glossary's terms for the photos and the clock.

## Background

Codes cite their sources. The following list gives each kind of code that this page uses:

- D-nnnn: a decision of the decision history, cited with its reason in words.
- UC-nn: a use case. Vn is one of its variants, and En is one of its exceptions.

The following table defines each term this page relies on:

| Term | Definition | Example |
|---|---|---|
| control photo | A photo of the camera's screen, or of a phone showing the time, taken at installation, at each revision and at retrieval; it lets anyone measure the camera clock's error later (glossary, [D-1086](../decisions.md#design-points-fixed-before-the-code)). | At a revision the team takes it after correcting the clock. |
| arrival photo | The last file a camera recorded before a visit's control photo, which often shows the team arriving. When the control photos came from a phone, it is the card's last file in the camera's numbering; otherwise it is the last file before the jump that the correction leaves ([D-1094](../decisions.md#design-points-fixed-before-the-code)). | A card ends at file 0412 and the control photos came from a phone: file 0412 is the arrival photo. |
| clock offset | The difference between a camera's clock and the true time at a control photo or on arrival at a visit (glossary). | The camera shows 14:10 when the true time is 14:00. |
| tolerance | The distance from the visit's time within which the clock counts as right; 30 minutes by default (glossary, arrival photo). | An arrival photo 10 minutes off is within the tolerance. |
| coordinator | Whoever prepares batches and distributes assignments. | The coordinator picks the arrival photo when the rule fails (UC-14 E4). |

## Status

Accepted. The project lead made this decision, option 2 of the fourth design point of Phase 5, as recommended.

## Context

[D-1036](../decisions.md#the-model-and-how-it-is-reviewed) reads the clock's error on arrival from the arrival photo, the last file before a visit's control photo. [D-1036](../decisions.md#the-model-and-how-it-is-reviewed) left two cases to the import. In the first, the control photos are phone photos, so the card holds no file known as the control photo. In the second, the camera records a file between the clock's correction and the control photo.

## Decision

In the two cases that [D-1036](../decisions.md#the-model-and-how-it-is-reviewed) left to the import, the import finds the arrival photo itself. When the control photos came from a phone, the arrival photo is the card's last file in the camera's numbering. Otherwise it is the last file before the jump that the clock's correction leaves between two files. The rule ships only after a test on real cards, with the coordinator's pick of UC-14 E4 as its fallback, and UC-14 E19 still asks the coordinator when the photo lies beyond the tolerance.

## Consequences

The import stays automatic for most visits, as [D-1036](../decisions.md#the-model-and-how-it-is-reviewed) intended, and a file recorded after the correction no longer hides the clock's error. The definition "arrival" of get_arrival_photo_question, the rule of Visit.clockOffsetOnArrival, the note of ControlPhotoSource in the conceptual model and the glossary's "arrival photo" state the two cases.

## Governance

The test on real cards gates the release of the rule. The test reads the real files through an environment variable and skips when they are absent, and nothing from them enters the repository (section 4 of the coding rules). The project lead made the decision.

## Notes

[D-1086](../decisions.md#design-points-fixed-before-the-code) names the control photo and its enumeration ControlPhotoSource. [D-1036](../decisions.md#the-model-and-how-it-is-reviewed) holds the first rule of the clock's error.
