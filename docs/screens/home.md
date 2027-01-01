# Home and search: what awaits each person, and finding it by name

<!-- markdownlint-disable MD013 -- table rows hold one fact per cell and cannot wrap at 80 characters -->

## Overview

This page describes «Inicio», the screen that the window opens at its start, and «Buscar en PACHA», which Ctrl K opens. Together they serve [UC-51](../use-cases/UC-51.md). The home shows each person the frame of their role, and the search finds by name what their roles let them see. The running core serves the pending work of Annotation, of membership and of the field register. It serves no work of Models and datasets until [#439](https://github.com/BioDecodingLab/pacha/issues/439), and no search by name until [#437](https://github.com/BioDecodingLab/pacha/issues/437). In the application the search says so and keeps its actions.

## Background

The following table defines the terms this page uses:

| Term | Definition | Example |
|---|---|---|
| Frame of a role | The layout that the Figma draws for one kind of person. | The coordinator's frame has a strip of stages that the annotator's lacks. |
| Next thing | The item that PACHA puts first for one role ([UC-51](../use-cases/UC-51.md), step 2). | «62 dudas esperan tu revisión». |
| Pending item | A piece of work that waits for one role, shown with its count. | «Asignaciones sin respuesta», 2. |
| Yearly line | The question a coordinator answers once a year about the field register's typed notes and recorded audio ([D-1010](../decisions.md#phase-2-requirements-september-to-november-2026)). | «¿Siguen haciendo falta las notas escritas y los audios del registro de campo?» |

## The route and the frames

The home is the route `#/inicio` and the first row of «Mi trabajo», so a volunteer sees the next step with no click. An address that names no screen opens it. The following table gives the frame that each set of roles sees:

| Roles | Frame | Figma frame |
|---|---|---|
| Coordinator, alone or with other roles | Stages, founding steps, next thing by role, notices, pending items, the week and the activity. | [52:2415] |
| Annotator only | The batch they hold, the answers of the week, the answers to their doubts, notices, the activity and running tasks. | [48:1489] |
| Expert, specialist, ML practitioner, or several of these with annotator | One dark card per next thing, «Para ti hoy», the week, the activity and the notices. | [191:16621], [191:16740], [191:16815] |
| No role | The card «Eres un miembro que espera un rol», only while the person holds no role; the home reads none of the organisation's work ([D-933](../decisions.md#phase-2-requirements-september-to-november-2026)). A role that arrives while PACHA is open replaces the card with the work of that role ([sign-in](application-frame.md)). | [961:187317] |

## The operations the screen calls

The following table gives each call and when the window makes it:

| Operation | When |
|---|---|
| `get_pending_work` | The home opens, again when the core announces new notices or background tasks, and after a coordinator saves the commitment. |
| `list_notices`, filter `Unread` | With the same moments. |
| `get_last_synchronisation` | With the same moments; a figure that may be out of date brings up the offline band. |
| `get_person` | A coordinator's home shows a notice whose words name a person, once for each person; the core admits coordinators alone ([D-190](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| `get_open_assignment` | The work holds a batch to annotate, and again when the held batches or their counts change. The card and «Seguir anotando» speak of that batch, and «Devolver el lote» closes it ([UC-05](../use-cases/UC-05.md)). |
| `get_what_to_start` | Nothing awaits an annotator or an expert, who may take a batch or a review batch ([D-414](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| `get_register_erasure_preview` | A coordinator answers «No» to the yearly line. |
| `write_confidentiality_commitment` | A coordinator saves the confidentiality commitment in its dialog over the home ([UC-46](../use-cases/UC-46.md), step 4; [D-959](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| `answer_register_notes_line` | The person answers «Sí», or confirms the preview of a «No» ([D-900](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| `list_matches` | Each new text in the search, for a person with a role ([D-866](../decisions.md#phase-2-requirements-september-to-november-2026)). |

The card «Lo que PACHA está haciendo» and its dialog come from the [background-work screens](background-work-and-notices.md), which call `list_background_tasks`. The screen «Avisos» of the same page marks notices read, so the home calls no `mark_notices_read`. The hand-back dialog makes its own calls, which [its page](hand-back-a-batch.md) lists.

## The steps left of the founding

The card «Prepara tu organización» lists the steps of [UC-46](../use-cases/UC-46.md) step 4 that are left, and each one is a button. The following table gives what each step opens ([D-1114](../decisions.md#how-the-coding-runs), the ruling of 31 December 2026, which stays reopenable):

| Step | What it opens |
|---|---|
| «Escribir el compromiso de confidencialidad» | The [commitment dialog](found-the-organisation.md) over the home. |
| «Invitar personas» | `#/personas` |
| «Dar la tabla de especies» | `#/especies`, the [species list](observation-fields.md). |
| «Importar el registro de cámaras» | `#/camaras` |
| «Conectar Epicollect» | `#/campanas` |
| «Importar el archivo de tarjetas» | `#/tarjetas` |
| «Revisar la regla de consenso» | `#/regla` |

After a save, the home reads the pending work again, and the step leaves the list. When the button that held the focus leaves with it, the focus goes to the title of the card, or to the greeting if no step is left. A button of «Lo siguiente, por rol» stays on the screen and keeps the focus while the next thing of its role still has a button.

The core ranks the first step left as the next thing, and the card of «Lo siguiente, por rol» opens that step. On the last card of the [founding](found-the-organisation.md), only the commitment has a button. The other steps stay text there, because leaving the card loses the recovery code, which PACHA shows once.

## How the screen covers UC-51

The following table gives what the person meets in each flow:

| Flow | What the window does |
|---|---|
| Main | Draws the frame of their roles from `get_pending_work`, and names the next thing of an annotator whatever its kind. Opening the home records nothing. |
| V1 | A pending item, or its button, opens the screen of its use case, and the held batch opens at `#/seguir` on its canvas. An item whose use case has no screen yet has no control. |
| V2 | The home shows two unread notices, each with the title that «Avisos» gives it, and leads to «Avisos». There the person filters and marks them. |
| V3 | Ctrl K or the box of the top bar opens the search. A match opens the screen of its kind, and one without a screen says «Todavía sin pantalla»; until version 0.5.0 the window [hides the search](application-frame.md#the-window-hides-each-part-that-a-later-version-brings). |
| V4 | A card says «No te espera nada» and counts the batches on offer, with PACHA's recommendation only when the core sends one. An annotator's greeting then says «No tienes trabajo pendiente.» |
| V5 | The card of a member awaiting a role. |
| V6 | «Sí» records the answer at once. «No» first shows the visits, typed notes and recordings that would go, and records after «Confirmar». |
| E1 | An amber band gives the last synchronisation and warns about the counts that depend on others. |

A person may hold two batches, since a coordinator may name someone who already holds another one ([UC-07](../use-cases/UC-07.md), step 3). No screen has an address for one batch, so every next-thing card names the batch that «Seguir anotando» opens, which `get_open_assignment` gives. The card takes its count of sequences left from the pending item of that batch, which counts what the canvas counts. The count of `get_open_assignment` follows the same rule but leaves out a sequence that the assignment does not cover, so the card takes that count only when no item has the code. The other batch waits among the pending items with its count and no button.

An annotator who holds a batch also meets «Devolver el lote» under «Seguir anotando». The button opens the [hand-back dialog](hand-back-a-batch.md) over the home, which keeps its result while the home reads again. Leaving the batch there opens «Anotar».

The search lists actions by role above the matches. After a name the first match is the active row, and while nothing matches no row is active, so Intro opens nothing. The arrows move by one row, Tab moves to the next group, Intro opens the active row and Escape closes. The list scrolls with the active row, so the person sees what Intro opens. A coordinator is offered no screen for a sequence, because Consult sequences ([D-506](../decisions.md#phase-2-requirements-september-to-november-2026)) has none until [#311](https://github.com/BioDecodingLab/pacha/issues/311).

## The states the screen shows

Each state has a Storybook story in `screens/home/Home.stories.tsx`, except «Falta saber quién eres». The window opens the [sign-up](sign-up.md) for a computer with no person, so the home shows that state only until the address changes. The journey checks each story of the home with axe and compares the drawn ones with their baselines. The following table gives the states beyond the frames of the roles:

| State | What shows |
|---|---|
| The core shows no pending work | A band says so. The greeting keeps a button to the person's screen, and the notices stay. |
| No person has entered | «Falta saber quién eres» and no search, until the window opens the [sign-up](sign-up.md). |
| A refused yearly answer | A red band says why, and the question stays. |
| Every founding step left | The seven steps, each as a button (story `FoundingSteps`). |
| The commitment | The dialog over the home (story `Commitment`). |

## Refinements of the Figma, with their reasons

The window departs from the frames where no operation gives the data or a frame conflicts with a decision ([D-1117](../decisions.md#how-the-coding-runs)). The following table gives each departure on the home:

| Departure | Reason |
|---|---|
| The coordinator's greeting says «Lo que espera a tu coordinación.» | No operation gives the progress of the monitoring that the frame's sentence names. |
| No «Personas anotando» card, table of batches, stage notes or bar of the founding steps. | `get_pending_work` carries none of these figures. |
| The founding card lists only the steps left. | The items name no finished step. |
| Each step with a screen or a dialog is a button with an arrow after its name, where frame [52:2415] draws chips with no control. | A founder finds the screen of the next step ([D-1114](../decisions.md#how-the-coding-runs), the ruling of 31 December 2026), and the arrow tells the button without colour ([D-1106](../decisions.md#rules-of-the-code)). |
| The role chips read «Coordinador» and «Experto», where frame [52:2415] writes «Coordinadora» and «Experta». The expert's greeting says «como experto» and the access card «Especialista invitado», where frames [191:16621] and [191:16740] write the feminine forms. | PACHA records no gender, so a role reads in one form ([D-1114](../decisions.md#how-the-coding-runs), the same ruling). |
| The strip shows three stages, «Lotes abiertos», «Dudas en revisión» and «Campos Final», where frame [52:2415] draws five. | Media holds the cards to import and the sequences without a batch, and no view counts them yet. The window writes each name from the identifier that the core sends ([D-1063](../decisions.md#rules-of-the-code)) and draws no stage that it cannot name. |
| The annotator's greeting and panel name the batch and no next sequence, and the chip gives no difficulty. | For a held batch, `get_pending_work` sends its code alone ([D-1114](../decisions.md#how-the-coding-runs)). |
| The annotator's panel is plain forest, without the photo or a progress bar. | The photo waits for the organisation's grant ([D-1082](../decisions.md#repository-release-and-documents)), and no figure gives the batch's size. |
| No key «A» on «Seguir anotando». | PACHA has no such shortcut. |
| A notice of the annotator shows one line. | The screen words a notice as «Avisos» does, from its one text. |
| Doubt answers show the item without the experts' words, and «Ver la conversación» opens «Conversaciones», never one conversation. | `get_pending_work` carries no message, and an item names its sequence by its code with no identifier. The planner ruled so on 24 December 2026 under [D-1114](../decisions.md#how-the-coding-runs), and the ruling stays reopenable. |
| The card of a next thing gives the code or the name that the core sends, and its reason names the kind beside the wait. Frame [52:2415] writes one sentence that also says the role of the person it names. | The item carries no sentence and no role of the person it names. |
| The row of idle assignments names the one that has waited longest. The row says neither «desde hace 14 días o más» nor «La organización fija cuántos días», which frame [52:2415] draws. | The core sends one item for each assignment, which the window counts in one row. No item carries the days of the notice. |
| The row of a late group reads «Respuestas tardías» and names the person, the batch and the reason below, such as «asignación cerrada». Frame [52:2415] writes the person, their role and the batch in the title, and no reason. | The core sends one group for each person, batch and reason, and no role of the person. The window words the reason in Spanish ([D-1063](../decisions.md#rules-of-the-code)). |
| The row of the client's secret adds the day on which the secret expires, which frame [52:2415] does not draw. The home counts the days left to that day, which it reads in UTC ([D-371](../decisions.md#records-and-trust)). | The core sends the reminder with a count of 1 and the day as its time limit. |
| From the 100th place on, the row of the client's places says that the client is full and asks to replace it and to send the new code to whoever waits. Frame [52:2415] draws only «Pasaste los 80.» | [UC-44](../use-cases/UC-44.md) E14 alerts the coordinators that the client is full, and a new person then waits until one of them replaces it. The row opens the [card that replaces the client](found-the-organisation.md#the-card-that-replaces-the-client-calls-six-operations). |
| The rows of a named batch and of a conversation read «Dudas de un lote a tu nombre» and «Mensajes que te nombran». Frame [191:16740] titles each thing and says who named the person. | `get_pending_work` [counts](../design/desktop-shell.md#what-waits-for-a-person-in-annotations-file) the doubts of one batch and the messages about one sequence, and carries no sender. |
| A wait of less than one day reads «hoy», a case that no frame draws. | The core counts whole days, and «hace 0 días» would say nothing. |
| No word of a specialist's time limit on the coordinator's home, which frames [734:100348] and [735:100480] draw. | `PendingItemKind` has no kind for a specialist's time limit. |
| After a specialist's time limit, the dark card does not say that PACHA handed the batch back, which frame [736:101065] does. | [UC-51](../use-cases/UC-51.md) step 2 gives the dark card to the next thing, and `get_pending_work` sends no closed assignment. |
| The annotator's frame adds the activity under the week, so that the last row keeps the frame's three cards, and the coordinator's frame adds the week and the activity. Each added card shows only when the core sends its figures or lines. | [UC-51](../use-cases/UC-51.md) step 2 shows the week and the recent activity to every person. |
| Expert, specialist and ML frames add the notices card while a notice is unread. | UC-51 step 2 shows notices to every role. |
| «Esta semana» counts the answers given alone. | The core measures no other figure of the week. |
| The dark card shows the item that the core ranks first, so a named review batch with a time limit comes before an escalated sequence. The card names nobody who escalated the sequence. | UC-51 step 2 puts the nearest time limit first, and the item carries no sender. |
| The estimate on a dark card ends with «según tu mediana», and shows only when the core sends one. | The person reads the method that produced the figure. |
| A coordinator reads the model reminder and the access end among the pending items. | The frame of a coordinator has no band for them. |
| «No te espera nada» does not name the recommended batch; «Anotar» marks it. | `get_what_to_start` gives the batch's identifier and no code. |
| The rule of «Dudas en revisión» takes the violet of the states, #6B4FD8, where frame [52:2415] draws #8E44AD. | No design token holds #8E44AD. |

The following table gives each departure on the dialog of the yearly line, the search and the states:

| Departure | Reason |
|---|---|
| The preview of a «no» counts the typed notes and the visits, and keeps the close button of the window's dialogs. | UC-51 V6 shows how many would go, and every dialog closes the same way. |
| After a «no», the date of the next question is a year from the day of the answer. | The answer returns no date. |
| The search has no key «A», no key hints of actions and no «Ver todos los atajos». | PACHA has no such shortcuts, and a single-letter shortcut would need a way to turn it off ([D-1106](../decisions.md#rules-of-the-code)). |
| After a name, the first match is active, or no row while nothing matches, and the footer counts the matches. | The frame marks no active row. Intro must not open an action that the person did not type, and a count of actions would contradict «Nada de lo que puedes ver coincide.» |
| «No te espera nada» and «Trabaja sin conexión» show as a card and a band of the page. | Frames [237:90546] and [237:90869] explain the case of the prototype in a card with «Entendido» or «Seguir en el paso 2», which the person would have to dismiss. |
| The not-built and no-person states. | The frames draw neither. |

## What waits for other tasks

The following parts need work outside this screen:

- `list_matches` answers 501 until [#437](https://github.com/BioDecodingLab/pacha/issues/437) builds `SearchView` ([D-1038](../decisions.md#technology-of-the-modules)). The scenario of V3 waits for the same task.
- `get_pending_work` serves the [kinds that Annotation holds](../design/desktop-shell.md#what-waits-for-a-person-in-annotations-file) and [those of membership and of the register](../design/desktop-shell.md#what-waits-for-a-person-in-the-files-of-membership-and-of-the-register). The kinds of Models and datasets wait for [#439](https://github.com/BioDecodingLab/pacha/issues/439), and Media's stages for a task that is not open yet.
- The main scenario waits for [#439](https://github.com/BioDecodingLab/pacha/issues/439) and for the view of the week, and the scenario of V6 for [#520](https://github.com/BioDecodingLab/pacha/issues/520).
- Late acts ([#1038](https://github.com/BioDecodingLab/pacha/issues/1038)), refused acts ([#495](https://github.com/BioDecodingLab/pacha/issues/495)), the sequences to prioritise ([#284](https://github.com/BioDecodingLab/pacha/issues/284)) and Consult sequences ([#311](https://github.com/BioDecodingLab/pacha/issues/311)) have no screen yet, so their items and matches open nothing.
- A survey opens for a coordinator only, because the surveys screen has no view for an annotator yet.
- The week's figures and the recent activity wait for a view that the design does not name, and their cards stay hidden until then.

## Where each match opens

The screens of the matches have no address for one item yet, and no issue names one. A match therefore opens the screen of its kind, as the following table gives:

| Match | What the person meets today |
|---|---|
| Sequence | An annotator meets «Anotar», and an expert or specialist «Revisar». Neither screen opens the sequence that the person picked. |
| Batch | A coordinator meets the list of «Lotes», an annotator «Anotar» and others «Revisar». |
| Camera, deployment or survey | The list of «Cámaras», or «Campañas y despliegues». |
| Person | A coordinator meets the list of «Personas», which does not open the person picked. |
| Sequence for a coordinator | Nothing opens until Consult sequences ([#311](https://github.com/BioDecodingLab/pacha/issues/311)) has a screen. |

## Tests

The following files hold the tests of the screen:

- `screens/home/Home.test.tsx` and `Search.test.tsx` run each flow against a fake core, and «Devolver el lote» against that of the hand-back.
- `Home.test.tsx` also shows each notice that the window words on the home and on «Avisos», with no brace and no identifier.
- `Home.test.tsx` also opens each founding step, saves the commitment and checks where the focus goes.
- `screens/home/home-view.test.ts` checks the pure rules.
- `screens/start-to-annotate/StartToAnnotate.test.tsx` checks that `#/seguir` opens the held batch.
- The story `SearchScrolls` checks in a browser that the list follows the active row.
- `e2e/home.spec.ts` runs axe on each state, and in the dark mode on the frames of the roles and the search. The journey also runs three keyboard-only paths and the baselines at 1440, 1024 and 640 px.
