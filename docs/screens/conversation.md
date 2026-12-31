# Conversations: discuss a hard sequence

<!-- markdownlint-disable MD013 -- table rows hold one fact per cell and cannot wrap at 80 characters -->

## Overview

The screen «Conversaciones» lets experts, specialists and coordinators read and write the dated, signed messages of one sequence, and lets an annotator read the reply to her doubt ([UC-45](../use-cases/UC-45.md), frame 51:2216). The screen asks an annotator to accept that opening the reply closes her answers before it reads anything ([D-717](../decisions.md#phase-2-requirements-september-to-november-2026)). A coordinator also erases a message's text ([D-957](../decisions.md#phase-2-requirements-september-to-november-2026)), and one who is also an expert shows the messages of an open field on purpose ([D-744](../decisions.md#phase-2-requirements-september-to-november-2026)). The core has no operation that lists conversations, so only an annotator has a list here.

## Background

The following table defines each term that this page relies on, with one example from the screen:

| Term | Definition | Example |
| --- | --- | --- |
| conversation | The messages about one sequence, each on one observation field. | The messages of a sequence taken at station RIO03. |
| doubt | The message that a flag for review or an escalation carries. An annotator writes the first kind and an expert the second ([D-271](../decisions.md#phase-2-requirements-september-to-november-2026)). | «¿Tapir o pecarí?» |
| hidden field | A field whose messages the person may not read yet. The screen says how many messages it holds. | «conteo (2)» before she answers the count. |
| citation | The photo, or the moment of a clip, that a message points to. | «foto 2», «video en 0:07». |
| Final | A field whose consensus rule is met. | An annotator reads the reply once her flagged field is Final. |

## The address names the sequence

The sidebar entry «Conversaciones» opens `#/conversaciones`, and `#/conversaciones/<sequence>` opens one sequence's conversation. The tab «Conversación» of [the review screen](review-a-doubtful-field.md) links to that address. Every person with a role sees the entry, and the core decides what each one reads ([D-275](../decisions.md#phase-2-requirements-september-to-november-2026)).

## What each person sees

The following table gives the screen by the person's roles:

| Person | The list card | The conversation card |
| --- | --- | --- |
| Annotator | Her Final flagged fields, in «Con respuesta» and «Sin respuesta» (V3, E5). | Read only, after «Abrir la respuesta», with the media that a message cites. Where no flagged field has a reply, the card names those fields and records nothing. |
| Expert | A line that says PACHA lists no conversations. | The messages of the fields she answered, the box of a new message and the count of each hidden field. Once she reads a message, a note says that her answer stays locked. |
| Specialist | The same line. | The messages of the fields she answered, the media, and one count of the hidden messages. A line says that she cannot write yet, in place of the box. |
| Coordinator | The same line. | The box with «Para», «Borrar el texto» and the backups that still hold an erased text. A hidden field waits until she has answered the sequence ([D-1018](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Coordinator who is also an expert | The same line. | Also «Mostrar los de …» for each hidden field, which the core allows to both roles together (V8). |

The annotator's card never reads the conversation while her two lists load or fail, because an unread list could hide a reply that she has not opened. The screen reads both lists again at each address, for the same reason ([D-717](../decisions.md#phase-2-requirements-september-to-november-2026)).

## The operations it calls

The following table lists each operation with the moment of its call:

| Operation | When | Use-case step |
| --- | --- | --- |
| `list_answered_doubts`, `list_unreplied_final_doubts` | At each address, for an annotator | V3, E5 |
| `open_reply` | At «Abrir la respuesta», before the conversation is read | V3 |
| `get_conversation` | On opening, and again after each act | main.1, main.2 |
| `list_sequence_media` | With the conversation, for an expert, a specialist or a coordinator. The core admits no annotator. | V5 |
| `list_observation_fields` | With the conversation, for an expert or a coordinator. The core admits no specialist and no annotator. | main.2, main.3 |
| `get_medium` | For the medium on view, when it changes | V5 |
| `list_ready_replies`, `get_people_listing` | With the box; the people only for a coordinator | V1, V6 |
| `list_people_who_may_read` | When she names a person, and when the field then changes | V9 |
| `get_media_reference` | At «Citar» | V5, E4 |
| `write_message`, `get_last_message`, `get_addressee_notice` | At «Enviar» | main.3, main.4, V1 |
| `get_reading_barrier` | When the core refuses the person named | E3 |
| `open_field_messages` | At «Mostrar», after the warning, for a coordinator who is also an expert | V8 |
| `erase_message_text`, `list_backups_not_cleaned` | At «Borrar el texto», and for each erased message that a coordinator reads | V7 |

`get_message` stays unused, because `get_conversation` already gives each message whole. A new message starts on the field of the last one, and a reply keeps the field of the message it answers.

## Its states

The following table lists the states beyond the conversation itself:

| State | What the screen shows |
| --- | --- |
| No sequence in the address | «Ninguna conversación abierta», beside the list. |
| An annotator's lists are on their way | «Leyendo tus dudas…», with no count. |
| No message written | «Nadie ha escrito todavía.» |
| Every message hidden | The count of the hidden messages, without «Nadie ha escrito todavía.» (V8.1). |
| Refused to read (E1) | Whose the conversation is, and no message. |
| Refused to write (E3, E6) | The reason, with the message kept in the box. |
| A field that the sequence lacks | «La secuencia no tiene ese campo», with the message kept in the box. |
| A moment outside the clip (E4) | Which media the sequence holds, and the range of the cited clip. |
| A message that waits (E2) | The mark «por enviar». |
| An erased message (V7) | «mensaje eliminado», with its author, role, date and field. |
| A failed erasure (V7) | A line in the dialog that says the text is still on the message. |
| No core, or a part not built | The reason, with «Volver a intentar». |

The erasure's dialog warns that a doubt's text also leaves the review screen (V7). Every message of an annotator is a doubt, since an annotator writes no other kind. An expert's opening message may be an escalation's doubt, so the dialog words that warning as a condition.

## Where the screen refines the Figma

The following table lists each difference from the frames and its reason ([D-1117](../decisions.md#how-the-coding-runs)):

| Difference | Reason |
| --- | --- |
| No «Abiertas», «Resueltas», «sin leer» or red dots; the list holds only an annotator's doubts. | No operation lists conversations or unread messages. |
| The crumb and the rows show the station, and the heading adds the date and the time, in place of the sequence's code. | No operation that the screen calls gives a code for a sequence. |
| No «Abrir la secuencia». The media show inside the card, one at a time. | No screen shows a single sequence yet, and a citation needs a place to open (V5). |
| Each medium's button counts its messages, and the photo carries no marks. | A citation holds a medium and a moment, and no position on the picture. |
| The whole photo shows, uncropped. | A crop could hide the animal under discussion. |
| An annotator sees only cited media, named «medio citado» or «video citado». | The core lets her open a medium and not list the media of the sequence. |
| A specialist has no box, no ready replies and no «Citar un momento» (frame 193:15408). | No operation gives her the identifier of a field, which `write_message` takes. |
| «Responder» and «Borrar el texto» on each message, and «Descartar» in the box. | A reply takes its field, V7 and V4 ask for these acts, and the frames draw none. |
| A panel asks before an annotator opens the reply. | V3 warns that opening closes her answers, and no frame draws the warning. |
| «Para» and the field are lists, in place of «@» and the field chip, and only a coordinator has «Para». | `write_message` takes a person's identifier, and only a coordinator has an operation that gives it. |
| No «respuesta» tag. | No operation says which message is an answer. |
| The rows of the list have no line with the last message. | The two lists of doubts give the station and the field, and no message. |
| The heading does not say who sees the conversation («la ven …», frame 193:15408). | No operation lists the readers of a whole conversation. |
| A citation in a message is a bordered button, in place of a plain grey tag. | The citation opens its medium (V5), so it has to look like a control. |
| «Citar un momento» is written in a darker green. | The frame's green reaches less than 4.5 to 1 on its fill ([D-1106](../decisions.md#rules-of-the-code)). |
| The roles read «anotadora o anotador», «experta o experto» and «coordinación», and the warning of V8 says «persona experta». | The frames name women, and PACHA does not know a person's gender. |
| The warning of V8 reads «de conteo» and names no other expert. | A field's name is the organisation's, so no article fits every name, and PACHA chooses no reviewer here. |
| The warning of V8 adds a sentence for the only active expert. | Frame 961:183766 lacks that case of V8 ([D-744](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The sidebar says «Conversaciones» to an annotator too. | Every role sees the whole group «Mi trabajo», a [refinement of the frame](application-frame.md#refinements-depart-from-the-figma-where-it-lacks-a-state-or-conflicts-with-a-decision). |

## What stays open

The planner may reopen each point ([D-1114](../decisions.md#how-the-coding-runs)). The following gaps need a change in the core:

- A specialist cannot write, although UC-45 names a specialist as an actor and `write_message` admits one. `list_observation_fields` does not admit a specialist, and a message gives its field's name without the identifier.
- A specialist's count of hidden messages names no field, for the same reason.
- An annotator cannot see a photo that no message cites, because `list_sequence_media` does not admit an annotator.
- No operation lists the fields of one sequence to these roles. The box offers every field of the organisation, and the core refuses a field that the sequence lacks.
- E6 is met in part. E6.1 asks PACHA to say what it found, and the refusal carries no kind, so the screen names all three kinds.
- No message says whether it is a doubt. An escalation's doubt therefore carries the tag «campo».
- `list_answered_doubts` keeps a doubt whose reply the annotator opened. On a later visit the screen asks again, although her answers are already closed.
- Two doubts on one field at one station read the same in the list, because the core sends no other name for a sequence.
- No operation lists conversations, so experts and coordinators reach one only from the review screen or its address.
- Experts and specialists cannot name a person (V1, E3), for the reason in the table above.
- The note says that her answer stays locked, as main flow 2 asks ([D-737](../decisions.md#phase-2-requirements-september-to-november-2026)). [The core does not lock an answer on a read yet](../design/annotation.md#what-a-person-reads-of-a-conversation).

The following points need no new operation and stay for later:

- A coordinator who still has to answer the sequence cannot show its conversation here, although UC-45 main.1 allows it on purpose (UC-52 V7, [D-1018](../decisions.md#phase-2-requirements-september-to-november-2026)). The core already serves that act with `open_sequence_answers`.
- «Para» offers every active person, although V9 lets a coordinator name only those who may see a restricted field. The core refuses anyone else, and the screen says why (E3).
- PACHA's notices of V1, V3 and E5 belong to the core's notices, which this screen does not raise.
