# Application frame: the sidebar, the top bar and the route of each screen

<!-- markdownlint-disable MD013 -- table rows hold one fact per cell and cannot wrap at 80 characters -->

## Overview

The application frame surrounds every screen of the window: the forest sidebar, the top bar with the breadcrumbs and the search, and the screen that the page's address names. The frame takes one of three layouts by the window's width, as [D-403](../decisions.md#phase-2-requirements-september-to-november-2026) fixes: the full sidebar from 1440 px, the icon rail from 1024 to 1439 px, and one column with a menu button below 1024 px. A route table holds one row per screen that exists, so each screen task adds one line and the sidebar shows its entry ([C13 of D-1066](../decisions.md#rules-of-the-code)). The frame hands every screen a typed client of the local API, whose types come from the OpenAPI document ([D-1050](../decisions.md#technology-of-the-modules)); the main process adds the launch key (S9 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The window asks the core who uses PACHA when it opens, and the frame shows a wait or the news that no core answers in place of the screen until it knows ([D-1114](../decisions.md#how-the-coding-runs)). The sidebar ends with the person's card, which opens «Tu registro», and shows the groups of her roles. The frame follows its Figma frames ([D-1117](../decisions.md#how-the-coding-runs)) and meets WCAG 2.2 level AA ([D-1106](../decisions.md#rules-of-the-code)); fifteen refinements below record where the frame and the tray's menu depart, the [hiding of each part that a later version brings](#the-window-hides-each-part-that-a-later-version-brings) among them.

## Background

The following table defines each term that this page relies on, with one example from the frame:

| Term | Definition | Example |
| --- | --- | --- |
| later part | A part of PACHA that a version after 0.1.0 brings, and that the core does not serve yet. | The search «Buscar en PACHA», which version 0.5.0 brings. |
| role | What an organisation grants a person, which sets what she may do: annotator, expert, specialist, coordinator or ML practitioner. | Nora Salcedo holds the roles coordinator and expert. |
| sidebar group | A labelled set of entries of one kind of work. | «Coordinar» holds «Lotes» and «Personas». |
| route | One row of the route table: a screen's identifier, its sidebar group, its label, its icon and its component. | `{ id: 'lotes', group: 'Coordinar', label: 'Lotes', … }` opens at `#/lotes`. |
| hash address | The part of the page's address after «#», which names the screen on view without reloading the page. | `#/personas` opens «Personas», and the page stays loaded. |
| breadcrumbs | The line of levels in the top bar, from the widest to the current place; a level with a screen of its own is a button. | «Coordinar › Lotes», where «Coordinar» is text, since a group has no screen. |
| icon rail | The 72 px sidebar of the medium layout, whose buttons show only their icons and carry their labels as names and tooltips. | The rail's button «Lotes» says «Lotes» to a screen reader. |
| typed client | The window's client of the local API, which compiles a call only with an address and an input of the generated contract. | `api.call('/desktop_shell/list_notices', { member, filter: 'All' })` gives the notices. |
| changed list | A message of the core's WebSocket that names one list of the Desktop shell to read again ([D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The same message may name `exchange`, after which the pill reads its standing again ([D-1114](../decisions.md#how-the-coding-runs), reopenable). | `{"list": "notices"}` makes the screen of the notices call its address again. |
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
| Address | `shell/screen-route.ts` | none | Reads the screen from `#/<id>`, which one record may follow, as in `#/conversaciones/<sequence>`; an address that names no screen, or the screen of a later part, opens the sidebar's first screen. The skip link moves the focus to the content without changing the address. |
| Frame | `shell/ApplicationFrame.tsx`, `App.tsx` | «Inicio · compacta 1280 × 720» [153:15532] | Draws the shell, the top bar and the screen, and names the window «Lotes · PACHA» after the screen on view. On a computer that knows nobody, `App.tsx` opens the [sign-up](sign-up.md) in its place ([UC-44](../use-cases/UC-44.md) main.1, [D-1114](../decisions.md#how-the-coding-runs)). |
| Top bar | `shell/TopBar.tsx`, `styles/shell.css` | «Navegación/Barra superior» [395:689] | Shows the breadcrumbs of the screen's group and label, the search box, the synchronisation pill ([page](synchronisation.md)), the pill of the background work and the notices bell ([page](background-work-and-notices.md)); below 1024 px the screen's name takes the place of the breadcrumbs. From version 0.5.0, Ctrl K opens the search everywhere, and a screen with controls of its own, such as the annotation canvas, has no search box, as frames [46:841] and [50:1784] draw ([D-1117](../decisions.md#how-the-coding-runs)). |
| Screen's bar | `shell/screen-bar.tsx` | «Tipo=Anotación» of [395:689] | `useScreenBar` lets a screen add crumbs below its route, a status after the crumbs, a detail line below 1024 px and its own controls after the window's tools. The annotation canvas adds its batch, its sequence, the paws and the button «Atajos». |
| Breadcrumbs, search, person's card | `components/Breadcrumbs.tsx`, `SearchBox.tsx`, `PersonCard.tsx` | «Navegación/Migas» [395:690], «Navegación/Buscar» [368:43778], «Navegación/Persona» [379:78676] | Draw the three parts of the Figma's navigation components. The person's card is a button, and the icon rail draws her avatar as one. |
| Frame's texts | `shell/shell-texts.ts`, `components/component-texts.ts`, each with its twin | «Sistema de diseño · Navegación» [73:450] | Hold the labels of the sidebar, the texts of the hold and the names of the controls of the frame and of the shared components ([ADR-0046](../adr/0046-put-an-english-twin-beside-each-text-file.md)). The labels of «Inicio», «Anotar», «Revisar» and «Conversaciones» stand in their screens' own text files. |
| Client of the local API | `api/local-api.ts`, `api/LocalApiContext.tsx`, `api/fake-local-api.ts`, `shared/api/shell-lists.ts` | none | Calls an operation and gives a result by outcome: done, refused with its status, no core, or not sent. `useListChanges` reads a list again when the core announces it. |
| Roles in the sidebar | `shell/sidebar-roles.ts`, `shell/role-texts.ts` | «Navegación/Barra lateral» [395:687], «Navegación/Persona» [379:78676] | Keeps the groups of the person's roles and writes the words of her card. |
| Sign-in | `api/sign-in.tsx`, `api/sign-in-fixtures.ts`, `App.tsx` | none | Asks `get_signed_in_person` when PACHA opens and again when a founding or a sign-up ends, through the one function `useRefreshSignIn`. A known person reaches `CurrentPersonProvider`, and `useSignedInPerson` gives her organisation, name, roles and computer key. |
| Sign-in while PACHA is open | `api/sign-in.tsx` | none | While it knows its person, the window reads the person again at each change of the background work, one reading at a time, since every synchronisation is a task of that list ([D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-1114](../decisions.md#how-the-coding-runs)). A role that a coordinator gave or took away then shows without a new start ([UC-36](../use-cases/UC-36.md) Update), and an equal answer draws no screen again. |
| Hold | `shell/SignInHold.tsx` | none | Takes the screen's place while the first answer is awaited, «Buscando quién usa PACHA», while PACHA checks the computer at its opening ([page](background-work-and-notices.md)), and while no core answers, «PACHA todavía no responde». Until the core answers, the window asks again two seconds after each failed answer and never cancels a call that still runs, since the core may start after the window (S9 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |

The sidebar, the rail and the narrow menu existed before this page; `shell/AppShell.tsx` and `shell/Sidebar.tsx` hold them.

## The sidebar shows each person the groups of her roles

Frame «Sistema de diseño · Navegación» [73:450] gives each role its own groups only, and the variants of «Navegación/Barra lateral» [395:687] show which groups each role has. The following table gives, for each role, the word on the person's card and the groups that the sidebar shows:

| Role | Word on the card | Groups |
| --- | --- | --- |
| annotator | «Anotador» | «Mi trabajo» |
| expert | «Experto» | «Mi trabajo», «Analizar», «Modelos», «Organización» |
| specialist | «Especialista» | «Mi trabajo» |
| coordinator | «Coordinador» | All five groups |
| ML practitioner | «Especialista en aprendizaje automático» | «Mi trabajo», «Analizar», «Modelos» |
| none yet | «Espera un rol» | The entry «Inicio» alone ([UC-44](../use-cases/UC-44.md) E2) |

A person with several roles sees the groups of each. Her card lists the roles with the coordinator first, as in «Coordinador · experto». A screen of a hidden group still opens at its address, because hiding an entry protects nothing: the core's one enforcement point refuses an act outside her roles ([D-190](../decisions.md#phase-2-requirements-september-to-november-2026)). The icon rail holds the same groups, and the narrow menu holds the groups and the card.

Any person opens «Tu registro» from her name, whatever her roles ([UC-36](../use-cases/UC-36.md) V6 and V8). Her card therefore opens it at `#/tu-registro`, a route that the sidebar lists in no group, and so does her avatar at the foot of the icon rail. The page is the one that [People](people.md) describes, and its top bar reads «Tu registro» alone.

The card writes each role in one form, such as «Anotador», because PACHA records no gender, whereas the frames write the feminine ones ([D-1114](../decisions.md#how-the-coding-runs), the ruling of 31 December 2026). The sign-up, «Personas» and the home name a person's own role in the same form, except that they call an ML practitioner «Practicante de ML». Sentences about other people keep the feminine, such as «Una coordinadora debe darte uno.»

## How a screen adds its crumbs

A screen calls `useScreenBar` with the levels below its own crumb, from the widest to the one on view, and builds that bar with `useMemo`. The route gives the crumbs down to the screen's own, such as «Anotar», so the screen of [take-a-batch.md](take-a-batch.md) adds only «Tomar un lote» and, on «Lote tomado», the batch's code. The bar leaves when the screen goes away, so a screen that hands none keeps the trail of its route. Below 1024 px the bar shows the last crumb alone, as the screen's name.

## The frame has eleven states

The following table lists the states, each shown by a story of `ApplicationFrame.stories.tsx`, `AppShell.stories.tsx`, `SignIn.stories.tsx` or `Opening.stories.tsx`:

| State | What the person sees |
| --- | --- |
| Wide, from 1440 px | The 248 px sidebar with the group labels, the entries and the person's card; the breadcrumbs and the search box in the top bar. |
| Medium, from 1024 to 1439 px | The 72 px rail with the mark, one icon per entry and the person's avatar at its foot; the same top bar. |
| Narrow, below 1024 px | The menu button, the screen's name and the search's glass; the menu opens the full sidebar over a veil. |
| Home of the person's own work | «Inicio» alone in the breadcrumbs, with no group before it. |
| No screen yet | The sidebar with its logo only, no top bar and an empty screen, as the window ships before the screen tasks; the window's name is «PACHA». |
| Waiting for the person | The sidebar and the top bar, and «Buscando quién usa PACHA» in place of the screen. |
| Checking the computer | The sidebar and the top bar, and «PACHA revisa esta computadora» in place of the screen. |
| Warning of the opening | An amber band with «Entendido» under the top bar, above the screen or above «PACHA revisa esta computadora». |
| A person with a role | The groups of her roles, and her card with her initials, display name and roles. |
| A member without a role | «Inicio» alone, and her card with «Espera un rol», as frame 961:187317 draws it. |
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
| The card leaves out the qualifiers of the frames, such as «voluntaria», «bióloga» and «invitada». | No result of the core carries them. |
| The card reads «Coordinador · experto», where frame [73:450] draws «Coordinadora · experta», and writes every role in one form. | PACHA records no gender ([D-1114](../decisions.md#how-the-coding-runs), the ruling of 31 December 2026, which stays reopenable). |
| An ML practitioner's card reads «Especialista en aprendizaje automático», where frame 395:687 draws «Practicante de ML». | The card takes each role's word from the [glossary](../glossary.md). The home and «Personas» still write «Practicante de ML», an [open point](#open-points). |
| The icon rail ends with the person's avatar, a button that opens «Tu registro», where «Navegación/Barra lateral plegada» [395:688] draws no card. | From 1024 to 1439 px, no other control would lead a person to «Tu registro» ([UC-36](../use-cases/UC-36.md) V6 and V8). |
| A member without a role sees «Inicio» alone, a case that the rules of frame 73:450 do not name. | She holds no role, so no group is hers ([UC-44](../use-cases/UC-44.md) E2); frame 961:187317 draws the same sidebar. |
| A role sees every entry of its groups, though the variants of 395:687 draw fewer: the annotator's has no «Revisar». | Frame 73:450 gives each role its groups, and the variants list entries that the window lacks, such as «Respuestas a mis dudas». Hiding an entry would protect nothing ([D-190](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| While the window does not know the person, the sidebar shows «Inicio» alone and no card. | No role is known yet, and showing every group would take entries away once the answer arrives. |
| The window draws no control for a part that a version after 0.1.0 brings, though the frames draw them all. | A person who reached such a part would read a failure, because the core does not serve it yet. The Figma draws the whole of PACHA and has no state for a part that is not yet built ([D-1114](../decisions.md#how-the-coding-runs), reopenable). |
| The tray icon's menu holds «Abrir PACHA» above «Salir de PACHA», with a separator between them. | The Figma draws no tray menu, and [D-1060](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) names only «Salir de PACHA». A person who closed the window needs a way back to it while the core keeps working. |

## The window hides each part that a later version brings

The window draws no control for a later part. A hidden control therefore takes no room and no keyboard stop, and no link of another screen leads to a hidden screen. Each version keeps its date, and a part that is not ready moves to the next version ([D-1114](../decisions.md#how-the-coding-runs), reopenable). The table of later parts, `shell/later-parts.ts`, holds one row per part with the version that brings it and its issues. The following table lists the rows:

| Later part | Where its control stands | Version | Issues |
| --- | --- | --- | --- |
| The search «Buscar en PACHA», with Ctrl K ([UC-51](../use-cases/UC-51.md) V3) | The top bar | 0.5.0 | #437 |
| The screen «Conjuntos de datos» | The sidebar, and its address opens the home | 0.2.0 | #282, #1166, #1167, #1016 |
| A card read with the models alone ([UC-14](../use-cases/UC-14.md) V13) | The button of [Import a card](import-a-card.md) | 0.2.0 | #1166 |
| A second organisation on one computer ([UC-44](../use-cases/UC-44.md) V5 and V6) | «Añadir el código de otra organización» and the offer at the start, in [Sign up](sign-up.md) | 1.0.0 | #545, #546 |
| The acts that restrict a field, change its readers and lift its mark ([UC-43](../use-cases/UC-43.md) V5 and V7) | The button of the mark and the note on who may use it, on a field's card in [Observation fields](observation-fields.md) | 0.4.0 | #986, #982, #985, #1203 |

Every other place that only shows a restricted field stays, because nobody can restrict one before version 0.4.0. A task that builds a part brings it back in these steps:

1. Delete the part's row from `shell/later-parts.ts`, so that the window draws the control again.
2. Redraw the visual baselines of the main journey that show the part.

The stories draw every control of the Figma, since their decorator in `.storybook/preview.tsx` gives an empty table, so no visual baseline of a story changes. A unit test fails once the version in `window/package.json` reaches the version of a row, so no version ships while it hides what that version promised.

## A new screen redraws its own visual baselines alone

The stories of a screen take their sidebar rows from `storyRows` in `shell/story-rows.ts`, so the row of a new screen changes no visual baseline of another screen ([D-1114](../decisions.md#rules-of-the-code)). The function gives the story's own entry, the entries of a fixed list and the rows that the sidebar never shows. A screen's story passes no roles to the frame, so its sidebar shows the group of every entry. The fixed list holds the entries that the sidebar showed when the list arrived. The lint refuses an import of the live table in a story or in a screen's folder, except in a test ([D-1119](../decisions.md#rules-of-the-code)).

A task that adds a screen follows these rules:

1. Add one row to `ROUTES` at its place in frame 73:450, with its import.
2. Take the rows of the screen's stories from `storyRows`. A story that mounts `App` passes them as its `routes`, or else it shows the live table and has no visual baseline.
3. Commit new visual baselines of the screen's own spec file alone. When a visual baseline of another screen changes, find out how the change reached that screen before you redraw it.
4. Write the screen's page in `docs/screens/`, and leave the row `screens/` of `docs/README.md` unchanged.
5. Leave the fixed list unchanged. Only a pull request that adds no screen may extend the list, and that pull request redraws the visual baselines.

## Open points

The following points wait for other tasks:

- Some entries of frame 73:450 have no row yet, and each arrives with its screen task. The first row of «Mi trabajo» is «Inicio», the window's start screen ([Home and search](home.md)).
- The home's cards and «Personas» call an ML practitioner «Practicante de ML», while the sidebar's card takes the glossary's word.
- Many visual baselines of other screens at 1024 px still show the icon rail without the person's avatar, because the difference of about 700 pixels stays under the 0.1% tolerance. Such a baseline would not notice a missing avatar, and a small further difference fails it. On 31 December 2026, a focus ring failed one of «Tarjetas y medios» in this way, so the baselines of `card-media.spec.ts` now show the avatar. A task that redraws the 1024 px baselines of every story that passes a person would close the gap.
- Every role may consult cameras ([UC-12](../use-cases/UC-12.md)), an expert changes a survey's design and the other roles consult surveys ([UC-35](../use-cases/UC-35.md), [D-791](../decisions.md#phase-2-requirements-september-to-november-2026)). Those screens sit in «Coordinar», so a person who is no coordinator reaches «Cámaras» only through a camera found in the search, and «Campañas y despliegues» only through a deployment found there. The planner may decide where these roles enter.
- The narrow frames show a group «Datos», while the navigation rules of frame 73:450 name «Analizar» and «Modelos»; the code follows the rules frame, for the Figma's reconciliation.

## Tests check the frame in jsdom, in Storybook and in the real window

The following tests cover the frame:

- Unit and component tests with Vitest: the route table, with a property test that every screen shows once; the address; the client's outcomes; the core's list names against the core's own enumeration; the top bar's shortcut; and the frame with a fake client in each layout.
- Tests of the roles in `shell/sidebar-roles.test.ts`: a property test that each set of roles shows exactly the union of its groups, a property test of the card's words, and the sidebar of a member without a role.
- Tests in `shell/later-parts.test.tsx` of the search and of «Conjuntos de datos», and of the rows' versions. The tests of the [card](import-a-card.md) and of the [sign-up](sign-up.md) cover the other rows.
- Tests in `App.test.tsx`: the sign-up as the first screen of a computer that knows nobody, an annotator's card and group, and «Inicio» alone while no core answers.
- Tests in `App.test.tsx` of «Tu registro»: the card opens it by the keyboard alone in each layout, also for a coordinator and a member without a role. The top bar of the page names no group, and a screen of a hidden group still opens at its address.
- A test of the rail's avatar in `components/Navigation.test.tsx`: the button is named after the page and the person, and its tooltip shows the page.
- Tests of the stories' rows in `shell/story-rows.test.tsx`: a property test that a new row leaves the rows of every other screen unchanged, an example of the rows that a story gets, and the error for an entry without a row.
- A test in `shell/routes.test.tsx` that holds each row that frame 73:450 names to the frame's identifier, label, group and order. The sixteen entries stand in `shell/navigation-rules.ts`, and the coordinator's stories of the frame draw them too.
- Tests of the sign-in in `api/sign-in.test.tsx`, `App.test.tsx` and `App.founding.test.tsx`: the four states of the reading, a property test that a failed reading never drops a known person, the retry two seconds after each failed answer, a core that answers a retry late, a late answer dropped, and the new reading when a founding ends.
- Tests of the reading while PACHA is open in `api/sign-in.test.tsx`, `App.test.tsx` and `screens/home/Home.test.tsx`: a role that arrives, a role taken away, one more reading for the changes heard during one, no reading while no person is known, and an equal answer that draws no screen again.
- Stories `Shell/SignIn` with a clean axe scan: waiting, no core and a known person in both modes, and the sign-up of a computer that knows nobody in the light mode.
- Stories, each with a clean axe scan: the coordinator's frame in both modes, the home screen, the frame with no screen, one frame for each role and for a member without a role, and the gallery of the navigation components.
- Playwright journey in `e2e/signed-in-person.spec.ts`: a running core knows nobody, so the window opens the sign-up. The journey founds an invented organisation from it on a network drive with the keyboard alone. It then checks the founder's card, the import steps and the pill beside the bell, with axe on each screen and on the open dialog.
- Playwright journeys in `e2e/application-frame.spec.ts`: axe at 1440, 1024 and 640 px in both modes, the layout at each edge of [D-403](../decisions.md#phase-2-requirements-september-to-november-2026), one keyboard-only path per layout, one through an annotator's sidebar and card, and ten visual baselines. `e2e/smoke.spec.ts` checks the three layouts in the real Electron window once its page has drawn, because the page holds a second resize until its first paint. On a loaded computer the window can show before that paint, so the journey waits until the window shows and the page holds its main region.
