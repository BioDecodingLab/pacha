<!-- markdownlint-disable MD013 -- table rows cannot wrap at 80 characters, and each paragraph stays on one line of source -->

# ADR-0012: Read photo and video formats through one reader per family

## Overview

This record fixes which media formats PACHA reads and how it reads them: one reader behind one interface for each family of formats, and no file dropped. [D-1048](../decisions.md#technology-of-the-modules) sets the rule, and [D-1052](../decisions.md#technology-of-the-modules) completes it for sound-only files.

## Background

Codes cite their sources. The following list gives each kind of code that this page uses:

- D-nnnn: a decision of the decision history, cited with its reason in words.
- TC-n: a technical constraint, fixed in advance about the technology or the way the software runs.

The following table defines each term this page relies on:

| Term | Definition | Example |
|---|---|---|
| media | One image or video file. | A photo and a clip are two media. |
| reader | The code that opens one family of formats behind one interface ([D-1048](../decisions.md#technology-of-the-modules)). | One reader opens the photo formats, and another opens the video formats. |
| unreadable | A state of media: the file will not open, even fetched again; it leaves the state when a verified copy restores it, or becomes lost when no copy is left. | A damaged clip stays in the store, marked unreadable, and PACHA never drops it ([D-1048](../decisions.md#technology-of-the-modules)). |
| technical constraint | A design decision fixed in advance about the technology or the way the software runs, which the architecture may not violate (Design It!, Ch. 5). | TC-8 named the formats of the first organisation: JPG, MP4 and AVI. |
| Pillow, pillow-heif, PyAV | The libraries behind the readers: Pillow reads the photos, pillow-heif adds HEIC, and PyAV reads the clips ([D-1048](../decisions.md#technology-of-the-modules)). | PyAV opens an MTS clip. |
| FFmpeg | The program that reads video formats such as MP4, AVI, MOV, MKV, MTS, WMV and 3GP; PACHA reads every format that it reads ([D-1048](../decisions.md#technology-of-the-modules)). | The media tests use an FFmpeg 9.0 LGPL build (section 2 of the coding rules). |

## Status

Accepted. This decision amends TC-8 and [D-1037](../decisions.md#the-model-and-how-it-is-reviewed). [D-1052](../decisions.md#technology-of-the-modules) completes it.

## Context

TC-8 named only the formats of the first organisation, JPG, MP4 and AVI. The project lead asked that PACHA read many kinds of media, so [D-1048](../decisions.md#technology-of-the-modules) keeps those three formats and adds others.

## Decision

PACHA reads photos in JPEG, PNG, TIFF, BMP, WebP and HEIC, and every video format that FFmpeg reads, such as MP4, AVI, MOV, MKV, MTS, WMV and 3GP, with their usual codecs. Each family of formats has one reader behind one interface. A file that no reader opens is kept and marked unreadable, never dropped.

## Consequences

The formats of TC-8 stay and the others join them. A new format takes one reader, one sample file and its tests. Pillow reads the photos, with pillow-heif for HEIC, whose licence is checked before shipping. PyAV reads the clips.

## Governance

Each reader has its own sample file and tests. PACHA ships pi-heif, the decoder-only build of pillow-heif, because pillow-heif's encoder links libx265 under the GPL. Any FFmpeg build that PACHA ships must be LGPL (section 2 of the coding rules); the installer's tests check both.

## Notes

[D-1052](../decisions.md#technology-of-the-modules) answers the question that this decision left open: recordings that hold only sound stay out of version 1.0 ([ADR-0016](0016-leave-sound-only-recordings-out-of-version-1.md)). [D-1049](../decisions.md#technology-of-the-modules) adds a playable preview of every clip format that Chromium cannot play ([ADR-0013](0013-electron-window-and-python-core.md)).
