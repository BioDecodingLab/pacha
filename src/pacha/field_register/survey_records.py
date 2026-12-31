"""Turns the record of a survey into its row, as far as the record's author may change it.

Two roles change a survey: a coordinator changes any part of it, and an expert its sampling design
alone (UC-35, D-606). Both sign the same type of record, which carries the whole survey, so the
handler of this module asks whether a coordinator made the record. The other types of the Field
register need no such question, and ``pacha.field_register.records`` applies them.
"""

from typing import TYPE_CHECKING, Final

from pacha.field_register.record_versions import read_version
from pacha.field_register.records import (
    ADDED_DEPLOYMENTS,
    ENVELOPE_COLUMNS,
    REMOVED_DEPLOYMENTS,
    RowHandler,
    envelope_columns,
    refuse_newer,
)
from pacha.field_register.tables import SurveyBeyondDesignRow, SurveyRow
from pacha.shared_kernel.coordinators import CoordinatorsInForce
from pacha.shared_kernel.files import OwnRows
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ArrivalKey

if TYPE_CHECKING:
    from collections.abc import Mapping

    import peewee

SURVEY: Final = "Survey"
"""The type of a survey's record, of which an expert may change the design alone (D-606)."""

DESIGN: Final = "sampling_design"
"""The column of a survey that an expert may change."""

SURVEY_BEYOND_DESIGN: Final = "survey_beyond_design"
"""The table that names the waiting records that changed more of a survey than its design."""


class SurveyHandler:
    """Applies a survey's record as far as its author may change the survey (UC-35, D-606).

    A coordinator creates a survey and changes any part of it. An expert changes the sampling
    design alone, in a record that carries the whole survey. A changed copy of PACHA can write
    another name or period there, which the arrival check compares with nothing (CE-7, D-1114).
    The record of a person who was no coordinator at its arrival therefore changes the design and
    the columns that name the last record. It makes no survey, and her record for coordinators
    changes nothing, since it holds the area. A record that a coordinator's decision counts changes
    the whole survey if its author had been a coordinator by then (CE-7).

    A coordinator may lose the role while her record waits. Her own computer then shows a name
    that no other computer takes, so the handler notes each waiting record that changed more than
    the design, and the subscriber replays when such a record arrives (``narrows``). An expert's
    own change of a design gives the same rows waiting and arrived, so it starts no replay.
    """

    def __init__(self, own: OwnRows, coordinators: CoordinatorsInForce | None = None) -> None:
        """Keep the handler of the whole row and the reader of the roles.

        Args:
            own: The module's own file, inside whose transaction the subscriber calls handle.
            coordinators: Tells whether a coordinator made a record, or None when no reader is
                wired; every record then writes the whole row.
        """
        self._rows = RowHandler(own)
        self._coordinators = coordinators

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Apply one record of a survey.

        A record that waits changes the whole row on its author's computer (D-577), and its
        arrival judges it by the roles that counted then, so a replay gives the same row (D-1091).

        Args:
            record: The record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        if arrival is None:
            self._show_waiting(record)
            return
        noted = SurveyBeyondDesignRow.record == str(record.identifier)
        # pylint: disable-next=no-value-for-parameter  # Peewee's database_required fills it.
        SurveyBeyondDesignRow.delete().where(noted).execute()
        if self._may_change_all(record, arrival):
            self._rows.handle(record, arrival)
        elif record.verdict is not Verdict.NOT_COUNTED and record.type == SURVEY:
            _change_design(record)

    def narrows(self, record: Record, arrival: ArrivalKey) -> bool:
        """Tell whether the wait of a record changed what its author may not change.

        Args:
            record: The arrived record.
            arrival: The record's arrival key.

        Returns:
            True when its author may change the design alone, and the record changed more than the
            design here while it waited.
        """
        noted = SurveyBeyondDesignRow.record == str(record.identifier)
        return (
            not self._may_change_all(record, arrival)
            and SurveyBeyondDesignRow.select().where(noted).exists()
        )

    def _may_change_all(self, record: Record, arrival: ArrivalKey) -> bool:
        return self._coordinators is None or self._coordinators.made(record, arrival)

    def _show_waiting(self, record: Record) -> None:
        survey = str(record.body["id"])
        before = _apart_from_design(survey)
        self._rows.handle(record, None)
        linked = any(record.body.get(key) for key in (ADDED_DEPLOYMENTS, REMOVED_DEPLOYMENTS))
        if linked or _apart_from_design(survey) != before:
            # pylint: disable-next=no-value-for-parameter  # Peewee's database_required fills it.
            SurveyBeyondDesignRow.insert(
                record=str(record.identifier)
            ).on_conflict_ignore().execute()


def _apart_from_design(survey: str) -> dict[str, object] | None:
    """Give what a survey's row holds beside the design and the columns that name its record."""
    row = SurveyRow.select().where(SurveyRow.id == survey).dicts().first()
    if row is None:
        return None
    return {name: value for name, value in row.items() if name not in {DESIGN, *ENVELOPE_COLUMNS}}


def _change_design(record: Record) -> None:
    """Change the design of the survey that a record names, and no other part of it."""
    refuse_newer(record)
    body = dict(record.body)
    read = read_version(SURVEY, record.version, body)
    # pylint: disable-next=protected-access,no-member  # Peewee keeps a model's fields in _meta.
    fields: Mapping[str, peewee.Field] = SurveyRow._meta.fields  # noqa: SLF001  # Peewee keeps them there.
    last = envelope_columns(record, fields, confirmed=read.confirmed)
    SurveyRow.update(**{DESIGN: body[DESIGN]}, **last).where(
        SurveyRow.id == str(body["id"])
    ).execute()
