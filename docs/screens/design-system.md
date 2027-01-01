# Design system: the components that follow the Figma in both modes

<!-- markdownlint-disable MD013 -- table rows hold one fact per cell and cannot wrap at 80 characters -->

## Overview

This page describes the components of the window. The basic ones are the button, the chip button, the action bar, the badge, the notices, the page and card headers, the segmented control and the avatar. The form controls, the data table with its figures, the dialogs, the bands and the timed brief notices follow them. Each one follows its frame in the Figma file exactly ([D-1117](../decisions.md#how-the-coding-runs)), draws every colour through a design token so that it follows the light and the dark mode, and meets WCAG 2.2 level AA ([D-1106](../decisions.md#rules-of-the-code)). Storybook shows each component in each of its states, and the reference stories show the tokens. The code departs from the Figma only where the Figma lacks a state or conflicts with a decision, such as a pair of colours under the contrast that [D-1106](../decisions.md#rules-of-the-code) requires or a header wider than the window that [D-403](../decisions.md#phase-2-requirements-september-to-november-2026) fixes. Each refinement is listed below with its reason, so the Figma can be reconciled once at the end.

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
| reduced motion | The system setting that asks for no animation. The base style sheet then shortens every animation to 0.01 ms and drops every transition, so a chosen chip and its text change colour together ([D-1106](../decisions.md#rules-of-the-code)). | The busy spinner stops turning. |
| brief notice | A dark pill at the foot of the window that tells the result of an act and leaves by itself. | «Cambios guardados.» leaves after 5 seconds. |
| band | A pale line across a screen that states a fact while the screen is open. | «62 dudas esperan fuera de un lote de revisión». |
| veil | The translucent layer that dims the page behind a modal dialog. | «Neutros/velo» behind «Unir Animal 1 y Animal 2». |

## The page has no route and calls no operation

The components are a catalogue in Storybook, and no screen opens them yet. The components call no operation of the local API, so the component tests need no fake API client. Each screen task uses them from `window/src/renderer/components/`.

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
| Card header | `CardHeader.tsx`, `card-header.css`, `IconTile.tsx` | «Contenido/Encabezado de tarjeta» [395:701] | Title, subtitle, icon and its tone (warning, success, info, violet or neutral), note, action. |
| Segmented control | `SegmentedControl.tsx`, `segmented-control.css` | «Contenido/Segmentado» [395:700] | A name, two to five options, the chosen value, a layout (hugging, filling its column with options at their label's width, or equal-width options) and a regular or a compact size. |
| Avatar | `Avatar.tsx`, `avatar.css` | «Avatar» [395:692] | A name, a tone, one of seven sizes. |
| Text field, search field | `TextField.tsx`, `field.css` | «Sistema de diseño · Formularios» [72:510], «campo» [73:375] | Label, hint after the label, example text, icon, optional mark, a check that is an error with its message, a warning or a valid value, disabled. |
| Select | `SelectField.tsx`, `field.css`, `menu.css` | «Lista desplegable» [72:546] | Label, hint after the label, options, chosen value, example text, an icon before the value, a check that is an error with its message and icon, a warning or a valid value, disabled. A Radix select; its label may stay hidden for assistive tools. |
| Switch | `Switch.tsx`, `switch.css` | «Interruptores» [72:574] | Label, state, disabled. A Radix switch. |
| Choice chips | `ChoiceChips.tsx`, `choice-chips.css` | «Opciones» [72:602] | A name, options, the chosen values, and a tick that draws a chosen chip blue with a check, as [individuals.md](individuals.md) uses it. A Radix toggle group. |
| Slider | `Slider.tsx`, `slider.css` | «Deslizador» [72:620] | Label, value, bounds, step, how the value is written. A Radix slider. |
| Figure card, progress bar | `StatCard.tsx`, `stat-card.css`, `ProgressBar.tsx`, `progress-bar.css` | «Sistema de diseño · Datos» [73:218] | Label, icon and tone, figure, warning note, neutral detail; a bar's label, count, whole and tone. |
| Data table, pages, filter menu | `DataTable.tsx`, `data-table.css`, `FilterMenu.tsx` | «tabla» [73:370] | Title, tools, columns with their Figma widths, rows with an optional note across every column, empty state with or without the header row, foot; current page; ticked values. The filter is a Radix menu. |
| Row menu dots | `Dots.tsx` | Frames `52:2737` and `52:3857` | No inputs. The button around the three dots names them. |
| Empty state | `EmptyState.tsx`, `empty-state.css` | «estado vacío» [73:443] | Icon or a picture of the frame's own, title and its heading level, explanation, action. |
| Dialog | `ConfirmDialog.tsx`, `dialog.css` | «Sistema de diseño · Diálogos y avisos» [78:9970] | Plain or destructive, icon, title, consequence, decision, the name to type, busy. A Radix dialog. |
| Dialog with a body | `FrameDialog.tsx`, `frame-dialog.css`, `dialog.css` | The dialogs of [surveys.md](surveys.md), [field-register-import.md](field-register-import.md), [individuals.md](individuals.md), [assign-batches.md](assign-batches.md) and [conversation.md](conversation.md) | Title, line, a tile in amber, blue, green or red, a body, and a width of 560 px for a dialog of a conversation, 600 px for most, 680 px for a form, 760 px for a dialog of choices or 880 px for a table. A Radix dialog. |
| Band | `Banner.tsx`, `banner.css` | «Avisos breves y bandas» [78:10045] | Four tones, icon, text, role. |
| Brief notices | `BriefNotices.tsx`, `notice.css` | «Aviso breve · guardado» [178:15231] | `useBriefNotices().show` with a text, an icon and an optional action. Radix toasts. |
| Breadcrumbs | `Breadcrumbs.tsx`, `breadcrumbs.css` | «Navegación/Migas» [395:690] | The crumbs; a crumb with a level of its own opens it. The frame's page lists the refinements: [application-frame.md](application-frame.md). |
| Search box | `SearchBox.tsx`, `search-box.css` | «Navegación/Buscar» [368:43778] | What the search opens, and the box or the glass alone. |
| Person's card | `PersonCard.tsx`, `person-card.css` | «Navegación/Persona» [379:78676] | The name, the roles in words and the avatar's tone. The icon rail draws the avatar alone, as a button. |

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

## The forms, the table, the dialogs and the brief notices change by state

The following table gives the states that a screen meets, beyond the button's:

| Component | State | What the person sees and hears |
| --- | --- | --- |
| Text field | Rest, focus, error, warning, valid, disabled | A 1.5 px grey line, a 2 px amber line on focus, and a grey fill that leaves the keyboard order when disabled. An error, a warning and a valid value add a line and an icon; the first two show their message under the field, read with it, and a valid value hides it. |
| Select | Closed, open | The chosen value and a caret; a list that the arrow keys, Home, End and letters move through. |
| Switch and choice chips | On, off | The thumb at the right on green, or at the left with a ring; a chosen chip, dark with white text in the light mode and pale with dark text in the dark one, or an unchosen chip in the surface's colour with a grey line. A screen reader hears «on», «pressed». |
| Data table | 1024 px and wider, below 1024 px, no row | A table whose first cell names its row; one card per row with the columns' names ([D-403](../decisions.md#phase-2-requirements-september-to-november-2026)); the empty state. |
| Progress bar | Done, nothing done | A full track, read as «100 %», only once the count reaches its whole, an infinite count over an infinite whole included; an empty track, read as «0 %», when nothing is done or the whole is zero or less. |
| Pages and filter | First or last page, values ticked | The step outside the pages is off; the button reads «Estado · 2». A button whose label names the ticked value drops the count and takes a dark fill. |
| Dialog | Plain, destructive, closed | The focus starts on Cancel; the red decision stays off until the typed name matches; Escape or Cancel closes it and the focus returns to the control that opened it. |
| Brief notice | Without an action, with one | The notice leaves after 5 seconds, and the timer stops while the pointer or the focus rests on it; a notice with an action stays until the person acts or presses Escape. F8 moves the focus to the notices. |

## Refinements depart from the Figma where it lacks a state or conflicts with a decision

[D-1117](../decisions.md#how-the-coding-runs) allows a refinement where the Figma lacks a state or conflicts with a decision. The following table records each one for the Figma's reconciliation. For each refinement of a colour, `window/scripts/design-system.test.ts` checks that the Figma's pair fails its ratio and the code's pair passes:

| Refinement | Reason |
| --- | --- |
| The red button's label is the dark ink of the amber button, not white. | White on «Estados/error» reaches 3.3 to 1, under the 4.5 to 1 of [D-1106](../decisions.md#rules-of-the-code). The dark ink reaches 4.9 to 1. Hover lightens the red. |
| Amber and red avatars carry dark initials, and the green avatar uses «Estados/avance» instead of «Marca/hoja». | White on amber reaches 2.2 to 1, on red 3.3 to 1 and on «Marca/hoja» 4.3 to 1. The dark ink reaches 7.4 and 4.9 to 1, and white on «Estados/avance» 5.1 to 1. |
| The subtitle of a card header uses «Neutros/tinta 2», not «Neutros/tinta 3». | [D-1106](../decisions.md#rules-of-the-code) keeps «Neutros/tinta 3» away from text. «Neutros/tinta 3» reaches 3.0 to 1 on white, and «Neutros/tinta 2» 7.3 to 1. |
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
| The example text of a field, «opcional», the table's header, second lines, description and count, and the gallery headings use «Neutros/tinta 2», not «Neutros/tinta 3». | [D-1106](../decisions.md#rules-of-the-code) keeps «Neutros/tinta 3» away from text, and it reaches 3.0 to 1 on white. |
| The focus line of a field, and the ring of the slider's thumb, take «Marca/ámbar ícono», not «Marca/ámbar». | «Marca/ámbar» reaches 2.2 to 1 on white, under the 3 to 1 that WCAG 2.2 asks of a focus indicator and of the control that shows a value. «Marca/ámbar ícono» reaches 3.6 to 1. |
| The neutral detail of a figure card uses «Neutros/tinta 2», not «Neutros/tinta 3» as in frame 58:4906. | [D-1106](../decisions.md#rules-of-the-code) keeps «Neutros/tinta 3» away from text, and it reaches 3.0 to 1 on white. |
| A field's error message and the note of a figure card use «Estados/error tinta», not «Estados/error». | «Estados/error» reaches 3.3 to 1 on white; «Estados/error tinta» reaches 7.5 to 1. The red line and icon keep «Estados/error», which an icon may use at 3 to 1. |
| The line of a field with a warning takes «Estados/aviso tinta», not «Estados/aviso línea» of frame 881:114357. | «Estados/aviso línea» reaches 1.6 to 1 on white, under the 3 to 1 of a control's edge ([D-1106](../decisions.md#rules-of-the-code)). |
| The off thumb of a switch carries a ring: «Neutros/tinta 2» in the light mode, the dark inverse surface in the dark one. | The white thumb stands 1.5 to 1 from the grey track; the ring reaches 5.0 and 6.1 to 1. |
| The red progress fill is «Estados/error fuerte» in the light mode. | «Estados/error» stands 2.7 to 1 from the light track; «Estados/error fuerte» reaches 5.4 to 1, and «Estados/error» 4.1 to 1 on the dark track. |
| A disabled field takes «Neutros/fondo». | The Figma's #F1F3EF has no variable, and «Neutros/fondo» is within two steps of each channel. A disabled field keeps one line, as an input does, where the Figma wraps its address. |
| The resting line of a text field, a search field, a select, the choice chips, the page buttons and the filter button takes «Neutros/tinta 2», not «Neutros/línea». | «Neutros/línea» stands 1.25 to 1 from white and 1.14 to 1 from the page, and 1.47 to 1 from the dark field, under the 3 to 1 that WCAG 2.2, criterion 1.4.11, asks of a control's edge ([D-1106](../decisions.md#rules-of-the-code)). «Neutros/tinta 2» reaches at least 6.6 to 1 on both surfaces in both modes; the table's outline and row lines keep «Neutros/línea», since they edge no control. |
| In the dark mode the chosen chip and the current page turn pale: «Neutros/tinta» with text in «Neutros/superficie». | The Figma's dark fill, «Neutros/superficie inversa», stands 1.76 to 1 from the other chips, under the 3 to 1 of the visual cue of a state. The pale fill reaches 13.6 to 1 from them, and its text 13.6 to 1. |
| Every choice chip and every page button keeps one height, 32 and 30 px. | The Figma draws the chosen chip and the current page 2 px shorter, without a line, so a row would move when the choice changes. |
| The pages carry a caret to the left before them and one to the right after them. | The Figma draws one caret pointing down, which reads as a menu, and no way to the next page. |
| The filter button adds the count of ticked values, «Estado · 2», unless its label names them. | The Figma component «filtro Estado» draws no ticked state. The words name the filter in force, since colour never carries a meaning alone ([D-1106](../decisions.md#rules-of-the-code)). |
| A button whose label names its value takes «Neutros/tinta» with text in «Neutros/superficie», as frame 975:186454 of «Secuencias» draws a set filter. | The frame's dark fill follows the chosen chip's rule, so that the set state also shows in the dark mode. |
| The open list of a select and of a filter takes the card's look: white, a line, a 12 px radius, the pop-up shadow, and rows of 36 px; a ring marks the row under the keyboard. | The Figma draws neither list. |
| Below 1024 px a table shows one card per row. | The Figma draws no narrow table, and [D-403](../decisions.md#phase-2-requirements-september-to-november-2026) asks for cards. The card keeps the row's line, padding and type. |
| A dialog opens over the veil «Neutros/velo», and its bar keeps the 18 px above the buttons of the dialogs frame. | The Figma draws the dialogs on the page, without the modal state. |
| A brief notice with an action keeps the toast's 520 px column of «Contenido/Aviso». | The dialogs frame draws its two toasts hugging their text, while «Contenido/Aviso» and «Aviso breve · guardado» set a 520 px column; the code keeps one rule for every toast. |
| The paw row of «Cifras, avance y personas» is not built. | The row counts the sequences of a batch, which the batch screen defines; there the current paw, amber beside green, needs a cue beyond colour ([D-1106](../decisions.md#rules-of-the-code)). |
| The Figma's tag «Variantes y excepciones · UC-19» is no component, so the action bars show seven of the frame's eight variants. | The tag is a note for the designers, not a state of the bar, and the eighth bar repeats the second with it. |

## Open points

| Point | How it was settled |
| --- | --- |
| The Figma draws its icons from the Phosphor set, whose package had its last release on 22 May 2025, older than the twelve months that [D-1051](../decisions.md#technology-of-the-modules) allows. | Each component takes its icon as a child. `icons.tsx` holds a small set of stroke glyphs that the stories and the spinner use. A task that settles the icon set replaces them without changing a component. |
| The brief notices need timing: when a toast appears and leaves. | `BriefNoticeProvider` shows each notice for 5 seconds: three to read a notice of about ten words, and two more to find it at the foot of the window. Radix stops the timer while the pointer or the focus rests on it. A notice with an action stays until the person acts, so a slow reader does not lose the action (WCAG 2.2, criterion 2.2.1). |
| The frames draw no tabs, tooltips, popovers or comboboxes. | None is built; the screen task that needs one builds it on Radix Primitives ([D-1106](../decisions.md#rules-of-the-code)). |
| The Figma's hover colour of the amber button, #D6950F, has no variable. | `button.css` mixes it from «Marca/ámbar» and «Marca/ámbar profundo», which gives the same colour within two steps of a channel. |

## Tests check each component in a browser and against the tokens

The following table lists what checks the components, with the tool and the place:

| Check | Tool | What fails it |
| --- | --- | --- |
| Component behaviour: names, keyboard, busy and disabled states, headings, the table's layouts, the typed name, the notices' timing | Vitest and Testing Library, `Button.test.tsx` and its siblings, with fast-check properties of the page list, the progress share and the chips' order | A name that includes the icon or the shortcut, a busy button that runs its action, a destructive action that runs before the name matches, a notice that stays or leaves at the wrong time. |
| Every story in Chromium, with axe | Storybook and its accessibility add-on, set to fail on a violation ([D-1106](../decisions.md#rules-of-the-code)) | Any axe violation, a height or a width that departs from the Figma. |
| Tokens, contrast and refinements | `window/scripts/design-system.test.ts` | A hand-written colour, an unknown variable, a pair under its ratio in either mode, a Figma fill that differs from its token. |
| Journeys in Chromium: axe on twelve galleries and four window stories in both modes, keyboard paths through the buttons, the form controls and a destructive dialog, the table's cards below 1024 px, a real hover and press, no sideways scroll at 1440, 1024 and 640 px, the colours of a chosen option and a toggled switch under reduced motion | Playwright on the built Storybook, `window/e2e/design-system.spec.ts` | A violation, a ring that is not 2 px at 3 px, a focus order out of place, a dialog that keeps the focus after Escape, a gallery wider than the window, a transition that a choice or a toggle starts under reduced motion. |
| Visual baselines of eleven galleries and four window stories at 1440, 1024 and 640 px in the light mode, of the three 640 px page headers at 1440 px, and of five galleries at 1440 px in the dark mode | Playwright's screenshot comparison, on Linux only ([D-1119](../decisions.md#rules-of-the-code)) | More than 0.1% of the pixels differ, or a new baseline that no reviewer approved. |
