"""Who reads the messages of a field in a conversation (UC-45, D-275, D-744, D-1018).

The conversation of a sequence belongs to experts, specialists and coordinators. An annotator
reads only the field she flagged, once it is Final, so her answers stay blind (D-717).

``get_conversation`` and ``get_message`` ask this rule. Other queries read by rules of their own,
so a change here does not reach them:

- the review screen of UC-16, through ``ReviewReads.messages_on``, which also hides a message
  addressed to another person;
- ``list_conversation_messages``, which calls ``readable`` itself;
- the two lists of doubts, which check the field's readers and its Final rows;
- ``get_reading_barrier`` and ``list_people_who_may_read``, which ask
  ``reading_barrier_for``.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum, auto

from pacha.annotation.distribution import readable
from pacha.annotation.domain import FieldHolders
from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.field_reading import may_answer
from pacha.shared_kernel.identifiers import ObservationFieldId, PersonId


class ConversationAccess(Enum):
    """What one person reads of the messages about one field of a sequence.

    Attributes:
        KEPT_FROM_HER: None of them, and she never learns that there are any: the field is
            restricted from her roles, or she holds none (D-955).
        HIDDEN: None of them yet.
        EVERY_MESSAGE: All of them.
        ONCE_REPLIED: All of them once somebody has replied, which is the annotator's case
            (UC-45 V3, E5).
    """

    KEPT_FROM_HER = auto()
    HIDDEN = auto()
    EVERY_MESSAGE = auto()
    ONCE_REPLIED = auto()


@dataclass(frozen=True, slots=True)
class ConversationReader:
    """One person who opens a conversation.

    Attributes:
        person: The person.
        roles: The roles she holds in force now; empty while she is inactive.
    """

    person: PersonId
    roles: frozenset[Role]

    @property
    def is_coordinator(self) -> bool:
        """Tell whether she coordinates, which lets her read every conversation (D-934)."""
        return Role.COORDINATOR in self.roles

    @property
    def is_member_of_the_conversation(self) -> bool:
        """Tell whether she is an expert, a specialist or a coordinator (D-275)."""
        return not self.roles.isdisjoint((Role.COORDINATOR, Role.EXPERT, Role.SPECIALIST))


@dataclass(frozen=True, slots=True)
class MeetingRowStanding:
    """What the coordinator's rule reads of the row where a field's messages meet.

    A field answered per animal has one row for each animal, and the meeting row speaks for all
    of them (D-744).

    Attributes:
        final: The meeting row is Final.
        shown_by_her: The reader showed the meeting row's answers or messages on purpose.
        still_to_answer: The reader holds a batch with a field of the sequence still waiting for
            her.
    """

    final: bool
    shown_by_her: bool
    still_to_answer: bool


def access_to(
    reader: ConversationReader, holders: FieldHolders, meeting_row: MeetingRowStanding
) -> ConversationAccess:
    """Say what a person reads of the messages about one field of a sequence.

    A field kept from her roles hides its messages (D-955). A coordinator reads the field by the
    row where its messages meet, as she reads answers: a coordinator who is also an expert reads
    a field that is not Final only after she showed it (D-744, D-1018). ``open_field_messages``
    acts on that same row, so PACHA never counts a message that she cannot show. An expert or a
    specialist reads a field only after she answered it (D-275, D-934). A specialist must also be
    named on it or have answered it as review work (D-270, D-504). An annotator reads only the
    field she flagged, once every row she flagged is Final (D-717).

    Args:
        reader: The person and her roles.
        holders: Who may read the observation field and who answered or holds it, over every row
            of the field in the sequence.
        meeting_row: The standing of the row where the field's messages meet.

    Returns:
        What she reads of those messages.
    """
    if not reader.roles or not may_answer(holders.readers, reader.roles):
        return ConversationAccess.KEPT_FROM_HER
    if reader.is_coordinator:
        may_read = readable(
            own=False,
            final=meeting_row.final,
            shown_by_her=meeting_row.shown_by_her,
            is_expert=Role.EXPERT in reader.roles,
            still_to_answer=meeting_row.still_to_answer,
        )
        return ConversationAccess.EVERY_MESSAGE if may_read else ConversationAccess.HIDDEN
    if reader.person in holders.answerers and _answered_as_a_reader(reader, holders):
        return ConversationAccess.EVERY_MESSAGE
    if Role.ANNOTATOR in reader.roles and reader.person in holders.final_flaggers:
        return ConversationAccess.ONCE_REPLIED
    return ConversationAccess.HIDDEN


def _answered_as_a_reader(reader: ConversationReader, holders: FieldHolders) -> bool:
    # An answer of a review batch or of an escalation locks as it is saved (D-737), so a locked
    # answer shows that a specialist was asked about the field, even after her hold closed.
    if Role.EXPERT in reader.roles:
        return True
    if Role.SPECIALIST not in reader.roles:
        return False
    person = reader.person
    held = any(holder == person for holder, _ in holders.review_holds)
    return held or person in holders.escalated_to or person in holders.locked_by


@dataclass(frozen=True, slots=True)
class Readability:
    """What one person reads of the messages of one sequence.

    Attributes:
        by_field: What she reads of each observation field of the sequence.
        replied: The observation fields that hold a reply, which is a counted message that is no
            flag's doubt and no escalation's.
    """

    by_field: Mapping[ObservationFieldId, ConversationAccess]
    replied: frozenset[ObservationFieldId]

    def shows(self, field: ObservationFieldId) -> bool:
        """Tell whether she reads the messages about a field.

        Args:
            field: The observation field.

        Returns:
            True when she reads them; a field that the file lacks stays hidden.
        """
        access = self.by_field.get(field, ConversationAccess.HIDDEN)
        if access is ConversationAccess.ONCE_REPLIED:
            return field in self.replied
        return access is ConversationAccess.EVERY_MESSAGE

    @property
    def hidden_fields(self) -> list[ObservationFieldId]:
        """The fields that she does not read yet and that are not kept from her.

        The conversation says how many messages each of them holds, 0 included (UC-45 V8.1). A
        field restricted from her roles is left out, since even the count would tell that it
        exists (D-955).
        """
        hidden = (
            field
            for field, access in self.by_field.items()
            if access is not ConversationAccess.KEPT_FROM_HER and not self.shows(field)
        )
        return sorted(hidden, key=str)

    @property
    def reads_some_field(self) -> bool:
        """Tell whether she reads any field of the sequence, with or without a message."""
        some = (ConversationAccess.EVERY_MESSAGE, ConversationAccess.ONCE_REPLIED)
        return any(each in some for each in self.by_field.values())
