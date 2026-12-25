"""The subscriber of the Field register, which reacts to records (D-1056).

The records come from the other modules and from the other computers alike. The bus of the
shared kernel hands each record of a type in ``HANDLERS`` to its handler, first when the record
joins the outbox and again when it arrives (pacha.shared_kernel.bus).
"""

from collections.abc import Callable, Mapping
from functools import partial
from types import MappingProxyType
from typing import Final, Self

from pacha.field_register.bodies import NotesAnswerHandler
from pacha.field_register.reactions import REACTION_TABLES, REACTIONS
from pacha.field_register.records import (
    COORDINATOR_RECORD_TYPES,
    FOR_COORDINATORS,
    NOTES_ANSWER,
    REMOVAL_RECORD_TYPES,
    ROW_OF,
    RowHandler,
)
from pacha.field_register.survey_records import SURVEY, SURVEY_BEYOND_DESIGN, SurveyHandler
from pacha.shared_kernel.bus import EVERY_ROW, DerivedRows, HandlerFactory, Subscriber
from pacha.shared_kernel.coordinators import CoordinatorsInForce, CoordinatorsInForceView
from pacha.shared_kernel.files import Module, OwnRows
from pacha.shared_kernel.values import ArrivalKey
from pacha.shared_kernel.views import PeopleView

# The map from record type to the maker of its handler. A new reaction is one handler class,
# one line here and its rows in REBUILT (C13 of D-1066). A version that changes what a handler
# derives writes a new handler class and names it on its line here, because the module's file
# keeps the class of each type's handler and an edit inside the earlier class would go unseen.
# At the next start, the subscriber finds the changed declaration, clears the rows of REBUILT and
# replays every record (pacha.shared_kernel.bus).
# Each record type that the module writes itself, its records for coordinators included, has the
# one handler that applies it to its row (pacha.field_register.records). RowHandler serves every
# type, so a version that changes the row of one type gives that type a handler class of its own.
# The yearly answer on the register's notes changes the rows of the kept answers that it names
# (UC-51 V6.3). The records of Media and Annotation that decide a station's protection and a
# deployment's state have their reactions (pacha.field_register.reactions).
HANDLERS: Final[Mapping[str, HandlerFactory[OwnRows]]] = MappingProxyType(
    {
        **dict.fromkeys(
            [*ROW_OF, *sorted(COORDINATOR_RECORD_TYPES), *sorted(REMOVAL_RECORD_TYPES)],
            RowHandler,
        ),
        NOTES_ANSWER: NotesAnswerHandler,
        **REACTIONS,
    }
)

# The rows that the handlers derive from records, by table. A table that only the handlers
# write maps to EVERY_ROW; a table that also holds rows that no record gives maps to
# DerivedRows.where, with the column and the values that mark the derived rows. When a record
# lands before the checkpoint, or arrives not counted after this computer applied it while it
# waited, the subscriber clears these rows and replays every arrived record, and every other row
# stays (pacha.shared_kernel.bus).
_RECORD_TABLES: Final = tuple(
    # pylint: disable-next=protected-access  # Peewee keeps a model's table name in _meta.
    model._meta.table_name  # noqa: SLF001  # Peewee keeps a model's table name in _meta.
    for model in ROW_OF.values()
)
# Only the handlers write these tables, so every row of them is derived; the deployments' links
# to their surveys come with the deployments' records, the visits' links to their purposes with
# the visits' records, and the reactions' tables with the records of Media and Annotation.
REBUILT: Final[Mapping[str, DerivedRows]] = MappingProxyType(
    {
        **dict.fromkeys(_RECORD_TABLES, EVERY_ROW),
        "survey_deployments": EVERY_ROW,
        "purpose_visits": EVERY_ROW,
        SURVEY_BEYOND_DESIGN: EVERY_ROW,
        **dict.fromkeys(REACTION_TABLES, EVERY_ROW),
    }
)


class FieldRegisterSubscriber:
    """Reacts to the records that the Field register subscribes to (D-1056).

    The subscriber keeps its checkpoint, the arrival position of the last record it handled, in
    the module's own file. It catches up from the record files at every start and handles a
    record twice without effect (C52 of D-1079, D-1091). It keeps one adapter per old version of
    each record type that the module owns (D-1093).

    Attributes:
        subscriber: The shared kernel's subscriber, which the bus calls.
    """

    def __init__(self, own: OwnRows, coordinators: CoordinatorsInForce | None = None) -> None:
        """Read the checkpoint and make the handlers of ``HANDLERS`` over the module's file.

        Args:
            own: The module's own file, open for writing.
            coordinators: Tells whether the author of a survey's record was a coordinator at its
                arrival. None when no reader is wired, and then every author's record writes the
                whole survey.
        """
        surveys = partial(SurveyHandler, coordinators=coordinators)
        factories: dict[str, HandlerFactory[OwnRows]] = {
            **HANDLERS,
            SURVEY: surveys,
            SURVEY + FOR_COORDINATORS: surveys,
        }
        self.subscriber: Final = Subscriber.over(Module.FIELD_REGISTER, own, factories, REBUILT)

    @classmethod
    def reading_people(cls, people: PeopleView) -> Callable[[OwnRows], Self]:
        """Give the maker of the subscriber whose handler of surveys reads the people view.

        The start holds the people view, so it wires the reader of the coordinators here and
        makes the subscriber once the module's file is open (D-190).

        Args:
            people: The read-only view of Synchronisation and membership's people.

        Returns:
            The maker of the subscriber over the module's own file.
        """
        return partial(cls, coordinators=CoordinatorsInForceView(people))

    @property
    def checkpoint(self) -> ArrivalKey | None:
        """The arrival key of the last record handled, or None before the first record."""
        return self.subscriber.checkpoint
