# People: invite, change and remove the organisation's members

<!-- markdownlint-disable MD013 -- table rows hold one fact per cell and cannot wrap at 80 characters -->

## Overview

The people screen is «Personas», at the address `#/personas` of the group «Coordinar»; «Tu registro» also opens at `#/tu-registro`. A coordinator lists, invites, changes, sets inactive, anonymises and deletes people, gives and removes their roles and specialties, and revokes a computer, as [UC-36](../use-cases/UC-36.md) describes. Any person disconnects her own computers and chooses her language in «Tu registro» ([D-600](../decisions.md#phase-2-requirements-september-to-november-2026)). The screen follows its Figma frames ([D-1117](../decisions.md#how-the-coding-runs)), and the refinements below record where it departs.

## Background

The following table defines each term that this page relies on, with one example from the screen:

| Term | Definition | Example |
| --- | --- | --- |
| person | A member of the organisation in any role ([D-397](../decisions.md#phase-2-requirements-september-to-november-2026)). | A volunteer who annotates. |
| role | What a person may do; one person may hold several. | «Anotador» and «Experto». |
| join code | The short text that a coordinator sends to an invited person, who pastes it when she opens PACHA. | «BOSQUE-7K3M-Q9TD». |
| revoke | To stop accepting what one computer signs from then on. | A lost laptop. |
| anonymise | To erase a person's name and contact while keeping her work ([D-770](../decisions.md#phase-2-requirements-september-to-november-2026)). | A former volunteer asks to leave. |
| entry | A person whom a coordinator recorded and who has not signed up yet ([D-1114](../decisions.md#how-the-coding-runs)). The screen calls an entry an invitation. | The coordinator invited an annotator, who has not opened PACHA. |
| specialty | The classes, orders and families that an expert or a specialist knows, chosen from the species list ([D-768](../decisions.md#phase-2-requirements-september-to-november-2026)). | «Mammalia» and «Carnivora». |

## Pages of the screen and the operations behind them

The following table gives each page or dialog, the flow of UC-36 it serves and the operations it calls:

| Page or dialog | Flow of UC-36 | Operations |
| --- | --- | --- |
| Listing with figures, filters, search and pages of five | Retrieve | `get_people_listing`, `get_person`, `get_person_by_contact` |
| «Invitar a una persona» and the join code | Create, V1, V7, V11, E1, E5 | `get_storage_client`, `list_taxonomic_groups`, `get_person_by_full_name`, `create_person`, `get_person_by_contact`, `get_person`, `get_person_invitation` |
| One person: data, roles, specialty, activity, computers, assignments and kept backups | Retrieve, Update, V2, V3, V9, E6, E8, E9, E12, E13 | `get_person`, `list_taxonomic_groups`, `update_person`, `get_latest_security_act`, `list_backups_kept`, `list_active_coordinators` |
| The question of a waiting sign-up on a network drive | V7, V11, UC-44 E2 and E3 | `get_join_code`, `get_people_listing`, `get_person`, `update_person` |
| Deactivation, open assignment and backups | V9, V10, E3 | `list_unsent_media`, `update_person`, `list_open_assignments`, `list_backups_kept`, `list_active_coordinators`, `record_backup_keeper`, `get_person` |
| Removal of an expert or specialist role | V12 | `list_fields_leaving_final`, `exclude_person_answers` |
| Revocation of a computer | V4, V10 | `get_connected_device`, `list_unsent_media`, `revoke_computer_key` |
| Anonymising | E7 | `get_anonymisation_warning`, `anonymise_person` |
| Deletion | Delete, E2, V10 | `list_unsent_media`, `delete_person`, `get_person_removal` |
| «Qué puede hacer cada rol» | V5 | `list_role_permissions` |
| «Tu registro» | Retrieve, V6, V8, E11 | `list_connected_devices`, `disconnect_computer`, `get_language`, `change_language`, and for a coordinator who is an expert or specialist `get_person`, `list_taxonomic_groups` |

A refused act shows the reason in words, and E6 names the coordinator who must act. A full cloud stops every act except the security acts, which the core saves into its reserve (E12). A person whose name the core leaves empty never shows blank.

No record carries a full name ([D-770](../decisions.md#phase-2-requirements-september-to-november-2026)), so a computer learns the full name that another computer typed from the person's file, at its next exchange. Until then, the screen names her by her display name, which it reads with `get_person`. A person with neither name reads «Persona sin nombre», or «Persona anonimizada» once she is inactive.

On a network drive, a person who signed up waits in the list with «Espera un rol» as soon as a coordinator's exchange brings her file. The coordinator then gives her a role or deletes her, as with any other person ([D-1003](../decisions.md#phase-2-requirements-september-to-november-2026), [the sign-ups that wait](../design/synchronisation-and-membership.md#how-a-new-computer-key-comes-to-be-trusted)).

## The question of a waiting sign-up

On a network drive, PACHA cannot tell that a sign-up is a person whom a coordinator invited, because the drive has no accounts ([D-812](../decisions.md#phase-2-requirements-september-to-november-2026)). The page of a waiting sign-up therefore asks «¿Ya tenía una invitación?» above her data, when at least one entry exists. An empty answer of `get_join_code` tells the page that the storage is a network drive, and on any other storage the page asks nothing. The following table gives what each answer does ([D-1114](../decisions.md#how-the-coding-runs)):

| Answer | What the page does |
| --- | --- |
| No answer yet | The page saves nothing and asks for the answer. No option starts chosen, and the page tells the coordinator to ask the person herself, because an equal name proves nothing (UC-44 E3). |
| An entry | Her roles and specialty replace what the form held, and the coordinator may then change them. The save confirms the sign-up and removes the entry, as [what becomes of the entry](../design/synchronisation-and-membership.md#how-a-new-computer-key-comes-to-be-trusted) says. |
| «Es otra persona» | The save confirms the sign-up alone, and every entry stays (V7). After an entry, this answer starts the form again, without the entry's roles and without the changes that the coordinator made by hand. |

The entries with the same full name come first and carry «Mismo nombre completo», whatever their capitals and accents. Each entry shows its roles, its status and its contact, which tell two entries apart (V7). Every answer needs at least one role, because a role confirms the sign-up. The core refuses an entry who already used PACHA, who holds an open assignment or who was anonymised meanwhile. The page then says why in words about the invited person, and it reads the entries again.

## The invitation and the specialty

The invitation asks `get_storage_client` when it opens. The answer decides its words, as the following table shows:

| Storage | What the dialog says and asks |
| --- | --- |
| Google Drive or OneDrive | The dialog promises the shared folder and a join code, and asks for the e-mail of the storage account. |
| Network drive, for which the core answers nothing ([D-812](../decisions.md#phase-2-requirements-september-to-november-2026)) | The dialog says that no code exists, asks for «Correo o teléfono» and checks no e-mail form ([D-933](../decisions.md#phase-2-requirements-september-to-november-2026)). An empty or repeated contact names no account. |
| Not read yet, or the read failed | The dialog promises neither a code nor a shared folder, uses the words of a network drive for the contact, and the coordinator can still invite. |

An expert in the invitation, and an expert or specialist on a person's page, take a specialty from `list_taxonomic_groups`. The coordinator picks groups under «Clase», «Orden» and «Familia» and never types one ([D-768](../decisions.md#phase-2-requirements-september-to-november-2026)). The specialty may stay empty until later, and an invitation without the expert role sends none.

`update_person` takes the whole specialty and replaces the old one, so a released group leaves it. The page sends a specialty only when it changed. A change of specialty needs room in the cloud, so a full cloud still saves the removal of a role that the page sends alone (E12).

## States

The stories of the screen show the following states:

- the listing, the core that does not answer, an anonymised person and the role matrix;
- one person, a new specialist, a refusal on the page, a revoked computer and the backups she keeps;
- the invitation, on a cloud storage and on a network drive, missing data, a repeated name, a repeated account and the join code;
- the specialty of an expert in the invitation and on a page, and a species list with no group;
- the open assignment, unsent media, the backups, the exclusion, the revocation, anonymising and deletion;
- the question of a waiting sign-up: open, answered, saved without an answer and with entries that could not be read;
- «Tu registro».

Each state passes axe in the light and dark modes. Each state that the Figma draws has a baseline at 1440, 1024 and 640 px. The listing has one in dark mode, as its dark frame draws it. The person's page has one too, and so has the answered question, whose focus ring a dark card could hide. No frame draws a network drive or a specialty, so four states have baselines of their own: the invitation on a network drive, the answered question of a waiting sign-up, the specialty of an expert in the invitation and an expert's page. Two keyboard paths give and change a specialty.

## Refinements of the Figma

The following table records each departure from the frames and its reason:

| Refinement | Reason |
| --- | --- |
| A specialty shows as rows of chips under «Especialidad», with its names written out above them on a person's page. | No frame draws a specialty, and the design system's chips take several choices ([D-1117](../decisions.md#how-the-coding-runs)). |
| A species list that could not be read offers «Reintentar» in the specialty, and the focus stays on the specialty. | No frame draws this failure, and its message asks the coordinator to try again ([D-1117](../decisions.md#how-the-coding-runs)). |
| A network drive changes the lead and the contact field, and the dialog says nothing that a network drive lacks. | No frame draws a network drive ([D-1114](../decisions.md#how-the-coding-runs)). |
| The page of a waiting sign-up asks which invitation she had, in a card between the header and the data of frame 53:3183. | No frame draws the question, and without it «Personas» lists one person twice ([D-1117](../decisions.md#how-the-coding-runs), [D-1114](../decisions.md#how-the-coding-runs)). |
| Entries that could not be read offer «Reintentar» in the question. The focus stays on the question, and it goes to the person's data when nothing is left to ask. | No frame draws this failure, and every screen works with the keyboard alone ([D-1106](../decisions.md#rules-of-the-code)). |
| The title of a registration reads «Registraste a Gabriel Ramos». | PACHA records no gender, so the title names the act ([D-1114](../decisions.md#how-the-coding-runs)). |
| A group of a specialty that the species list does not name shows as a count, and a save keeps it. | Two computers may make two groups of one name, and a group may not have arrived yet. A save that dropped the group would erase it from the record unseen. |
| The column reads «Última sincronización», not «Última actividad». | No read gives a person's last activity; her computers give their last synchronisation. |
| Each row shows the count of open assignments, and the header the holders of the coordinators' folder. | UC-36 Retrieve asks for both. |
| The header holds a button «Tu registro», and a person who is no coordinator sees only that page at `#/personas`. | The Figma opens the page from her name, which the sidebar's card does at `#/tu-registro` ([application frame](application-frame.md)). The button is a second way from the listing. |
| A role reads in one form, such as «Anotador». | PACHA records no gender. |
| The dialogs say «código de unión» and «cuenta de almacenamiento», not «código de ingreso» and «cuenta de Google». The revocation names no computer to disconnect from. | The glossary names the join code, and the organisation may use another storage ([D-812](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The invitation offers no «Especialista». | UC-36 grants that role later, with an end date. |
| Each «En parte» cell of the role matrix writes its part, and use cases share a row only when every role holds all or none, except «Tomar un lote y anotar». | Every cell comes from the core's matrix, so a refusal is explained truthfully. |
| A person's page adds the button «Volver a personas» below the path of the top bar. | The levels of the path do not open, and a window under 1024 px draws no path. |
| A person's page has «Reactivar», the fields of a new specialist and the last change of access. | The frame draws no state for V2, V3 and E12. |
| A person's page adds who granted each role, a specialist's time limits and the shared folders. | UC-36 Retrieve, V2 and V3 show them, and the frame draws none. |
| The page of anyone but an active coordinator lists the backups that she still keeps. | V9 records the next keeper after the disk is collected, which can be days later. |
| A computer reads «Computadora sincronizada el 12 nov a las 7:50», or «Esta computadora». | The core keeps no name for a computer, so the frame's «Laptop de la casa» cannot show. |
| A revocation that has not arrived gives no time. | It counts from its arrival at the cloud ([D-603](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| A role, a revocation or a change of access with no author name shows without one, such as «Dado el 1 oct.». | The core leaves the name empty for an anonymised author, and also for a grant that it has not read back yet. A stand-in name could be false. |
| An anonymised person reads «Persona anonimizada», with no number. | The core keeps no name of her and gives no number, while UC-36 writes «Persona anonimizada 1». |
| A person's page words a missing full name as «No está en esta computadora». | The field «Nombre completo» must not show the display name as the full one. |
| The warnings of V7 and E1 give the other record's roles and status. | UC-36 asks for them, to tell two people apart. |
| The dialogs of V10 keep their button off while PACHA reads the unsent media. | A decision made before the list could lose photos that only that computer holds. |
| The icons are plain strokes drawn after the frames' Phosphor icons. | The Phosphor package had no release in twelve months ([D-1051](../decisions.md#technology-of-the-modules)). |
| «Anonimizar» is off while the person is active. | E7 requires her to be inactive first. |
| The anonymising dialog lists the effects that the core names, and the deletion dialog drops «Nada apunta a él». | The core gives no counts, and it learns what points at a person only when asked to delete (E2). |
| A change of page starts at the top and takes the focus. | The keyboard and the screen reader follow the change (WCAG 2.2). |

## Left open

The screen leaves the following points open:

- Only a coordinator reads a specialty, since `get_person` is the coordinators' read ([D-190](../decisions.md#phase-2-requirements-september-to-november-2026)). An expert or specialist who is no coordinator therefore sees no specialty in «Tu registro», although [D-768](../decisions.md#phase-2-requirements-september-to-november-2026) says that she does. A read of her own record would close the gap.
- A coordinator cannot remove a group that the species list does not name, such as the second of two groups called «Mammalia». The page counts the group, draws no chip for it and sends it again at each save.
- The deletion dialog says that PACHA stops sharing folders with the contact, also on a network drive, where PACHA shares nothing.
- The exclusion preview of V12 gives two counts and lists no field. `list_fields_leaving_final` carries identifiers only, and no operation of the screen names a field or a sequence.
- The core marks no person as anonymised. An inactive person who has neither name therefore reads as anonymised. She also reads so while she has no display name and this computer has not read her person file.
- `change_language` records the choice, and every screen is still in Spanish (V8).
- The dialog of E3 lists what `list_open_assignments` gives, which leaves out an escalation and an assignment whose record has not arrived. The core counts both as open, so for a person who holds nothing else, the core refuses the change and the dialog names no batch.
