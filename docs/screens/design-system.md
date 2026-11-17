# Design system: basic components that follow the Figma in both modes

<!-- markdownlint-disable MD013 -- table rows hold one fact per cell and cannot wrap at 80 characters -->

## Overview

This page describes the basic components of the window: the button, the chip button, the action bar, the badge, the notices, the page and card headers, the segmented control and the avatar. Each one follows its frame in the Figma file exactly ([D-1117](../decisions.md#how-the-coding-runs)), draws every colour through a design token so that it follows the light and the dark mode, and meets WCAG 2.2 level AA ([D-1106](../decisions.md#rules-of-the-code)). Storybook shows each component in each of its states, and the reference stories show the tokens. The code departs from the Figma only where the Figma lacks a state or conflicts with a decision, such as a pair of colours under the contrast that [D-1106](../decisions.md#rules-of-the-code) requires or a header wider than the window that [D-403](../decisions.md#phase-2-requirements-september-to-november-2026) fixes. Each refinement is listed below with its reason, so the Figma can be reconciled once at the end.

## Background

The following table defines each term that this page relies on, with one example from the components:

| Term | Definition | Example |
| --- | --- | --- |
| design token | A named value of the Figma's design system: a colour with one value per mode, a text style or a shadow. | «Neutros/tinta» becomes `--color-neutros-tinta`, `#142019` in the light mode and `#E7F0EA` in the dark one. |
| story | One state of one component, arranged in Storybook and tested in a browser. | The story `Busy` of the button shows its spinner and checks `aria-busy`. |
| Radix Primitives | React components that give dialogs, menus, radio groups and tooltips their keyboard and screen-reader behaviour, without a look of their own ([D-1106](../decisions.md#rules-of-the-code)). | The segmented control is a Radix radio group, so the arrow keys move its choice. |
| WCAG 2.2 level AA | The accessibility standard of the screens: text reaches 4.5 to 1 against its fill, icons and the visual cue of a state reach 3 to 1, and a target measures at least 24 by 24 px. | The red button's dark label reaches 4.9 to 1. |
| axe | A library that finds accessibility violations in a rendered page. | A story with pale grey text on white fails its test. |
| visual baseline | A screenshot that a reviewer approved against the Figma frame and that later runs must match within 0.1% of the pixels. | `components-button--types-1440-linux.png`. |
| relief | The solid shadow below a button, 5 px deep on a large button and 3 px on a medium one, which makes it look raised. | A pressed button sinks onto its relief. |
| reduced motion | The system setting that asks for no animation. The base style sheet then shortens every animation and transition to 0.01 ms ([D-1106](../decisions.md#rules-of-the-code)). | The busy spinner stops turning. |

## The page has no route and calls no operation

The components are a catalogue in Storybook, and no screen opens them yet. They call no operation of the local API, so the component tests need no fake API client. Each screen task uses them from `window/src/renderer/components/`, and the task of the forms and dialogs adds its components to this page.

## Each component has one file, one style sheet and one Figma frame

The following table lists the components. A screen gives each one its icon as a child, because the Phosphor package of the Figma is not yet a dependency (see «Open points»):

| Component | Files | Figma frame | What a screen sets |
| --- | --- | --- | --- |
| Button | `Button.tsx`, `button.css` | «Botón» [36:126], «Sistema de diseño · Botones» [72:330] | Five types, two sizes, an icon, a shortcut, a busy state. |
| Chip button | `Button.tsx`, `button.css` | «ver en la pantalla», «Ver las 2 por enviar» | A green or an amber tone, an icon before or after the label: the arrow of «ver en la pantalla» leads, and the chevron of «Ver las 2» follows. |
| Action bar | `ActionBar.tsx`, `action-bar.css` | «Acciones/Barra de acciones» [395:695] | Its place (screen, dialog or bare, without a line), an optional name and an optional group at the start, as in «Guardar · corregir · quitar». |
| Badge | `Badge.tsx`, `badge.css` | «Contenido/Insignia» [395:699] | Six tones, an icon or a dot. |
| Toast, notice, notification row, offline reminder | `Notice.tsx`, `notice.css` | «Contenido/Aviso» [395:703] | The notice's look, icon, text and action. |
| Page header | `PageHeader.tsx`, `page-header.css` | «Contenido/Encabezado de página» [395:702] | Title, description, actions and heading level. |
| Card header | `CardHeader.tsx`, `card-header.css`, `IconTile.tsx` | «Contenido/Encabezado de tarjeta» [395:701] | Title, subtitle, icon and its tone, note, action. |
| Segmented control | `SegmentedControl.tsx`, `segmented-control.css` | «Contenido/Segmentado» [395:700] | A name, two to five options, the chosen value, a layout (hugging, filling its column with options at their label's width, or equal-width options) and a regular or a compact size. |
| Avatar | `Avatar.tsx`, `avatar.css` | «Avatar» [395:692] | A name, a tone, one of seven sizes. |

The reference stories in `window/src/renderer/design-system/` show the colours, the text styles, the spacing, radii and shadows, and the glyphs, as the Figma frames «Sistema de diseño · Color», «· Tipografía», «· Espacio, radios, sombras y retícula» and «· Iconos» do.

## The button has six states

The following table gives each state of the primary button and what draws it:

| State | Look | How it is reached |
| --- | --- | --- |
| Normal | Amber fill, dark ink, relief below. | At rest. |
| Hover | The amber darkens a third of the way towards the relief colour. | The pointer is over the button. |
| Pressed | The button sinks onto its relief, which disappears. | The pointer or the Space and Enter keys hold the button down. |
| Keyboard focus | A 2 px ring in «Neutros/tinta», 3 px away from the button. | Tab or Shift+Tab reaches the button. |
| Busy | A spinner replaces the icon. The button stays in the keyboard order and ignores clicks and Enter, even in a form. | The screen sets `busy` while the action runs. |
| Disabled | 40% opacity, out of the keyboard order. | The screen sets `disabled`. |

The other four types follow the same states, with the hover colour mixed from their own fill.

## Refinements depart from the Figma where it lacks a state or conflicts with a decision

[D-1117](../decisions.md#how-the-coding-runs) allows a refinement where the Figma lacks a state or conflicts with a decision. The following table records each one for the Figma's reconciliation. For each refinement of a colour, `window/scripts/design-system.test.ts` checks that the Figma's pair fails its ratio and the code's pair passes:

| Refinement | Reason |
| --- | --- |
| The red button's label is the dark ink of the amber button, not white. | White on «Estados/error» reaches 3.3 to 1, under the 4.5 to 1 of [D-1106](../decisions.md#rules-of-the-code). The dark ink reaches 4.9 to 1. Hover lightens the red. |
| Amber and red avatars carry dark initials, and the green avatar uses «Estados/avance» instead of «Marca/hoja». | White on amber reaches 2.2 to 1, on red 3.3 to 1 and on «Marca/hoja» 4.3 to 1. The dark ink reaches 7.4 and 4.9 to 1, and white on «Estados/avance» 5.1 to 1. |
| The subtitle of a card header uses «Neutros/tinta 2», not «Neutros/tinta 3». | [D-1106](../decisions.md#rules-of-the-code) keeps «Neutros/tinta 3» away from text. It reaches 3.0 to 1 on white, and «Neutros/tinta 2» 7.3 to 1. |
| The label of the green chip button uses «Estados/éxito tinta», not «Marca/hoja». | «Marca/hoja» reaches 3.8 to 1 on the pale green, and «Estados/éxito tinta» 5.8 to 1. |
| The unread dot of a notification uses «Marca/ámbar ícono», not «Marca/ámbar». | The dot is a graphic that tells the state, and «Marca/ámbar» reaches 2.2 to 1 on white against the 3 to 1 of WCAG 2.2. «Marca/ámbar ícono» reaches 3.6 to 1. A hidden «No leído» tells a screen reader the same. |
| The action of a toast turns to «Marca/ámbar texto» in the dark mode. | The toast sits on «Neutros/superficie inversa», where «Marca/ámbar» reaches 7.6 to 1 in the light mode and 4.0 to 1 in the dark one. «Marca/ámbar texto» reaches 5.3 to 1. |
| The chosen segment carries a 1 px ring in «Neutros/tinta 2». | The white fill stands 1.16 to 1 from the track, under the 3 to 1 that WCAG 2.2 asks of the visual cue of a state. The ring reaches 6.3 to 1. |
| The close button of the offline reminder measures 24 px, where the Figma draws 22 px. | WCAG 2.2 asks for targets of at least 24 by 24 px. |
| The offline reminder takes «Estados/aviso línea» for its line and its icon tile and for the chip's line. | The Figma draws them in #EBCB7A, #F6DC9A and #E2C06A, which have no variable, and the design system that [D-1117](../decisions.md#how-the-coding-runs) keeps draws every colour through one. |
| A pressed button sinks onto its relief, and the four other types change their fill on hover. | The Figma draws the hover and pressed states for the amber button only, and its pressed look equals its normal look. |
| A busy button keeps the focus and ignores clicks and Enter. | The Figma's «Trabajando» draws a look and no behaviour. Ignoring clicks stops a slow action from running twice. |
| The buttons of a page header wrap under its title where they and the title block's minimum of 17 rem, 238 px, no longer fit on one line: below 598 px for the Figma's two buttons and below 873 px for its three. | The Figma draws no wrapped header. Its «640 · 2 botones» keeps the title block on one line at 279 px, which the code reproduces, and its three buttons need 623 px, so they would run past a window of 640 px ([D-403](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The text of «Aviso breve (dividir)» is a column of 520 px, as in the other toasts. | The Figma draws the toast's text at two widths: 520 px in two frames and 500 px in «dividir», the width that it takes in the design tool. [D-1117](../decisions.md#how-the-coding-runs) asks for the Figma exactly, which cannot hold for both, so the code keeps the 520 px of the two and the two «Deshacer» stand together. A hint longer than the column wraps to a second line, as in the Figma. |
| The Figma's tag «Variantes y excepciones · UC-19» is no component, so the action bars show seven of the frame's eight variants. | The tag is a note for the designers, not a state of the bar, and the eighth bar repeats the second with it. |

## Open points

| Point | How it was settled |
| --- | --- |
| The Figma draws its icons from the Phosphor set, whose package had its last release on 22 May 2025, older than the twelve months that [D-1051](../decisions.md#technology-of-the-modules) allows. | Each component takes its icon as a child. `icons.tsx` holds a small set of stroke glyphs that the stories and the spinner use. A task that settles the icon set replaces them without changing a component. |
| The brief notices need timing: when a toast appears and leaves. | `Toast` only draws the notice. A toast with an action stays until the person acts, so a slow reader does not lose the action (WCAG 2.2, criterion 2.2.1). The task of the forms and dialogs adds the timing. |
| The Figma's hover colour of the amber button, #D6950F, has no variable. | `button.css` mixes it from «Marca/ámbar» and «Marca/ámbar profundo», which gives the same colour within two steps of a channel. |

## Tests check each component in a browser and against the tokens

The following table lists what checks the components, with the tool and the place:

| Check | Tool | What fails it |
| --- | --- | --- |
| Component behaviour: names, keyboard, busy and disabled states, headings | Vitest and Testing Library, `Button.test.tsx` and its siblings | A name that includes the icon or the shortcut, a busy button that runs its action. |
| Every story in Chromium, with axe | Storybook and its accessibility add-on, set to fail on a violation ([D-1106](../decisions.md#rules-of-the-code)) | Any axe violation, a height or a width that departs from the Figma. |
| Tokens, contrast and refinements | `window/scripts/design-system.test.ts` | A hand-written colour, an unknown variable, a pair under its ratio in either mode, a Figma fill that differs from its token. |
| Journeys in Chromium: axe on nine galleries in both modes, one keyboard path, a real hover and press, no sideways scroll at 1440, 1024 and 640 px | Playwright on the built Storybook, `window/e2e/design-system.spec.ts` | A violation, a ring that is not 2 px at 3 px, a gallery wider than the window. |
| Visual baselines of eight galleries at 1440, 1024 and 640 px in the light mode, of the three 640 px page headers at 1440 px, and of two galleries at 1440 px in the dark mode | Playwright's screenshot comparison, on Linux only ([D-1119](../decisions.md#rules-of-the-code)) | More than 0.1% of the pixels differ, or a new baseline that no reviewer approved. |
