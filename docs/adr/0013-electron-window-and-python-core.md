<!-- markdownlint-disable MD013 -- table rows cannot wrap at 80 characters, and each paragraph stays on one line of source -->

# ADR-0013: Run the screens in Electron over a Python core

## Overview

This record chooses TypeScript and React in Electron for the screens, with the Python core as a local service behind a local API. [D-1049](../decisions.md#technology-of-the-modules) supersedes [D-1043](../decisions.md#phase-3-domain-modelling-november-2026) (PySide6) and amends [D-1039](../decisions.md#technology-of-the-modules) and [D-1042](../decisions.md#phase-3-domain-modelling-november-2026). The page lists the three processes, the reasons and the costs.

## Background

Codes cite their sources. The following list gives each kind of code that this page uses:

- D-nnnn: a decision of the decision history, cited with its reason in words.
- Sn or Cn of a decision: a numbered point inside that decision, such as S5 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) or C52 of [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026).
- Rn: a ruling of the context map, prepared with its options for the project lead.

The following table defines each term this page relies on:

| Term | Definition | Example |
|---|---|---|
| Electron | The desktop framework that runs PACHA's window; it carries Chromium, a browser engine ([D-1049](../decisions.md#technology-of-the-modules)). | The window runs the screens in Electron. |
| TypeScript and React | The language and the library of the screens ([D-1049](../decisions.md#technology-of-the-modules)). | Each screen is a React component written in TypeScript. |
| Chromium | The browser engine inside Electron ([D-1049](../decisions.md#technology-of-the-modules)). | Chromium cannot play every clip format that a camera writes. |
| playable preview | A copy of a clip in a format that Chromium plays; each computer makes its own and never uploads it ([D-1049](../decisions.md#technology-of-the-modules), S11 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | A computer makes a preview of an AVI clip before the screen plays it. |
| local API | The interface through which the window calls the Python core on the same computer ([D-1049](../decisions.md#technology-of-the-modules)). | The window calls one operation at its own address. |
| process | One running program of PACHA: the Electron window, the Python core or the models worker ([D-1049](../decisions.md#technology-of-the-modules)). | The window and the core run as two processes. |
| Playwright, Storybook, axe | The tools that test the screens: Playwright runs the end-to-end journeys, Storybook shows each component in each state, and axe checks accessibility (section 2 of the coding rules, [D-1106](../decisions.md#rules-of-the-code)). | A journey passes through Playwright with axe on each screen. |
| Figma | The design file that the screens follow (section 3 of the coding rules). | The sidebar colour comes from the Figma tokens. |

## Status

Accepted. This decision supersedes [D-1043](../decisions.md#phase-3-domain-modelling-november-2026) and amends [D-1039](../decisions.md#technology-of-the-modules) and [D-1042](../decisions.md#phase-3-domain-modelling-november-2026).

## Context

Ruling R3 had chosen PySide6 for the screens ([D-1043](../decisions.md#phase-3-domain-modelling-november-2026)). Claude then recommended Electron because it matches the Figma closely and because its screens are tested with Playwright, Storybook and axe.

## Decision

The screens are written in TypeScript with React and run in Electron. The Python core runs as a local service, which the window calls through a local API. PACHA makes a playable preview of every clip format that Chromium cannot play.

```mermaid
flowchart LR
    W["Electron window"] -->|"local API, key per launch"| C["Python core"]
    C -->|"job sheets over a pipe"| K["Models worker"]
```

## Consequences

PACHA runs as three processes: the Electron window, the Python core and the models worker. That count amends the single separate process of [D-1039](../decisions.md#technology-of-the-modules). Electron matches the Figma closely, and its screens are tested with Playwright, Storybook and axe. The obligations of Qt's licence, the LGPL, leave with PySide6. The costs are a third language, a local API to secure, more memory and the work of making previews.

## Governance

The local API answers only on the computer and takes a key per launch ([D-1050](../decisions.md#technology-of-the-modules), S9 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The window passes the checks of its own language: tsc in strict mode, ESLint, Prettier and the accessibility checks ([D-1105](../decisions.md#rules-of-the-code), [D-1106](../decisions.md#rules-of-the-code)). The project lead made the decision.

## Notes

Claude's recommendation rested on the Figma and the tests alone, since PySide6 is current and maintained. [D-1050](../decisions.md#technology-of-the-modules) fixes the libraries of the window and of the local API ([ADR-0014](0014-technology-of-each-bounded-context.md)). [D-1106](../decisions.md#rules-of-the-code) sets the accessibility rules of the screens ([ADR-0039](0039-accessibility-wcag-2-2-aa.md)). [D-1060](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) keeps PACHA in the system tray when the window closes ([ADR-0024](0024-closing-the-window-keeps-pacha-running.md)).
