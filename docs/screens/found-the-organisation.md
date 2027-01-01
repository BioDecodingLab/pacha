# Found the organisation: the screens that create an organisation and its folder

<!-- markdownlint-disable MD013 -- table rows hold one fact per cell and cannot wrap at 80 characters -->

## Overview

The founding screens let the first coordinator create her organisation in PACHA (UC-46). She picks her storage and kind of account, creates the organisation's client with PACHA's guide, signs in, picks the place of the folder, gives the organisation's name and her names, and founds it. The screens cover the main flow and the flows V1, V2, V4, E2, E3, E4 and E9 to E13 of UC-46, and they record nothing before the last act, `found_organisation`. The ready card then lets the founder write the organisation's confidentiality commitment from the first step of its checklist ([D-959](../decisions.md#phase-2-requirements-september-to-november-2026), [D-992](../decisions.md#phase-2-requirements-september-to-november-2026)). A card at its own address replaces the organisation's client later (V3): the coordinator creates the new client or secret with the same guide, pastes what the console gives, and reads the new join code. The screens follow the Figma frames of «Fundar la organización» ([D-1117](../decisions.md#how-the-coding-runs)), meet WCAG 2.2 level AA ([D-1106](../decisions.md#rules-of-the-code)), and keep the brand panel plain «Marca/bosque» until the organisation grants the tapir photo in writing ([D-1082](../decisions.md#repository-release-and-documents), [D-1113](../decisions.md#repository-release-and-documents)). The founding records thirty-three refinements and the card of V3 seventeen, where they depart from the Figma.

## Background

The following table defines each term that this page relies on, with one example from the founding:

| Term | Definition | Example |
| --- | --- | --- |
| client | The organisation's registration with the storage's console, which lets PACHA reach the storage for every member ([D-772](../decisions.md#phase-2-requirements-september-to-november-2026)). | A Google «Desktop app» client with its identifier, published. |
| guide | The list of console pages, in order, that creates the client; each page opens in the founder's browser. | «Activa la interfaz de Drive para programas.», with a link to Google Cloud Console. |
| client secret | The part of the client that works like a password, which the console gives beside the public identifier (UC-46 main.1). | Google shows a secret once, when the founder creates it. |
| place | Where the organisation's folder goes: her own drive, a shared drive or a folder of a network drive ([D-779](../decisions.md#phase-2-requirements-september-to-november-2026)). | The shared drive «Fauna». |
| join code | The code that members paste at sign-up; it carries the client and the fingerprint of the founding record. | `pacha-union-2f9c-81ad-77e0`, invented. |
| recovery code | The founder's spare key in a form that she writes down or prints, shown once for her to keep on paper ([D-1004](../decisions.md#phase-2-requirements-september-to-november-2026)). | `TAPIR-4821-…`, invented. |
| stage | One of the four steps in the brand panel: «Entra con tu cuenta», «Elige dónde va la carpeta», «Datos de la organización» and «Listo». | The card of the place shows stage 2 as current. |
| audience | Whom a Google client admits: an Internal client admits only the accounts of the founder's Workspace and shows no warning; an External client admits any Google account, with Google's warning and its limit of 100 people ([D-772](../decisions.md#phase-2-requirements-september-to-november-2026)). | Two of twelve volunteers use personal Gmail accounts, so the founder picks External. |
| client record | The record that a coordinator signs to replace the client in the founding record, which stays as it is (TC-15, UC-46 V3). The client record carries the day the client's secret expires. | A new Azure secret that expires on 2 October 2030. |
| reminder | The item `ClientSecretRenewal` among a coordinator's pending items, which the core lists from 60 days before the secret expires (UC-51 main.2). Its `time_limit` names the expiry. | «El secreto del cliente vence el 1 dic 2028.» opens the notice of the card. |
| radio chips | A row of chips of which the person picks one, built on Radix's radio group: Tab reaches the chosen chip and the arrow keys move the choice. | «Google Drive», «OneDrive», «Una unidad de red». |
| checklist step | One of the seven things left after the founding, which the core names by a key ([D-813](../decisions.md#phase-2-requirements-september-to-november-2026)). | `WriteConfidentialityCommitment`, worded «Escribir el compromiso de confidencialidad». |
| confidentiality commitment | The text that each member reads and accepts when she registers; the founder accepts it by saving it ([D-959](../decisions.md#phase-2-requirements-september-to-november-2026), [D-992](../decisions.md#phase-2-requirements-september-to-november-2026)). | «Me comprometo a no compartir la ubicación de las cámaras.», invented. |

## The screens open at their own address, outside the frame

The window shows the founding screens at the address `#/fundar`, without the sidebar, since a person without an organisation has no screen of the frame yet. The window reads the person with `get_signed_in_person` as soon as `found_organisation` answers, so the ready card acts for the founder, and reads her again on «Ir al inicio», in case the first read failed. It then opens the frame's start screen, where the founder finds her screens. The window's title reads «Fundar la organización · PACHA». The following table lists the parts under `window/src/`:

| Part | Files | What it does |
| --- | --- | --- |
| Flow | `renderer/screens/founding/FoundOrganisation.tsx` | Keeps the founder's input and the current step, calls the core and words each refusal, and tells the window when the core wrote the organisation. |
| Cards and frame | `FoundingCards.tsx`, `FoundingLayout.tsx`, `RadioChips.tsx`, `founding.css` | Draw the brand panel with its stages and one card per step. |
| Recovery code | `RecoveryCode.tsx` | Draws the code with «Imprimir el código», and the page that the button prints. |
| Commitment | `CommitmentDialog.tsx`, `commitment.ts`, `ReadyStep.tsx` | Write the commitment from the checklist's first step: the dialog with its field, the rules apart from React (a blank text, the words of each refusal), and the join of card and dialog that marks the step. |
| Rules | `founding.ts` | Gives each step's stage, what the form lacks, the folder's name and the facts of the account, apart from React. |
| Screen texts | `texts.ts` | Holds every Spanish text, and the words of each key that the core returns for a guide step, a place warning or a checklist step. |
| Console pages | `main/console-pages.ts`, `main/index.ts` | Opens a page of Google Cloud Console, on either of Google's two console hosts, or of the Azure portal in the system's browser. The window still opens no other page. |
| Shared parts | `CardFrame.tsx`, `ClientParts.tsx` | Hold what the founding and the replacing card both draw: the card's section and failure banner, the chips, the audience choice, the guide's pages, the confirmation of the publishing, the client's fields, the check's problems and the join code with its copy button. |
| Replacing card | `ReplaceClient.tsx`, `ReplaceClientCard.tsx`, `replace-client.ts` | Keep the flow of V3, draw its card, and give its rules apart from React: the missing facts, the reminder's day and the line on the new expiry. |
| Address | `renderer/App.tsx` | Draws the founding screens at `#/fundar`, the replacing card at `#/reemplazar-cliente` and the frame elsewhere. |

## The screens call thirteen operations of Synchronisation and membership

Every call goes to one address of the local API (S1 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The following table lists them in the order of the main flow:

| Operation | When | What the screen does with it |
| --- | --- | --- |
| `list_client_audiences` | Google Drive with an organisation's account | Lists the Internal and the External client, each with what Google shows and whom it admits (V4.1). |
| `list_client_guide_steps` | «Crear el cliente con la guía», or «Continuar» for a Workspace account | Lists the console pages; the step that publishes a Google client asks her to confirm it. A Workspace account must first pick a client, and the guide and the client carry it (V4.2). |
| `get_client_check` | «Comprobar el cliente» | Leaves only with the client's identifier and, for a Google client, her confirmation of the publishing, as its precondition P1 asks. A failed check opens its own card with the page that fixes it (E11); nothing goes on before the check passes, and any change to the client or its audience asks for a new check. |
| `get_storage_facts` | After the check | Words the facts of her kind of account in the card «Antes de fundar» ([D-781](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| `get_storage_account` | «Entrar con Google», «Entrar otra vez» | Gives the account she signed in with. A declined access opens E9, a login that holds another account opens E13, and a client that the storage refuses opens the card of E11 ([the arbiter's ruling of 27 December 2026](../decisions.md#how-the-coding-runs)). |
| `get_access_reach` | After a declined access | Words what the access reaches and whether an administrator blocks it (E9.1). |
| `list_storage_places` | After the sign-in, or after a network drive's login | Lists her own drive, her shared drives or the network drive's folders. |
| `get_place_advice` | On each choice of a place | Words the warnings of that kind of place ([D-955](../decisions.md#privacy-and-storage)). An answer for a place she no longer chooses reaches no card. |
| `get_folder_check` | «Fundar la organización» | Stops the founding when the place already holds a folder of that name (V1, E12). |
| `found_organisation` | After a free folder check | Creates the organisation, its folders, her person record and the founding record. A cloud store that stops answering opens E4. |
| `get_founding_summary` | After the founding, and «Leer el resumen otra vez» | Gives the folder, the join code, the recovery code, the locks and the checklist ([D-813](../decisions.md#phase-2-requirements-september-to-november-2026)). A failed read keeps the founding and offers only this read again. |
| `write_confidentiality_commitment` | «Guardar el compromiso» in the dialog of the checklist's first step, on the founding's last card or on the [home](home.md) | Saves the text, without the white space around it, for the person whom `get_signed_in_person` names, and marks the step once the core answers 204. A refusal shows its reason in the dialog and keeps the text. |
| `get_connection_state` | When the cloud store does not answer | Shows whether the network and the storage answer (E3). The issue did not list it; UC-46 E3.1 calls it. |

## The screens have twenty-six states

The following table lists the states, each shown by a story of `FoundOrganisation.stories.tsx`:

| State | Flow | What the founder sees |
| --- | --- | --- |
| Start | main.1 | Her storage and kind of account, the guide's hint, and the sign-in disabled until the client passes its check. |
| Start, Workspace | V4 | «¿Qué cliente crea la guía?» with «Interno» and «Externo», each with what Google shows and whom it admits; «Continuar» waits for a choice. |
| Login in use | E13 | «Cada persona necesita su propio usuario de la computadora…» and «Entendido», which closes the notice; no guide and no sign-in. |
| Network drive | E2 | The intro says that a network drive needs no client, and no account chips show. The drive needs no join code, and only its own permissions close the coordinators' folder. |
| Guide | main.1 | The numbered console pages, the confirmation of the publishing, the identifier and the secret; OneDrive adds the day of expiry. Each missing part that the check needs is marked «Falta.». |
| Guide, secret missing | main.1 | A Google guide whose empty secret is marked «Falta. Pega el secreto que da la consola.», above the hint on how to get a new one. |
| Client problems | E11 | «PACHA comprobó el cliente que pegaste.», what the check found, «Abrir esa página de la consola», and «Volver a la guía» with the client kept. |
| Client refused at the sign-in | E11 | The card of the client problems with the words of `ClientNotRecognised` or `ProgramInterfaceNotSwitchedOn`. «Abrir esa página de la consola» opens the page of the guide's step that mends the client or switches the interface on. |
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
| Ready | main.4 | The folder, a warning unless «editores pueden compartir» is off, the join code, the keys, the recovery code with «Imprimir el código» and the checklist. The first of its seven steps, «Escribir el compromiso de confidencialidad», is a button. |
| Ready, sharing on | main.4 | The ready card with the warning that whoever edits the organisation's folders can share them, and where she turns that off. |
| Ready, commitment saved | main.4 | The first step shows its tick and reads «…, hecho» to a screen reader; it stays a button. |
| Commitment | main.4 | The dialog «Escribir el compromiso de confidencialidad» over the ready card: the empty field «Texto del compromiso», «Cancelar» and «Guardar el compromiso», which stays off until the text holds a character beyond white space. |
| Commitment written | main.4 | The same dialog with a text; «Guardar el compromiso» is on. |
| Commitment saving | main.4 | «Guardar el compromiso» shows its spinner and ignores clicks, and Escape, a click outside and both close buttons wait for the core. |
| Commitment refused | main.4 | The reason above the buttons, such as «Solo una coordinadora puede escribir el compromiso. No se guardó nada.», with the text kept. |

The guide opens only for the storage, kind of account and audience that the founder still has chosen when `list_client_guide_steps` answers. An answer for an earlier choice opens nothing and shows no failure. The planner decided this rule under [D-1114](../decisions.md#how-the-coding-runs), and the project lead may reopen it.

When the storage refuses the client at the sign-in, the passed check counts no more, because PACHA cannot tell whether the founder mended the client. She returns to the guide with the client kept, and «Entrar con Google» waits until the check passes again (UC-46 E11.2).

The founder who goes back from the form withdraws (V2): no call reaches the core, and a brief notice says «No se fundó la organización: no se guardó nada.».

The guide and the replacing card ask for the secret on Google Drive and on OneDrive. Google Drive requires it, because Google's token service refuses a client without its secret (the arbiter's ruling of 27 December 2026 under [D-1114](../decisions.md#how-the-coding-runs)). OneDrive leaves it optional, because nobody has verified whether Microsoft needs it ([D-899](../decisions.md#phase-2-requirements-september-to-november-2026)). The secret travels without the spaces around it with every call that carries the client, and a new choice of storage empties it and its day. Only OneDrive has a day of expiry, since Google gives none, and the sign-up asks for no secret, since it takes the client from the join code.

The story «Journey» runs the whole flow against a fake core, for the keyboard path, which also opens the dialog of the commitment from the checklist and saves it by keyboard alone. Six more journeys refuse as E4, E9, E11, E12 and E13 do, with E11 both at the check and at the sign-in, and `window/e2e/found-the-organisation.spec.ts` walks each one with axe on every card it reaches.

The screen opens each card only after the core answers, so `FoundOrganisation.test.tsx` holds back the answers of `list_client_guide_steps` and `list_client_audiences` and checks that the guide and the clients appear only after their release ([D-1119](../decisions.md#rules-of-the-code)).

## The ready card prints the recovery code

«Imprimir el código» beside the code opens the system's print dialog with `window.print`. A print style in `founding.css` leaves one page, in black on white, with the organisation's name, the founder's full name, «Código de recuperación», the code and what the code is for. The code prints larger than every other line, since the founder may have to type it back from the paper. The window writes the code to no log and to no file, and a founder without a printer copies it from the card by hand. The core gives the code once, so a card without a code shows no button ([D-1004](../decisions.md#phase-2-requirements-september-to-november-2026)).

## The checklist's first step writes the commitment

The ready card shows the checklist of UC-46 main.4. Its first step opens a dialog built on Radix's dialog, where the founder writes the text and saves it. She accepts the commitment by saving it, so the dialog has no second acceptance ([D-992](../decisions.md#phase-2-requirements-september-to-november-2026)). The dialog sends `write_confidentiality_commitment` for the person that `useCurrentPerson` gives, and the core refuses a blank text and any person outside the coordinators (P1 and P2 of the contract). The dialog keeps «Guardar el compromiso» off for a blank text, so the founder never sends one.

The dialog stays open while the core saves, and a refusal keeps the text and shows its reason above the buttons. The following table lists the reasons, each of which says that PACHA saved nothing except a fault of the core:

| The core answers | The dialog says |
| --- | --- |
| 403, a person outside the coordinators | «Solo una coordinadora puede escribir el compromiso.» |
| 404, a person whom the organisation does not know | «PACHA no encuentra tu persona en la organización.» |
| 422, a blank text | «El texto no puede quedar en blanco.» |
| 503 `CloudStoreUnavailable`, or 507 | The storage of the organisation does not answer, or does not receive what this computer writes (B1 of the contract). |
| 503 `TrustedTimeUnknown` or `SecureStoreUnavailable` | PACHA cannot check the trusted time, or the system's secure store gives no key. |
| No core, or 503 `CoreNotStarted` | «PACHA todavía no responde en esta computadora.» |
| 500 or 501 | «PACHA falló y no pudo confirmar que guardó el compromiso.» |

A computer whose core has not named the person yet answers «PACHA aún no sabe quién usa esta computadora.» and sends nothing, since the window reads the person once the founding is written. The step shows marked from the core's answer to the command, never from a second read of `get_founding_summary`, since a second read would hide the recovery code, which the core shows once ([D-1004](../decisions.md#phase-2-requirements-september-to-november-2026)). The step stays a button after the save, so the keyboard focus returns to it, and a second text replaces the first for the people who register afterwards (Q2 of the contract).

## The card that replaces the client calls six operations

A coordinator replaces the client or its secret later, when the reminder comes or the client must change (UC-46 V3). The card follows frame 936:152574 and opens at `#/reemplazar-cliente`, outside the frame, with the founding's brand panel and no list of stages. The card asks the coordinator for the organisation's storage, as step 1 of the main flow does at the founding. The query [`get_storage_client`](../design/synchronisation-and-membership.md#how-a-coordinator-reads-the-client-in-force) returns that storage with the client in force, and the card reads the query once issue #790 is built. The following table lists the calls, in the order of the card (S1 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)):

| Operation | When | What the card does with it |
| --- | --- | --- |
| `get_pending_work` | The card opens | Reads the coordinator's reminder. The notice opens with the UTC day of its `time_limit`; without the item, without a time limit or when the read fails, the notice keeps only its second sentence. |
| `list_client_audiences` | Google Drive with an organisation's account | Lists the Internal and the External client, as the founding does (V4). |
| `list_client_guide_steps` | Once her storage, kind of account and, for Workspace, audience are chosen | Lists the console pages, each opening in her browser; for a Google client, the card also asks her to confirm the publishing. An answer for a choice she left reaches no card. |
| `get_client_check` | «Reemplazar» | Leaves with the storage and the client she pasted, only when no fact is missing. A check that finds problems lists them and links the console page (E11), and the card records nothing. |
| `replace_storage_client` | After a check that found no problem for the same storage and client | Signs the client record (P3). A cloud store that does not answer, 503 `CloudStoreUnavailable`, shows «No se puede llegar a OneDrive. No se guardó nada.» (B1). |
| `get_join_code` | After the command | Gives the new code, shown with «Copiar el código». A failed read keeps the record signed and offers «Leer el código otra vez», which never sends the command again. |

The coordinator is `useCurrentPerson` of `renderer/api/current-person.tsx`, which `get_signed_in_person` fills. A computer with no person makes the card say so and offer only «Volver», as the import screen does.

The card has thirteen states, each shown by a story of `ReplaceClient.stories.tsx`:

| State | What the coordinator sees |
| --- | --- |
| Start | The notice with the reminder's day, no storage and no kind of account chosen, and no secret field. |
| Start without reminder | The notice keeps «Crea uno nuevo con la guía y pega lo que da la consola.». |
| OneDrive | The Azure guide, the identifier, «Secreto nuevo del cliente», the day it expires and the line «El secreto nuevo vence el 2 oct 2030, en 24 meses.». |
| Google Drive | The Google guide, the confirmation of the publishing, the identifier and «Secreto nuevo del cliente» with its hint. No day of expiry. |
| Secret missing | A Google client whose empty secret is marked «Falta. Pega el secreto que da la consola.», with the focus on the field and nothing sent. |
| Google Workspace | «¿Qué cliente crea la guía?» with «Interno» and «Externo»; the guide follows the choice (V4). |
| Fact missing | The storage, the kind of account, the audience, the confirmation, the identifier or the Google secret marked as missing, with the focus on the first. Nothing is sent. |
| Check found problems | What PACHA found wrong, the console page that fixes it and «No se guarda nada hasta que pase la comprobación.» (E11). Any edit drops the problems and asks for a new check. |
| Replaced | «PACHA firmó el registro del nuevo cliente. El registro de fundación no cambia.», the new code with «Copiar el código» and both outcomes of V3.3. The form stays, locked, and only «Volver» remains. |
| Replaced, Google Drive | As «Replaced», and the closing text says that nobody signs in again while the old secret stays active in the console. After the coordinator disables it, each person signs in again with the new code. |
| Code not read | The record is signed and the code is not read; «Leer el código otra vez». No text says that nothing was recorded. |
| Store does not answer | «No se puede llegar a OneDrive. No se guardó nada.» above the form, which stays editable. |
| No person | «Falta saber quién eres», and «Volver». |

The card sends `replace_storage_client` only after `get_client_check` found no problem for the same storage and client, and it locks the form while the check and the command run. The secret is required on Google Drive and optional on OneDrive, as at the founding, and the day it expires travels for OneDrive only.

The story `JourneyReplace` runs the replacement against a fake core, two more journeys run E11 and the code that is read late, and `window/e2e/replace-client.spec.ts` walks them with axe on every state it reaches and one keyboard-only path.

### The card's refinements depart from frame 936:152574

[D-1117](../decisions.md#how-the-coding-runs) allows a refinement where the Figma lacks a state or conflicts with a decision. The window calls only the operations of the catalog (S1 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). When the card was built, none returned the organisation's storage, its client or the day its secret expires, and the first six rows share that reason. The query `get_storage_client` now returns all three, and the card reads it once issue #790 is built. The following table records each refinement for the Figma's reconciliation:

| Refinement | Reason |
| --- | --- |
| The card opens with the chips of the storage and of the kind of account, none chosen, and offers Google Drive and OneDrive only. | The frame presumes that PACHA knows the storage. A card that guessed it could check a client against the wrong storage, and a network drive has no client (UC-46 E2). |
| The card asks which client the guide creates for a Google Workspace account. | The audience is a fact of the client ([D-772](../decisions.md#phase-2-requirements-september-to-november-2026), UC-46 V4), and the card does not read the client in force yet. |
| The card adds the field «ID del cliente», also when only the secret is new. | `replace_storage_client` needs the identifier beside a secret (P3), and the card does not read the client in force yet. |
| The card adds the field «Vence el secreto nuevo», a date, beside «Secreto nuevo del cliente». | The client record carries the day the secret expires (UC-46 V3.2), and the frame's line restates a day that nobody gave. The line counts whole months from today; a day under a month says «en menos de un mes», and today or a past day gets the day alone. |
| The notice names «la consola» until she picks her storage, then «Google Cloud Console» or «el portal de Azure», and opens with the expiry day only when her items hold the reminder. | The frame names the Azure portal and the day because it presumes both. Without the reminder, a day would be a guess. |
| The closing text gives both outcomes of V3.3: a client that keeps its identifier, and one with another identifier, which makes each person sign in again at the next start. | The card cannot tell whether the identifier changed. The frame says only «nadie vuelve a entrar». |
| The card lists the guide's pages, each opening in her browser, and the confirmation of the publishing for a Google client. | UC-46 V3.1 creates the client «as in step 1 of the main flow», and the frame draws no guide. A new choice of storage, account or audience clears the confirmation, which concerned another client. |
| A check that finds problems shows them on the card, with the console page and «No se guarda nada hasta que pase la comprobación.». | The frame draws no state of E11, which V3.2 applies. |
| The block after the replacement shows the join code's text beside «Copiar el código». | UC-46 V3.2 asks PACHA to show the code, and a copy that fails reads «selecciónalo y cópialo a mano», which needs the code on the card. |
| The form stays on the card, locked, after the replacement, and only «Volver» remains of the frame's two buttons. | A second «Reemplazar» would send the command again, and a signed record is never signed twice. |
| A read of the code that fails leaves the block with «PACHA no pudo leer el código nuevo para unirse.» and «Leer el código otra vez». | The frame draws no such state. The record exists once `replace_storage_client` answers, so no text says that nothing was recorded ([D-1114](../decisions.md#how-the-coding-runs), planner's ruling of 25 November 2026). |
| A cloud store that does not answer shows the failure banner of E3 without the connection state, above the form. | The frame draws no state of B1, and the card calls only the six operations above. |
| Without a person the card says so, as the import screen does, and offers only «Volver». | No frame draws the state. A computer has a person only once a founding or a sign-up has happened. |
| The brand panel shows no list of stages. | The frame draws none, since the card is no step of the founding. |
| On Google Drive, the card shows «Secreto nuevo del cliente», the hint «Si ya no tienes el secreto, abre el cliente en la consola y agrega uno nuevo.» under it, and no day. | The frame draws the field for OneDrive. Google's console shows a secret only when it creates it, and gives no day of expiry (the ruling of 27 December 2026 under [D-1114](../decisions.md#how-the-coding-runs)). |
| An empty secret on Google Drive is marked «Falta. Pega el secreto que da la consola.», and nothing is sent. | No frame draws the state, and Google refuses a client without its secret. The mark follows the identifier's. |
| On Google Drive the closing text says that nobody signs in again while the old secret stays active, and that each person signs in again with the new code after the coordinator disables it. | No record carries the new secret, so each other computer goes on with the old one, which Google accepts until the coordinator disables it. |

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
| «Imprimir el código» stands beside the recovery code and prints a page of its own. | Step 4 of [UC-46](../use-cases/UC-46.md) says that PACHA prints the code for her to keep on paper, and frame 935:152825 draws no way to print it ([the ruling of 31 December 2026](../decisions.md#how-the-coding-runs)). |
| The ready card says «Imprime su código de recuperación y guárdalo en papel.», where frame 935:152825 says that PACHA printed it. | Nothing prints until she presses the button ([the ruling of 31 December 2026](../decisions.md#how-the-coding-runs)). |
| With «Una unidad de red», the first card says that the drive needs no client, and asks for none. | Frame 49:1750 words the intro for a storage with accounts, and a network drive needs no client ([D-812](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Below 1440 px the panel narrows to 400 px; below 1024 px it becomes a band above the card. | The Figma draws the founding at 1440 px only, and the window may be 640 px wide ([D-403](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The ready card warns about a disk that is not locked, above the join code. | UC-46 main.4 asks for the warning when the disk is not locked ([D-959](../decisions.md#phase-2-requirements-september-to-november-2026)), and the Figma draws only a locked disk. |
| The ready card shows the join code's own text beside «Copiar el código», where frame 935:152825 shows only the button. | UC-46 main.4 asks PACHA to show the code, and a founder whose copy fails reads «selecciónalo y cópialo a mano», which needs the code shown on the card. |
| A shared drive's advice adds that every other member gets the shared folder «con el rol de colaborador, que agrega y cambia archivos pero no los borra»; frame 179:15228 names no role. | UC-46 main.1 gives every member who is not a coordinator the Contributor role on the shared folder alone, so that no member deletes the organisation's files ([D-1023](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The start card of V4 keeps «Crear el cliente con la guía» for every other account and drops the guide's hint while it asks for the audience; the description of each client comes from the fields of `list_client_audiences`. | Frame 936:152695 draws only a Workspace account, and the core gives the clients as fields, never as texts. |
| The card of E9 drops the frame's grey line «Con una cuenta de organización, PACHA puede decir: …» and shows that sentence as the lead when `get_access_reach` reports a block; when the read fails, the lead says only that the storage gave no access. | The line describes a second state of frame 936:152789, which the screen shows as its own state. |
| The card of E11 also opens after «Entrar con Google», when the storage refuses the client, and keeps «PACHA comprobó el cliente que pegaste.» | Frame 938:152775 draws the card after the check alone, and some refusals show only once a person signs in ([the arbiter's ruling of 27 December 2026](../decisions.md#how-the-coding-runs)). That sentence stays true, since the check ran before the sign-in. |
| The card of E11 adds «Volver a la guía» below the disabled sign-in. | E11.2 returns to step 1, where the check runs again, and frame 938:152775 offers no way back. |
| The state of E4 shows its text in the form's banner. | Frame 237:76686 draws the form unchanged and words E4 only in the case card of the prototype. |
| The state of E13 keeps «De tu organización, como Microsoft 365» on OneDrive. | Frame 938:152967 names Google Workspace on OneDrive, while the start card names each storage's own organisation account. |
| The checklist's first step is a button that opens a dialog where the founder writes the commitment. | Frame 935:152825 draws the checklist as plain rows, and no frame shows where the founder writes the text. UC-46 main.4 says she accepts it by saving it ([D-992](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The button underlines the step's label and sets it in «Marca/bosque texto», as the card's other links do; the six other rows keep the frame's look. | A control must differ from a row that only informs, and colour alone must not carry it ([D-1106](../decisions.md#rules-of-the-code)). |
| The dialog's field shows six lines, with the line, the radius and the focus line of the form's field (frame 72:510). | A commitment takes more than one line, and the design system has no field of several lines. |
| A saved step stays a button, and the dialog then says that a new text replaces the saved one. | The focus must return to a control that still exists, and the core keeps the latest text for the people who register afterwards (Q2 of the contract). |
| The guide's card asks for «Secreto del cliente» under the identifier on Google Drive too. | No frame draws the guide's fields, and Google refuses a client without its secret (the ruling of 27 December 2026 under [D-1114](../decisions.md#how-the-coding-runs)). |
| The hint «Si ya no tienes el secreto, abre el cliente en la consola y agrega uno nuevo.» sits under that field on Google Drive. | Google shows a secret only when it creates it, so a founder who closed the notice needs another way. No frame draws it. |
| An empty secret on Google Drive is marked «Falta. Pega el secreto que da la consola.», and nothing is sent. | No frame draws the state. The mark follows the identifier's. |
| The card of a founding whose summary failed takes the ready card's stage, with a «Leer el resumen otra vez» button. | No frame draws the state, which the planner's ruling of 25 November 2026 under [D-1114](../decisions.md#how-the-coding-runs) requires. |
| «Cómo contactarte» carries the mark «opcional». | E10 and precondition P3 of `found_organisation` require only the organisation's name, the full name and the display name; frame 49:1782 marks no field. |
| The place card shows only the warnings of the chosen kind of place; frame 179:15228 also shows the own drive's warnings as quiet text below a shared drive's advice. | `get_place_advice` answers for one kind of place, so the card shows each warning when she chooses the place it concerns: the own drive's warnings on «Mi unidad» ([D-779](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| On OneDrive and on a network drive, the ready card says that PACHA cannot turn off «editores pueden compartir» there, and names no shared drive of Google. | Frame 935:152825 words the warning for Google's shared drive alone, and UC-46 main.4 asks for it wherever the storage does not allow the setting. |
| The ready card warns that «editores pueden compartir» is on and says where to turn it off. | No frame draws the state. PACHA creates the folders with the setting off ([D-357](../decisions.md#privacy-and-storage)), so the founder must learn when Drive kept it on. |

## Open points

The following points wait for other tasks or for the planner:

- The local API names no refusal for a declined access: `SignInRefusedError` is outside its refusals, so the core's server answers 500 with its own plain text. The screen reads that 500 of `get_storage_account` as E9, and keeps a 500 that names `CoreFault` apart. A named refusal in the core would let the window tell E9 from any other fault.
- The local API answers a refused write and a lost connection during step 4 alike, with 503 `CloudStoreUnavailable`, so the card of E4 names both cases. A refusal per case would let it say which one happened.
- The card does not read the organisation's client in force yet, so it asks the coordinator for the storage, the kind of account, the audience and the identifier. The query `get_storage_client` returns the storage, the audience, the identifier and the day the secret expires. The arbiter decided that query on 15 December 2026 under [D-1114](../decisions.md#how-the-coding-runs), and the decision stays reopenable. Issue #790 makes the card open on the client that it replaces.
- No operation lets the founder read the commitment she saved, so the dialog opens empty and says only that a new text replaces the saved one. A read of the saved text would let the dialog open on it.
- The six other checklist steps stay plain text until their tasks give each an act: `stepActions` of `ReadyCard` takes one row for each step, in the core's key.
- The baselines of the ready card and of the dialog's states wait for a reviewer's comparison with frame 935:152825. Neither the printed page nor the dialog has a frame, and the Figma gains both when it is reconciled ([D-1117](../decisions.md#how-the-coding-runs)).
- The card opens at `#/reemplazar-cliente`, the address that the [home](home.md) gives two items: the reminder `ClientSecretRenewal` and the count of the client's places, `ClientPlacesUsed`. A coordinator whose home shows neither has no way into the card, although a client may also change for another cause, such as a founder's project that is lost (UC-46 V3.1). No frame draws a way for her.
