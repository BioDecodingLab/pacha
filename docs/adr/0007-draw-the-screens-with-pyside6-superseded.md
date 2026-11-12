<!-- markdownlint-disable MD013 -- table rows cannot wrap at 80 characters, and each paragraph stays on one line of source -->

# ADR-0007: Draw the screens with PySide6 (superseded by ADR-0013)

## Overview

This record keeps the first choice of toolkit for the screens, PySide6, which [D-1049](../decisions.md#technology-of-the-modules) superseded with Electron. It stays as history: the page says what ruling R3 chose and what replaced it. Code must not cite it as current.

## Background

Codes cite their sources. The following list gives each kind of code that this page uses:

- D-nnnn: a decision of the decision history, cited with its reason in words.
- Rn: a ruling of the context map, prepared with its options for the project lead.

The following table defines each term this page relies on:

| Term | Definition | Example |
|---|---|---|
| PySide6 | Qt 6 for Python, the toolkit that this decision chose to draw the screens ([D-1043](../decisions.md#phase-3-domain-modelling-november-2026)). | Each context would write its screens as Qt widgets in Python. |
| LGPL | The GNU Lesser General Public License, the licence of Qt. A program that only links the library keeps its own licence, but changes to the library stay under the LGPL, and a user must be able to swap in another build of the library. | A PACHA that shipped Qt would owe the obligations of the LGPL ([D-1043](../decisions.md#phase-3-domain-modelling-november-2026), [D-1049](../decisions.md#technology-of-the-modules)). |
| FFmpeg | The program that reads video formats such as MP4, AVI, MOV, MKV, MTS, WMV and 3GP; PACHA reads every format that it reads ([D-1048](../decisions.md#technology-of-the-modules)). | Qt's FFmpeg backend would have to play the organisation's AVI clips. |
| supersede | A later decision supersedes an earlier one when it replaces it; both entries stay in the log. | [D-1049](../decisions.md#technology-of-the-modules) supersedes [D-1043](../decisions.md#phase-3-domain-modelling-november-2026). |

## Status

Accepted from Claude's recommendation. Superseded by [D-1049](../decisions.md#technology-of-the-modules) ([ADR-0013](0013-electron-window-and-python-core.md)).

## Context

Ruling R3 of the context map asked which toolkit draws the screens of the Desktop shell.

## Decision

PySide6 draws the screens. A test must first show that Qt's FFmpeg backend plays the organisation's AVI clips.

## Consequences

The Desktop shell would be built on Qt, and every context would write its screens as Qt widgets in Python. The costs were compliance with the LGPL and about 120 MB of Qt in the installer. If the AVI test failed, PACHA would convert each AVI clip or show its frames.

## Governance

[D-1049](../decisions.md#technology-of-the-modules) replaced this decision, so no code follows it. The record stays unchanged as history.

## Notes

Electron replaced PySide6 because it matches the Figma closely and its screens are tested with Playwright, Storybook and axe ([D-1049](../decisions.md#technology-of-the-modules), [ADR-0013](0013-electron-window-and-python-core.md)). The LGPL obligations of Qt left with it.
