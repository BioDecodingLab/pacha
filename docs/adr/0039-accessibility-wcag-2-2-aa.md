<!-- markdownlint-disable MD013 -- table rows cannot wrap at 80 characters, and each paragraph stays on one line of source -->

# ADR-0039: Meet WCAG 2.2 level AA on every screen

## Overview

This record sets the accessibility rules of the screens: WCAG 2.2 at level AA, the libraries that give controls their behaviour, the catalogue of components and the checks. [D-1106](../decisions.md#rules-of-the-code) sets them. The page also gives the two rules on text size and on one colour.

## Background

Codes cite their sources. The following list gives each kind of code that this page uses:

- D-nnnn: a decision of the decision history, cited with its reason in words.

The following table defines each term this page relies on:

| Term | Definition | Example |
|---|---|---|
| WCAG 2.2, level AA | The Web Content Accessibility Guidelines, version 2.2, at the level that every screen of PACHA meets ([D-1106](../decisions.md#rules-of-the-code)). | A screen works with the keyboard alone. |
| contrast | The ratio between the colour of a text and its background; text needs at least 4.5 to 1 ([D-1106](../decisions.md#rules-of-the-code)). | Dark green text on a light background passes. |
| Radix Primitives | The component library whose dialogs, menus and other controls bring their own keyboard and screen-reader behaviour ([D-1106](../decisions.md#rules-of-the-code)). | A dialog traps the focus without custom code. |
| Storybook | The catalogue where every component is arranged and seen in each of its states, with its accessibility add-on ([D-1106](../decisions.md#rules-of-the-code)). | A button story shows its disabled state. |
| axe | The accessibility checker that runs on every screen in the end-to-end tests ([D-1106](../decisions.md#rules-of-the-code)). | It fails a journey on a missing label. |
| jsx-a11y | The ESLint rules for accessibility, applied while the code is written (section 3 of the coding rules). | It flags an image without text. |
| Figma token | A named colour or style of the design file; the screens take their look from the tokens (section 3 of the coding rules). | The token «Neutros/tinta 3» is a grey. |

## Status

Accepted. The project lead made this decision. The libraries are Claude's choice, which the project lead may reopen.

## Context

Big organisations will use the interface, so it must be intuitive, hard to use incorrectly and readable (section 1 of the coding rules). The Figma holds colours and text styles that do not all reach the contrast that text needs.

## Decision

The screens meet WCAG 2.2 at level AA: every screen works with the keyboard alone, text has a contrast of at least 4.5 to 1, and colour never carries a meaning alone. Radix Primitives give dialogs, menus and other controls their keyboard and screen-reader behaviour. Storybook is the catalogue where every component is arranged and seen in each of its states, with its accessibility add-on, and axe checks every screen in the end-to-end tests. No text is smaller than 12 pixels, and the colour «Neutros/tinta 3» never colours text.

## Consequences

«Neutros/tinta 3» on «Neutros/fondo» reaches about 2.8 to 1, below the 4.5 to 1 that text needs. The Figma's smallest text styles, 9 to 11 pixels, become 12 pixels in code.

## Governance

The following checks run on the screens (section 3 of the coding rules):

- jsx-a11y while the code is written.
- The Storybook accessibility add-on on every component story.
- @axe-core/playwright on every screen of every journey.
- One keyboard-only path per journey in Playwright.

A failing check fails review ([D-1105](../decisions.md#rules-of-the-code)). The project lead may reopen the choice of libraries.

## Notes

[D-1049](../decisions.md#technology-of-the-modules) chose Electron and the end-to-end tools ([ADR-0013](0013-electron-window-and-python-core.md)). [D-1105](../decisions.md#rules-of-the-code) lists the lint tools for TypeScript ([ADR-0038](0038-lint-and-format-every-file.md)). Section 3 of the coding rules adds the targets: icons and control borders at least 3 to 1, targets of at least 24 by 24 pixels, a visible focus ring and the reduced-motion setting.
