# Application frame: the sidebar, the top bar and the route of each screen

<!-- markdownlint-disable MD013 -- table rows hold one fact per cell and cannot wrap at 80 characters -->

## Overview

The application frame surrounds every screen of the window: the forest sidebar, the top bar with the breadcrumbs and the search, and the screen that the page's address names. The frame takes one of three layouts by the window's width, as [D-403](../decisions.md#phase-2-requirements-september-to-november-2026) fixes: the full sidebar from 1440 px, the icon rail from 1024 to 1439 px, and one column with a menu button below 1024 px. A route table holds one row per screen that exists, so each screen task adds one line and the sidebar shows its entry ([C13 of D-1066](../decisions.md#rules-of-the-code)). The frame hands every screen a typed client of the local API, whose types come from the OpenAPI document ([D-1050](../decisions.md#technology-of-the-modules)); the main process adds the launch key (S9 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The window asks the core who uses PACHA when it opens, and the frame shows a wait or the news that no core answers in place of the screen until it knows ([D-1114](../decisions.md#how-the-coding-runs)). The frame follows its Figma frames ([D-1117](../decisions.md#how-the-coding-runs)) and meets WCAG 2.2 level AA ([D-1106](../decisions.md#rules-of-the-code)); seven refinements below record where the frame and the tray's menu depart.

## Background

The following table defines each term that this page relies on, with one example from the frame:

| Term | Definition | Example |
| --- | --- | --- |
| route | One row of the route table: a screen's identifier, its sidebar group, its label, its icon and its component. | `{ id: 'lotes', group: 'Coordinar', label: 'Lotes', … }` opens at `#/lotes`. |
| hash address | The part of the page's address after «#», which names the screen on view without reloading the page. | `#/personas` opens «Personas», and the page stays loaded. |
| breadcrumbs | The line of levels in the top bar, from the widest to the current place; a level with a screen of its own is a button. | «Coordinar › Lotes», where «Coordinar» is text, since a group has no screen. |
| icon rail | The 72 px sidebar of the medium layout, whose buttons show only their icons and carry their labels as names and tooltips. | The rail's button «Lotes» says «Lotes» to a screen reader. |
| typed client | The window's client of the local API, which compiles a call only with an address and an input of the generated contract. | `api.call('/desktop_shell/list_notices', { member, filter: 'All' })` gives the notices. |
| changed list | A message of the core's WebSocket that names one list of the Desktop shell to read again ([D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | `{"list": "notices"}` makes the screen of the notices call its address again. |
| OpenAPI document | A machine-readable description of every address, input and output of an HTTP interface, which FastAPI generates from the core's code. | `window/src/shared/api/openapi.json` lists `/desktop_shell/list_notices`, and the client's types come from it. |
| launch key | The secret that the window hands the core at each start, and that every request to the local API carries (S9 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | A request without it gets HTTP status 401. |
| WCAG 2.2 level AA | The accessibility standard of the screens: text reaches 4.5 to 1 against its fill, icons and the visual cue of a state reach 3 to 1, and a target measures at least 24 by 24 px. | The breadcrumbs above the current level reach 7.3 to 1 on the bar's white. |
| signed-in person | The person whom the core names for this computer, with her organisation, display name, roles and computer key. | `get_signed_in_person` answers «Nora Salcedo», coordinator and expert, of «Grupo Bosque Nublado». |
| hold | What the frame shows in place of the screen while the window cannot act yet. | «PACHA todavía no responde» while the core starts. |
| veil | The translucent layer that dims the page behind a modal dialog. | «Neutros/velo 2» behind the narrow menu. |
| story | One state of one component, arranged in Storybook and tested in a browser. | The story `Coordinator` shows the coordinator's frame. |
| jsdom | A model of a browser's page that runs in Node without drawing anything, so a component test renders React and presses keys in milliseconds. | `TopBar.test.tsx` presses Ctrl K in jsdom and checks that the search opens. |
| property test | A test that states a rule for every input and lets a library generate hundreds of inputs, shrinking a failure to its smallest case. | fast-check generates route tables and checks that each screen shows once in the sidebar. |
| axe | A library that finds accessibility violations in a rendered page. | A button without a name fails the story's test. |
| journey | A Playwright test that drives a real Chromium page with the keyboard and the mouse, as a person would. | The keyboard-only path presses Tab from the top of the page until the search holds the focus. |
| visual baseline | A screenshot that a reviewer approved against the Figma frame and that later runs must match within 0.1% of the pixels. | `shell-applicationframe--coordinator-1440-linux.png`. |

## The frame calls no operation and opens each screen at its own address

The frame calls no operation of the catalog itself. Each screen reaches the core through the client that the frame hands it, so the component tests give the frame a fake client through the same protocol ([C12 of D-1066](../decisions.md#rules-of-the-code)). The following table lists the parts and where they live under `window/src/renderer/`:

| Part | Files | Figma frame | What it does |
| --- | --- | --- | --- |
| Route table | `shell/routes.tsx` | «Sistema de diseño · Navegación» [73:450] | Orders the screens in the five groups «Mi trabajo», «Coordinar», «Analizar», «Modelos» and «Organización», drops empty groups and refuses two rows with one identifier. A row may set `crumb`, the last crumb of the top bar when it differs from the label, as «Modelos › Registro», and `shownUnder`, the entry that the sidebar marks for a screen without one, as `#/seguir` marks «Anotar». |
| Rows for stories and tests | `shell/story-rows.ts`, `shell/navigation-rules.ts` | «Sistema de diseño · Navegación» [73:450] | `story-rows.ts` picks the sidebar rows of a screen's stories. `navigation-rules.ts` holds the sixteen entries of the frame for the coordinator's stories and for the test of the route table. |
| Address | `shell/screen-route.ts` | none | Reads the screen from `#/<id>`, which one record may follow, as in `#/conversaciones/<sequence>`; an address that names no screen opens the sidebar's first screen. The skip link moves the focus to the content without changing the address. |
| Frame | `shell/ApplicationFrame.tsx`, `App.tsx` | «Inicio · compacta 1280 × 720» [153:15532] | Draws the shell, the top bar and the screen, and names the window «Lotes · PACHA» after the screen on view. |
| Top bar | `shell/TopBar.tsx`, `styles/shell.css` | «Navegación/Barra superior» [395:689] | Shows the breadcrumbs of the screen's group and label, the search box, the synchronisation pill ([page](synchronisation.md)), the pill of the background work and the notices bell ([page](background-work-and-notices.md)); below 1024 px the screen's name takes the place of the breadcrumbs. Ctrl K opens the search everywhere, and a screen with controls of its own, such as the annotation canvas, has no search box, as frames [46:841] and [50:1784] draw ([D-1117](../decisions.md#how-the-coding-runs)). |
| Screen's bar | `shell/screen-bar.tsx` | «Tipo=Anotación» of [395:689] | `useScreenBar` lets a screen add crumbs below its route, a status after the crumbs, a detail line below 1024 px and its own controls after the window's tools. The annotation canvas adds its batch, its sequence, the paws and the button «Atajos». |
| Breadcrumbs, search, person's card | `components/Breadcrumbs.tsx`, `SearchBox.tsx`, `PersonCard.tsx` | «Navegación/Migas» [395:690], «Navegación/Buscar» [368:43778], «Navegación/Persona» [379:78676] | Draw the three parts of the Figma's navigation components. |
| Client of the local API | `api/local-api.ts`, `api/LocalApiContext.tsx`, `api/fake-local-api.ts`, `shared/api/shell-lists.ts` | none | Calls an operation and gives a result by outcome: done, refused with its status, no core, or not sent. `useListChanges` reads a list again when the core announces it. |
| Sign-in | `api/sign-in.tsx`, `api/sign-in-fixtures.ts`, `App.tsx` | none | Asks `get_signed_in_person` when PACHA opens and again when a founding ends, through the one function `useRefreshSignIn`. A known person reaches `CurrentPersonProvider`, and `useSignedInPerson` gives her organisation, name, roles and computer key. |
| Hold | `shell/SignInHold.tsx` | none | Takes the screen's place while the first answer is awaited, «Buscando quién usa PACHA», while PACHA checks the computer at its opening ([page](background-work-and-notices.md)), and while no core answers, «PACHA todavía no responde». Until the core answers, the window asks again two seconds after each failed answer and never cancels a call that still runs, since the core may start after the window (S9 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |

The sidebar, the rail and the narrow menu existed before this page; `shell/AppShell.tsx` and `shell/Sidebar.tsx` hold them.

## How a screen adds its crumbs

A screen calls `useScreenBar` with the levels below its own crumb, from the widest to the one on view, and builds that bar with `useMemo`. The route gives the crumbs down to the screen's own, such as «Anotar», so the screen of [take-a-batch.md](take-a-batch.md) adds only «Tomar un lote» and, on «Lote tomado», the batch's code. The bar leaves when the screen goes away, so a screen that hands none keeps the trail of its route. Below 1024 px the bar shows the last crumb alone, as the screen's name.

## The frame has nine states

The following table lists the states, each shown by a story of `ApplicationFrame.stories.tsx`, `AppShell.stories.tsx`, `SignIn.stories.tsx` or `Opening.stories.tsx`:

| State | What the person sees |
| --- | --- |
| Wide, from 1440 px | The 248 px sidebar with the group labels, the entries and the person's card; the breadcrumbs and the search box in the top bar. |
| Medium, from 1024 to 1439 px | The 72 px rail with the mark and one icon per entry; the same top bar. |
| Narrow, below 1024 px | The menu button, the screen's name and the search's glass; the menu opens the full sidebar over a veil. |
| Home of the person's own work | «Inicio» alone in the breadcrumbs, with no group before it. |
| No screen yet | The sidebar with its logo only, no top bar and an empty screen, as the window ships before the screen tasks; the window's name is «PACHA». |
| Waiting for the person | The sidebar and the top bar, and «Buscando quién usa PACHA» in place of the screen. |
| Checking the computer | The sidebar and the top bar, and «PACHA revisa esta computadora» in place of the screen. |
| Warning of the opening | An amber band with «Entendido» under the top bar, above the screen or above «PACHA revisa esta computadora». |
| No core answers | The sidebar and the top bar, and «PACHA todavía no responde» in place of the screen, until the core answers. |

## Refinements depart from the Figma where it lacks a state or conflicts with a decision

[D-1117](../decisions.md#how-the-coding-runs) allows a refinement where the Figma lacks a state or conflicts with a decision. The following table records each refinement of the frame and of the tray's menu for the Figma's reconciliation:

| Refinement | Reason |
| --- | --- |
| The breadcrumbs above the current level take «Neutros/tinta 2» in place of «Neutros/tinta 3». | «Neutros/tinta 3» reaches about 3 to 1 on the bar's white, under the 4.5 to 1 of text ([D-1106](../decisions.md#rules-of-the-code)); «Neutros/tinta 2» reaches 7.3 to 1. |
| The search's text, glass and key cap take «Neutros/tinta 2», its line too, and the key cap's text grows from 11 to 12 px. | The Figma's «Neutros/tinta 3» stays under 4.5 to 1 on «Neutros/superficie 2», and the line «Neutros/línea» reaches 1.25 to 1, under the 3 to 1 of a control's line. No text of the window is smaller than 12 px. |
| The person's roles take «Sobre bosque/ícono» in place of «Sobre bosque/tinta tenue». | On the card's 8% white over the forest green, the Figma's colour reaches 3.6 to 1 and «Sobre bosque/ícono» 5.4 to 1. |
| The narrow bar's detail line takes 12 px and «Neutros/tinta 2». | The Figma draws it at 11 px in «Neutros/tinta 3», under the smallest text and under 4.5 to 1. |
| The page never scrolls: the screen scrolls inside the frame, and the sidebar scrolls on its own when its entries outgrow the window. | The Figma's frames show no window shorter than the sidebar; sixteen entries need about 900 px, and the window may be 560 px high ([D-403](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| While the window waits for the person or no core answers, an empty state with a level 1 title takes the screen's place. | The Figma draws neither state, and a screen's own «Falta saber quién eres» would say that nobody is known while the core only starts. |
| The tray icon's menu holds «Abrir PACHA» above «Salir de PACHA», with a separator between them. | The Figma draws no tray menu, and [D-1060](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) names only «Salir de PACHA». A person who closed the window needs a way back to it while the core keeps working. |

## A new screen redraws its own visual baselines alone

The stories of a screen take their sidebar rows from `storyRows` in `shell/story-rows.ts`, so the row of a new screen changes no visual baseline of another screen ([D-1114](../decisions.md#rules-of-the-code)). The function gives the story's own entry, the entries of a fixed list and the rows that the sidebar never shows. The fixed list holds the entries that the sidebar showed when the list arrived. The lint refuses an import of the live table in a story or in a screen's folder, except in a test ([D-1119](../decisions.md#rules-of-the-code)).

A task that adds a screen follows these rules:

1. Add one row to `ROUTES` at its place in frame 73:450, with its import.
2. Take the rows of the screen's stories from `storyRows`. A story that mounts `App` passes them as its `routes`, or else it shows the live table and has no visual baseline.
3. Commit new visual baselines of the screen's own spec file alone. When a visual baseline of another screen changes, find out how the change reached that screen before you redraw it.
4. Write the screen's page in `docs/screens/`, and leave the row `screens/` of `docs/README.md` unchanged.
5. Leave the fixed list unchanged. Only a pull request that adds no screen may extend the list, and that pull request redraws the visual baselines.

## Open points

The following points wait for other tasks:

- Some entries of frame 73:450 have no row yet, and each arrives with its screen task. The first row of «Mi trabajo» is «Inicio», the window's start screen ([Home and search](home.md)).
- The search box and Ctrl K show once a person has entered ([Home and search](home.md)). The person's card waits for task W-CARD ([#543](https://github.com/BioDecodingLab/pacha/issues/543)), which reads the name and roles from `useSignedInPerson`.
- Every person sees every group of the sidebar. The rules of frame 73:450 show each role only its own groups: an annotator sees «Mi trabajo», and a coordinator sees all five. Task W-CARD ([#543](https://github.com/BioDecodingLab/pacha/issues/543)) filters the groups by the roles that `useSignedInPerson` gives.
- The narrow frames show a group «Datos», while the navigation rules of frame 73:450 name «Analizar» and «Modelos»; the code follows the rules frame, for the Figma's reconciliation.

## Tests check the frame in jsdom, in Storybook and in the real window

The following tests cover the frame:

- Unit and component tests with Vitest: the route table, with a property test that every screen shows once; the address; the client's outcomes; the core's list names against the core's own enumeration; the top bar's shortcut; and the frame with a fake client in each layout.
- Tests of the stories' rows in `shell/story-rows.test.tsx`: a property test that a new row leaves the rows of every other screen unchanged, an example of the rows that a story gets, and the error for an entry without a row.
- A test in `shell/routes.test.tsx` that holds each row that frame 73:450 names to the frame's identifier, label, group and order. The sixteen entries stand in `shell/navigation-rules.ts`, and the coordinator's stories of the frame draw them too.
- Tests of the sign-in in `api/sign-in.test.tsx`, `App.test.tsx` and `App.founding.test.tsx`: the four states of the reading, a property test that a failed reading never drops a known person, the retry two seconds after each failed answer, a core that answers a retry late, a late answer dropped, and the new reading when a founding ends.
- Stories `Shell/SignIn` with a clean axe scan: waiting, no core and a known person in both modes, and no person in the light mode.
- Stories, each with a clean axe scan: the coordinator's frame in both modes, the home screen, the frame with no screen, and the gallery of the navigation components.
- Playwright journey in `e2e/signed-in-person.spec.ts`: the window reads no person from a running core, founds an invented organisation on a network drive with the keyboard alone, and then shows the import steps and the pill beside the bell, with axe on each screen and on the open dialog.
- Playwright journeys in `e2e/application-frame.spec.ts`: axe at 1440, 1024 and 640 px in both modes, the layout at each edge of [D-403](../decisions.md#phase-2-requirements-september-to-november-2026), one keyboard-only path per layout, and four visual baselines. `e2e/smoke.spec.ts` checks the three layouts in the real Electron window once its page has drawn, because the page holds a second resize until its first paint. PACHA shows its window at that paint, so the journey waits for the window's «show».
