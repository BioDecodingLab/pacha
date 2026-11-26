# Found the organisation: the screens that create an organisation and its folder

<!-- markdownlint-disable MD013 -- table rows hold one fact per cell and cannot wrap at 80 characters -->

## Overview

The founding screens let the first coordinator create her organisation in PACHA (UC-46). She picks her storage and kind of account, creates the organisation's client with PACHA's guide, signs in, picks the place of the folder, gives the organisation's name and her names, and founds it. The screens cover the main flow and the flows V1, V2, V4, E2, E3, E4 and E9 to E13 of UC-46, and they record nothing before the last act, `found_organisation`. The screens follow the Figma frames of «Fundar la organización» ([D-1117](../decisions.md#how-the-coding-runs)), meet WCAG 2.2 level AA ([D-1106](../decisions.md#rules-of-the-code)), and keep the brand panel plain «Marca/bosque» until the organisation grants the tapir photo in writing ([D-1082](../decisions.md#repository-release-and-documents), [D-1113](../decisions.md#repository-release-and-documents)). Twenty refinements below record where the screens depart from the Figma.

## Background

The following table defines each term that this page relies on, with one example from the founding:

| Term | Definition | Example |
| --- | --- | --- |
| client | The organisation's registration with the storage's console, which lets PACHA reach the storage for every member ([D-772](../decisions.md#phase-2-requirements-september-to-november-2026)). | A Google «Desktop app» client with its identifier, published. |
| guide | The list of console pages, in order, that creates the client; each page opens in the founder's browser. | «Activa la interfaz de Drive para programas.», with a link to Google Cloud Console. |
| place | Where the organisation's folder goes: her own drive, a shared drive or a folder of a network drive ([D-779](../decisions.md#phase-2-requirements-september-to-november-2026)). | The shared drive «Fauna». |
| join code | The code that members paste at sign-up; it carries the client and the fingerprint of the founding record. | `pacha-union-2f9c-81ad-77e0`, invented. |
| recovery code | The founder's spare key, printed once for her to keep on paper ([D-1004](../decisions.md#phase-2-requirements-september-to-november-2026)). | `TAPIR-4821-…`, invented. |
| stage | One of the four steps in the brand panel: «Entra con tu cuenta», «Elige dónde va la carpeta», «Datos de la organización» and «Listo». | The card of the place shows stage 2 as current. |
| audience | Whom a Google client admits: an Internal client admits only the accounts of the founder's Workspace and shows no warning; an External client admits any Google account, with Google's warning and its limit of 100 people ([D-772](../decisions.md#phase-2-requirements-september-to-november-2026)). | Two of twelve volunteers use personal Gmail accounts, so the founder picks External. |
| radio chips | A row of chips of which the person picks one, built on Radix's radio group: Tab reaches the chosen chip and the arrow keys move the choice. | «Google Drive», «OneDrive», «Una unidad de red». |

## The screens open at their own address, outside the frame

The window shows the founding screens at the address `#/fundar`, without the sidebar, since a person without an organisation has no screen of the frame yet. «Ir al inicio» on the last card opens the frame's start screen. The window's title reads «Fundar la organización · PACHA». The following table lists the parts under `window/src/`:

| Part | Files | What it does |
| --- | --- | --- |
| Flow | `renderer/screens/founding/FoundOrganisation.tsx` | Keeps the founder's input and the current step, calls the core and words each refusal. |
| Cards and frame | `FoundingCards.tsx`, `FoundingLayout.tsx`, `RadioChips.tsx`, `founding.css` | Draw the brand panel with its stages and one card per step. |
| Rules | `founding.ts` | Gives each step's stage, what the form lacks, the folder's name and the facts of the account, apart from React. |
| Screen texts | `texts.ts` | Holds every Spanish text, and the words of each key that the core returns for a guide step, a place warning or a checklist step. |
| Console pages | `main/console-pages.ts`, `main/index.ts` | Opens a page of Google Cloud Console or the Azure portal in the system's browser; the window still opens no other page. |
| Address | `renderer/App.tsx` | Draws the founding screens at `#/fundar` and the frame elsewhere. |

## The screens call twelve operations of Synchronisation and membership

Every call goes to one address of the local API (S1 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The following table lists them in the order of the main flow:

| Operation | When | What the screen does with it |
| --- | --- | --- |
| `list_client_audiences` | Google Drive with an organisation's account | Lists the Internal and the External client, each with what Google shows and whom it admits (V4.1). |
| `list_client_guide_steps` | «Crear el cliente con la guía», or «Continuar» for a Workspace account | Lists the console pages; the step that publishes a Google client asks her to confirm it. A Workspace account must first pick a client, and the guide and the client carry it (V4.2). |
| `get_client_check` | «Comprobar el cliente» | Leaves only with the client's identifier and, for a Google client, her confirmation of the publishing, as its precondition P1 asks. A failed check opens its own card with the page that fixes it (E11); nothing goes on before the check passes, and any change to the client or its audience asks for a new check. |
| `get_storage_facts` | After the check | Words the facts of her kind of account in the card «Antes de fundar» ([D-781](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| `get_storage_account` | «Entrar con Google», «Entrar otra vez» | Gives the account she signed in with. A declined access opens E9; a login that holds another account opens E13. |
| `get_access_reach` | After a declined access | Words what the access reaches and whether an administrator blocks it (E9.1). |
| `list_storage_places` | After the sign-in, or after a network drive's login | Lists her own drive, her shared drives or the network drive's folders. |
| `get_place_advice` | On each choice of a place | Words the warnings of that kind of place ([D-955](../decisions.md#privacy-and-storage)). An answer for a place she no longer chooses reaches no card. |
| `get_folder_check` | «Fundar la organización» | Stops the founding when the place already holds a folder of that name (V1, E12). |
| `found_organisation` | After a free folder check | Creates the organisation, its folders, her person record and the founding record. A cloud store that stops answering opens E4. |
| `get_founding_summary` | After the founding, and «Leer el resumen otra vez» | Gives the folder, the join code, the recovery code, the locks and the checklist ([D-813](../decisions.md#phase-2-requirements-september-to-november-2026)). A failed read keeps the founding and offers only this read again. |
| `get_connection_state` | When the cloud store does not answer | Shows whether the network and the storage answer (E3). The issue did not list it; UC-46 E3.1 calls it. |

## The screens have eighteen states

The following table lists the states, each shown by a story of `FoundOrganisation.stories.tsx`:

| State | Flow | What the founder sees |
| --- | --- | --- |
| Start | main.1 | Her storage and kind of account, the guide's hint, and the sign-in disabled until the client passes its check. |
| Start, Workspace | V4 | «¿Qué cliente crea la guía?» with «Interno» and «Externo», each with what Google shows and whom it admits; «Continuar» waits for a choice. |
| Login in use | E13 | «Cada persona necesita su propio usuario de la computadora…» and «Entendido», which closes the notice; no guide and no sign-in. |
| Network drive | E2 | No account chips; the drive needs no client and no join code, and only its own permissions close the coordinators' folder. |
| Guide | main.1 | The numbered console pages, the confirmation of the publishing and the client's identifier, each marked «Falta.» when missing. |
| Client problems | E11 | «PACHA comprobó el cliente que pegaste.», what the check found, «Abrir esa página de la consola», and «Volver a la guía» with the client kept. |
| Access declined | E9 | «PACHA necesita acceso a tu Drive», «Rechazaste en Google…» or «El administrador de tu organización bloquea este acceso.», what the access reaches, and «Entrar otra vez» with the client kept. |
| Facts | main.1 | 15 GB shared with Gmail and Photos, at most 100 people, and a shared drive's 500 000 items, with the alert at 80 %. |
| Network login | E2 | The user name and the password that PACHA keeps in protected form. |
| Place | main.1 | Her account, the places and the advice of the chosen kind. |
| Details | main.3 | The folder «Fauna / PACHA · Fundación Páramo Vivo» and the four fields. A slash or a backslash in the name shows as a hyphen, as the core names the folder. |
| Details missing | E10 | «Faltan el nombre de la organización y tu nombre completo.», the two fields marked, the focus on the first. |
| Interrupted | E4 | «PACHA no pudo terminar la fundación: Google Drive rechazó una escritura o se perdió la conexión. PACHA no guardó nada…» on the form. |
| Unreachable | E3 | «No se puede llegar a Google Drive. No se guardó nada.», with «La red responde.» and «Google Drive no responde.». |
| Folder taken | V1 | The organisation and its founder, checked against the founding record. |
| Folder invalid | E12 | The places with the folder «PACHA · …» under the place she picked, marked «sin registro de fundación», with «Elegir otro lugar» and «Usar otro nombre». |
| Summary unread | main.4 | «Tu organización está fundada», a failed read and «Leer el resumen otra vez»; no text says that nothing was recorded. |
| Ready | main.4 | The folder, the sharing warning of a shared drive, the join code, the keys, the recovery code and the checklist of seven steps. |

The founder who goes back from the form withdraws (V2): no call reaches the core, and a brief notice says «No se fundó la organización: no se guardó nada.».

The story «Journey» runs the whole flow against a fake core, for the keyboard path. Five more journeys refuse as E4, E9, E11, E12 and E13 do, and `window/e2e/found-the-organisation.spec.ts` walks each one with axe on every card it reaches.

The screen opens each card only after the core answers, so `FoundOrganisation.test.tsx` holds back the answers of `list_client_guide_steps` and `list_client_audiences` and checks that the guide and the clients appear only after their release ([D-1119](../decisions.md#rules-of-the-code)).

## Refinements depart from the Figma where it lacks a state or conflicts with a decision

[D-1117](../decisions.md#how-the-coding-runs) allows a refinement where the Figma lacks a state or conflicts with a decision. The following table records each refinement for the Figma's reconciliation:

| Refinement | Reason |
| --- | --- |
| The tagline reads «Fototrampeo con ayuda de la inteligencia artificial.», without the organisation's name. | The software names no organisation ([D-1082](../decisions.md#repository-release-and-documents)). |
| The brand panel shows no photo. | The tapir photo waits for the organisation's written grant ([D-1113](../decisions.md#repository-release-and-documents)). |
| The guide's card, the network drive's place list and the failure of E3 take the design system's parts. | The Figma draws the guide's result and the case cards of the prototype, but no frame of the guide, of a place list after a network login, or of the connection state. |
| Labels and quiet texts take «Neutros/tinta 2» in place of «Neutros/tinta 3». | «Neutros/tinta 3» reaches about 2.8 to 1 on white, under the 4.5 to 1 of text ([D-1106](../decisions.md#rules-of-the-code)). |
| Chips and place rows take a line in «Neutros/tinta 2», and the chips keep 32 px. | The Figma's line «Neutros/línea» stands 1.25 to 1 from white, under the 3 to 1 of a control. |
| The disabled sign-in takes the soft button without the Google logo, the account chip «Entraste como …» shows no Google logo, and «Cómo contactarte» shows no envelope. | The window's own glyphs, which stand in for the Phosphor icons ([design system](design-system.md#open-points)), hold no logo and no envelope; the arrows, folders and circled ticks of the frames use those glyphs. |
| «Entrar otra vez» on the card of E9 takes the soft button without the Google logo, where frame 936:152789 draws an outlined white button with the logo. | The window's own glyphs hold no logo, and none of the design system's five buttons is outlined. |
| The last card shows the recovery code itself. | The core gives the code once, and no frame shows where she reads it to copy it on paper ([D-1004](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Below 1440 px the panel narrows to 400 px; below 1024 px it becomes a band above the card. | The Figma draws the founding at 1440 px only, and the window may be 640 px wide ([D-403](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The ready card warns about a disk that is not locked, above the join code. | UC-46 main.4 asks for the warning when the disk is not locked ([D-959](../decisions.md#phase-2-requirements-september-to-november-2026)), and the Figma draws only a locked disk. |
| The ready card shows the join code's own text beside «Copiar el código», where frame 935:152825 shows only the button. | UC-46 main.4 asks PACHA to show the code, and a founder whose copy fails reads «selecciónalo y cópialo a mano», which needs the code shown on the card. |
| A shared drive's advice adds that every other member gets the shared folder «con el rol de colaborador, que agrega y cambia archivos pero no los borra»; frame 179:15228 names no role. | UC-46 main.1 gives every member who is not a coordinator the Contributor role on the shared folder alone, so that no member deletes the organisation's files ([D-1023](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The start card of V4 keeps «Crear el cliente con la guía» for every other account and drops the guide's hint while it asks for the audience; the description of each client comes from the fields of `list_client_audiences`. | Frame 936:152695 draws only a Workspace account, and the core gives the clients as fields, never as texts. |
| The card of E9 drops the frame's grey line «Con una cuenta de organización, PACHA puede decir: …» and shows that sentence as the lead when `get_access_reach` reports a block; when the read fails, the lead says only that the storage gave no access. | The line describes a second state of frame 936:152789, which the screen shows as its own state. |
| The card of E11 adds «Volver a la guía» below the disabled sign-in. | E11.2 returns to step 1, where the check runs again, and frame 938:152775 offers no way back. |
| The state of E4 shows its text in the form's banner. | Frame 237:76686 draws the form unchanged and words E4 only in the case card of the prototype. |
| The state of E13 keeps «De tu organización, como Microsoft 365» on OneDrive. | Frame 938:152967 names Google Workspace on OneDrive, while the start card names each storage's own organisation account. |
| The card of a founding whose summary failed takes the ready card's stage, with a «Leer el resumen otra vez» button. | No frame draws the state, which the planner's ruling of 25 November 2026 under [D-1114](../decisions.md#how-the-coding-runs) requires. |
| «Cómo contactarte» carries the mark «opcional». | E10 and precondition P3 of `found_organisation` require only the organisation's name, the full name and the display name; frame 49:1782 marks no field. |
| The place card shows only the warnings of the chosen kind of place; frame 179:15228 also shows the own drive's warnings as quiet text below a shared drive's advice. | `get_place_advice` answers for one kind of place, so the card shows each warning when she chooses the place it concerns: the own drive's warnings on «Mi unidad» ([D-779](../decisions.md#phase-2-requirements-september-to-november-2026)). |

## Open points

The following points wait for other tasks or for the planner:

- No operation of the catalog tells the window whether this computer holds an organisation, so the window opens the founding screens only at `#/fundar`. The task that reads this computer's organisations opens them by itself at the first start, beside the sign-up of UC-44.
- The local API names no refusal for a declined access: `SignInRefusedError` is outside its refusals, so the core's server answers 500 with its own plain text. The screen reads that 500 of `get_storage_account` as E9, and keeps a 500 that names `CoreFault` apart. A named refusal in the core would let the window tell E9 from any other fault.
- The local API answers a refused write and a lost connection during step 4 alike, with 503 `CloudStoreUnavailable`, so the card of E4 names both cases. A refusal per case would let it say which one happened.
