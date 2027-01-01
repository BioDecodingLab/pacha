# Sign up: the screens of a person whom the organisation invited

<!-- markdownlint-disable MD013 -- table rows hold one fact per cell and cannot wrap at 80 characters -->

## Overview

The sign-up screens let an invited person record herself in PACHA (UC-44). She pastes her join code, signs in, confirms the organisation, writes her names, accepts the commitment and reads what PACHA did. The screens cover the main flow, the variants V2 to V8 and the exceptions E2 to E7 and E10 to E14 of [UC-44](../use-cases/UC-44.md). They follow the Figma frames of «Registrarse» ([D-1117](../decisions.md#how-the-coding-runs)), keep their Spanish texts in one file ([D-1063](../decisions.md#rules-of-the-code)) and keep the brand panel plain until the organisation grants the tapir photo in writing ([D-1082](../decisions.md#repository-release-and-documents), [D-1113](../decisions.md#repository-release-and-documents)). The page ends with seven points left open.

## Background

The following table defines each term that this page relies on, with one example from the sign-up:

| Term | Definition | Example |
| --- | --- | --- |
| join code | The text that a coordinator sends an invited person. It carries the organisation's client and the fingerprint of its founding record ([D-772](../decisions.md#phase-2-requirements-september-to-november-2026)). | `pacha-join-1.eyJjbGll…` |
| client | The organisation's registration with the storage's console, through which PACHA reaches the storage. | A Google client, whose identifier ends in `.apps.googleusercontent.com`. |
| founding record | The first record of an organisation, signed by its founder. | A folder opens only when the record matches the code. |
| commitment | The organisation's text that each member accepts before PACHA saves her record ([D-959](../decisions.md#phase-2-requirements-september-to-november-2026)). | «Mantener en reserva a las personas que vea en sus fotos y videos.» |
| returning member | A person who signed up before and now uses another computer (V4). | An expert adds a new laptop. |

## The screens open at `#/registrarse`, outside the frame

The window shows the flow at the address `#/registrarse`, without the sidebar, under the title «Registrarse · PACHA». On a computer that knows nobody, PACHA opens this address as its first screen ([UC-44](../use-cases/UC-44.md) main.1, [D-1114](../decisions.md#how-the-coding-runs)). The window asks the core who she is when the core writes her record, and again on «Ir al inicio». «Fundar una organización» opens `#/fundar`, the [founding screens](found-the-organisation.md). The following table lists the parts under `window/src/renderer/screens/sign-up/`:

| Part | Files | What it does |
| --- | --- | --- |
| Flow | `SignUp.tsx` | Keeps her input and the current card, calls the core and words each refusal. |
| Start-up questions | `FollowUps.tsx` | Asks a known member for another display name (E13) or offers another organisation (V6). |
| Cards | `SignUpCards.tsx`, `sign-up.css` | Draw one card per step and per refusal, inside the founding's brand panel. |
| Rules | `sign-up.ts` | Reads the join code and the refusals, and gives the folders that her roles open, apart from React. |
| Texts | `texts.ts` | Holds every Spanish text. |

A known member sees the two start-up questions over the window. The window stays mounted and hidden behind the card, so it keeps what she typed, and the card takes the focus. Once the last card leaves, the focus returns to the field that she left ([D-1106](../decisions.md#rules-of-the-code)). The time of an open answer stops while a card covers the sequence ([UC-02](../use-cases/UC-02.md)).

The name question comes before the offer, and a card stays until she answers it, so she reads the result of the organisation that she joins. PACHA asks for the name until she saves a free one. Once she leaves the offer of another organisation, it does not return until the next start, whatever screen she visits. A core or a storage that does not answer asks her nothing, and the next start asks again.

## The screens call fourteen operations of Synchronisation and membership

Every call goes to one address of the local API ([D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The following table lists them in the order of the flows:

| Operation | When | What the screen does with it |
| --- | --- | --- |
| `get_storage_account` | «Entrar con Google» or «Entrar con Microsoft» | Signs in once through the client of each code, since the flow needs the account. A client that the storage refuses marks its code (E11), and no later call leaves. |
| `get_access_reach` | A sign-in that is refused (E10) or gets no answer (E14) | Words what the access reaches and whether an administrator blocks it. When the client may be full, the card of E14 shows instead. |
| `list_organisations_found` | After the sign-in | Lists the organisations whose folders match her codes (main.2, V5). |
| `list_folders_failing_check` | Nothing matches | A folder that it lists opens the card of the founding record without a valid signature (E5). |
| `list_folders_with_founding_record` | Nothing fails the check | A listed folder opens the card of the code that matches none (E12); an empty list opens the card of no organisation (E4). |
| `get_organisation_in_folder` | «Abrir la carpeta», once she gave the folder, a user name and a password | Gives the organisation of the folder that she types (E3). |
| `get_sign_up_prefill` | «Unirme», or «Seguir» on a network drive | Fills the full name that a coordinator recorded, and gives the commitment's text. |
| `sign_up` | «Entrar a PACHA» | Records her with her names, her key and her accepted commitment. |
| `register_computer_key` | «Ya me registré en otra computadora» | Registers this computer's key and asks no names (V4). |
| `get_sign_up_result` | After either act | Gives her roles and this computer's key. A failed reading offers «Leer el resumen otra vez» and «Ir al inicio». |
| `get_disk_lock_advice` | After the result | Warns of an unlocked disk and names the lock to turn on (V7). |
| `get_display_name_conflict` | At the start of a known member | Gives the name that an earlier member took (E13). |
| `change_display_name` | «Guardar» | Records the other name. |
| `list_organisations_offered` | At the start of a known member | A listed organisation opens the offer (V6). |

A coordinator's computer calls `countersign_key_registration`, so no sign-up screen calls it ([D-954](../decisions.md#records-and-trust)).

## A refused call says why

The card that made the call words the refusal and keeps what she typed. A used computer login opens its own card (E7), and a refused access returns to the first card (E10). A plain 500, an error that carries a text and no name, reads as a refused access only after `get_storage_account` and `list_organisations_found`. After any other call, a plain 500 says «PACHA falló y no pudo confirmar la operación». `sign_up`, `register_computer_key` and `change_display_name` say the same after a lost connection, since the core may have saved her record.

## The screens have these states

Each state has a story in `SignUp.stories.tsx`. The following table lists them:

| State | Flow | What she sees |
| --- | --- | --- |
| Start | main.1, V3 | The code's field, the sign-in and what the record files keep. Below them, the offer «Fundar una organización». |
| Missing code | V3 | Who sends the code. The offer to found stands once, below the ways to join. |
| Invalid code | E11 | The field takes the focus over «Este código no es válido. PACHA no guardó nada.», and no call leaves. |
| Refused client | E11 | The field of the refused code takes the focus over «El almacenamiento no acepta el cliente de este código.», whom to tell and what to do with a new code. |
| Declined | E10 | What the access reaches, and the administrator's block. |
| Client may be full | E14 | That Google did not answer PACHA, and that the client is full if Google's page said so. She signs up with the new code that the coordination sends. |
| Confirm, Confirm two | main.2, V5 | Each organisation, who shared its folder and a box to choose it. |
| Details, Details missing | main.3, V2, E6 | Her names, the commitment and this computer, with what is missing or taken. |
| Ready | main.4 | The disk, the key, the folders and who can read her work. A disk that PACHA could not check says so. |
| Ready unlocked, coordinator, returning, awaiting | V7, V8, V4, E2 | The warning of the disk, the three folders, the added computer or the wait for a role. |
| Network, Network found | E3 | The folder with PACHA's own user name and password, then the organisation that the folder holds. |
| Network no organisation | E3, V3 | The message that the folder has no signed founding record, and «Fundar una organización» under it. |
| No organisation, Unsigned, Mismatch, Login in use | E4, E5, E12, E7 | Why nothing was recorded, and the way on. |
| Confirm, Unsigned and Mismatch without a sharer | main.2, E5, E12 | The same cards for a folder whose sharer the storage does not name, such as one in her own drive. |
| Unread | main.4 | «Tu registro se guardó», «Leer el resumen otra vez» and «Ir al inicio». |
| Offered | V6 | «¿Quieres unirte?», the code and «No unirme». |
| Not joined, Not joined unconfirmed | V5, V2 | The organisation that she left after she joined another, and the way on. After an unconfirmed act, the card claims nothing of what was saved. |
| Next refused | V5 | The fault of PACHA, with «Ir al inicio» beside «Seguir con». |
| Clash | E13 | Who she is, the taken name and a field for another. |
| Microsoft | main.1 | The sign-in of a Microsoft client. |

«Cancelar» leaves the form and records nothing, and a brief notice says so (V2). After an act that PACHA could not confirm, the notice says that PACHA could not confirm what it saved, since the core may hold her record. The flow leaves E1 to the screens of the updates, and the warning of the disk at later starts to issue #544.

Several codes join their organisations one after the other (V5). Once one of them holds her record, «Cancelar» opens the card that names the organisation she did not join. A next organisation that the core refuses leaves «Ir al inicio» beside «Seguir con», so a refusal that repeats does not hold her.

## The screens depart from the Figma in the following places

Each departure keeps the design system ([D-1117](../decisions.md#how-the-coding-runs)):

| Departure | Reason |
| --- | --- |
| The tagline names no organisation, and the panel has no photo. | [D-1082](../decisions.md#repository-release-and-documents) and [D-1113](../decisions.md#repository-release-and-documents). |
| No «Español / English» switch. | The texts of this screen have no English twin yet, so a switch would change nothing (point 3 below). |
| «Añadir el código de otra organización» on the first card. Until version 1.0.0 the window [hides the button and the offer of another organisation](application-frame.md#the-window-hides-each-part-that-a-later-version-brings). | The frame has one field, and V5 needs two codes. |
| «La carpeta de mi organización está en una unidad de red» on the first card. | No frame leads to the card of the network drive (E3). |
| «Si tu organización todavía no usa PACHA, fúndala aquí.» and «Fundar una organización» stand below the ways to join from the start. Frame 237:75818 draws the button only under the message of a missing code. | A newcomer cannot guess that a sign-in with no code brings up the offer ([the ruling of 31 December 2026](../decisions.md#how-the-coding-runs)). |
| The card of a network drive offers «Fundar una organización» under the message of a folder without a founding record. | The founder of a network drive reaches that message with her own folder, and no frame draws it. [UC-44](../use-cases/UC-44.md) V3.1 makes the same offer on a storage with accounts ([the ruling of 31 December 2026](../decisions.md#how-the-coding-runs)). |
| The sign-in names Microsoft for an Azure client, carries no brand icon and warns only for Google. | Version 1.0 works with Google Drive and OneDrive, and the icon set holds no brand. |
| The header of the third step names no role. | No operation gives the role before `sign_up`. |
| «Tu cuenta coincide con tu registro» shows only when a record matches her account. | A person whom nobody recorded has no record to match (E2). |
| «Ya me registré en otra computadora» on the third step, when a record matches and on every network drive. | No operation says whether she signed up before, and a drive has no account to match (V4, E3). |
| The commitment starts unchecked, and the switch turned off keeps her on the form. | She must accept, and `sign_up` always registers this computer. |
| «Disco bloqueado.» names no lock. | `get_disk_lock_advice` answers nothing for a locked disk. |
| The warning of an unlocked disk names one lock, and frame V7 names three. | `get_disk_lock_advice` answers the lock of this computer's system. |
| The card of the added computer shows no display name. | `get_sign_up_result` gives none. |
| The row on the lock says «esta computadora», where frame V8 says «Windows». | No operation names the system. |
| Frames E2 and V7 word the rows of the key and the folders shorter. | Each fact keeps one wording on every card. |
| The cards of V4, V7, V8 and E2 say who reads her work, which their frames omit. | [UC-44](../use-cases/UC-44.md) main.4 asks for the sentence. |
| The card of the taken name says «Otro miembro» and «tu rol», where frame E13 names the organisation and the role. | The row above already names both. |
| A network drive first shows «Abrir la carpeta», before the organisation. | PACHA reads the folder once she gave the three fields. |
| A card names the organisation that she did not join. | No frame shows her leaving a second organisation (V5). |
| The cards of a refused next organisation and of a summary that does not come offer «Ir al inicio». | No frame shows either case, and the card's other act may fail again. |
| A code whose client the storage refuses is marked with words of its own, which send her to the coordination for a new code and say that PACHA saved nothing. | No frame draws the case, and a lost connection would be the wrong cause ([the arbiter's ruling of 27 December 2026](../decisions.md#how-the-coding-runs)). The words name no console, since only a coordinator can mend the client. |
| Under a missing code, a refused access or a client that may be full, the first card keeps parts that frames V3, E10 and E14 omit, such as its links and its notes. | She goes on from the same card. |
| A row of a folder that matches no code shows the folder's name and the initials of who shared it. | The core gives the folder, and no organisation's name. |
| A row without a sharer takes the organisation's initials and leaves out «Te compartió la carpeta». The card of E12 says «No coincide con tu código» instead, and the card of E5 places the folder «En tu Google Drive». | Frame 959:174336 always names a sharer. The storage names nobody for a folder in her own drive or in a shared drive, and it may leave out who shared another. |
| The band of E14 says that Google did not answer PACHA, and that the client is full if Google's page said so. Frame 960:186117 says that Google refused her because the client is full. | Google tells her alone that the client is full, so the core reports only that it may be (`client_may_be_full`, the arbiter's ruling of 27 December 2026 under [D-1114](../decisions.md#how-the-coding-runs)). |
| The line with the clock starts with «En ese caso», and leaves out «PACHA avisó a la coordinación», which frame 960:186117 draws. | The client may still have places, and her computer reaches no folder of the organisation from which it could alert anyone. The coordinators read on their [home](home.md) that the client is full. |
| Her old code stays in the field, so «Pega aquí el código nuevo» shows once she empties it. Frame 960:186117 draws the field empty. | She may only have left Google's page open, and the same code then signs her in. |
| The quiet texts take «Neutros/tinta 2», and so does an icon beside one. | «Neutros/tinta 3» reaches about 3:1 on white, and a text needs 4.5:1 ([D-1106](../decisions.md#rules-of-the-code)). An icon keeps the ink of its line. |

Below 1440 px the panel narrows, and below 1024 px it becomes a band above the card, as in the founding.

## Seven points are left open

The following points need the planner or a later task:

1. No operation reads a join code, so the window reads it as the core writes it and takes the storage from the form of the client's identifier.
2. No operation says whether a member signed up before. `register_computer_key` also accepts a person whom a coordinator recorded and who never signed up, so the button of V4 relies on her answer and could skip the commitment.
3. [UC-44](../use-cases/UC-44.md) asks for English and a language switch on the first screen ([D-775](../decisions.md#phase-2-requirements-september-to-november-2026)). This screen has neither yet: its texts wait for their English twin ([ADR-0046](../adr/0046-put-an-english-twin-beside-each-text-file.md)), and issue #1186 builds the switch.
4. On a network drive the core's `register_computer_key` refuses every person, since no record keeps her PACHA user name. The button of V4 therefore ends in a refusal there, as the [design of the module](../design/synchronisation-and-membership.md) records.
5. Each local store holds one organisation until issue #545, so the window [hides the second organisation of V5 and the offer of V6](application-frame.md#the-window-hides-each-part-that-a-later-version-brings) until version 1.0.0.
6. A dialog is drawn outside the part of the window that a start-up question hides. A dialog that she opened before a late question therefore stays over the card.
7. When two people share folders of one founding record, the confirmation shows both rows, and the core refuses «Unirme» with the answer 404 ([RF-7](../security/threat-model.md#computers-meet-in-the-cloud-store-through-the-record-files)). The window then says that PACHA failed, since no text of its own tells her of the two sharers yet.

## Tests

The following files under `window/` prove the screens:

| File | What it proves |
| --- | --- |
| `screens/sign-up/sign-up.test.ts` | The join code, read from the core's own output and cut at every length, the refusals and the folders of each role. |
| `screens/sign-up/SignUp.test.tsx` | Each flow of UC-44 that the screens cover, each refused call and the two start-up questions, against a fake core. |
| `App.sign-up.test.tsx` | The address, the reading of the person after the sign-up and the offer at the start. |
| `e2e/sign-up.spec.ts` | Axe on every card at 1440, 1024 and 640 px, two paths with the keyboard alone and the visual baselines. |

The paths of the first three files start at `src/renderer/`. The acceptance scenarios of UC-44 test the service layer and are not changed here.
