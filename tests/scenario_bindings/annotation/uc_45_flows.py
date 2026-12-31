"""The flows of UC-45 that read a conversation: main, V2, V3, V4, V6, V8, E1, E3, E5 and E6.

Every message goes through write_message, and every answer of the screen through a query, so the
rows come from the records (D-1056). The scene seeds what another use case writes: the flag of an
annotator, the state that the consensus rule gives a field and the lock that review work leaves.
"""

import datetime as dt
import re
import uuid
from collections.abc import Callable
from contextlib import ExitStack
from dataclasses import dataclass, field
from functools import partial
from typing import Final

import pytest

from pacha.annotation.errors import (
    AddresseeCannotRead,
    ConversationNotReadable,
    MessageCarriesPrivateData,
)
from pacha.annotation.rule_effect import NO_EFFECT
from pacha.local_api.core import folder_rule_of
from pacha.shared_kernel.dtos import Answer, ConversationView, LateAct, MessageDraft, MessageView
from pacha.shared_kernel.enumerations import (
    AnswerKind,
    FieldReaders,
    FolderKind,
    NotCountedReason,
    NoticeKind,
    NotReadableBecause,
    ReviewReason,
    Role,
)
from pacha.shared_kernel.files import Module, to_column
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    FieldValueId,
    MessageId,
    ObservationFieldId,
    PersonId,
)
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.services import RecordOutbox
from pacha.shared_kernel.views import FieldView, OwnerFile, RefusedActView
from pacha.synchronisation.exchange_sources import ORGANISATION_FOLDERS
from pacha.synchronisation.restricted_fields import AnswerFolderRule
from tests.acceptance.steps.scenario import Step
from tests.support.annotation import wording_of
from tests.support.calibration_contract import CalibrationScene
from tests.support.consensus import land_waiting
from tests.support.consult_scene import DEPLOYMENT
from tests.support.conversation import ConversationScene
from tests.support.late_desk import LateDesk
from tests.support.people_beside import PeopleBeside
from tests.support.scenario_worlds import ShellBeside
from tests.support.take import COORDINATOR

_STATION = "RIO03"
# An invented spot, far from any station, for the message that carries coordinates (UC-45 E6).
_SPOT = "-0.18070, -78.46780"
_NAMES_A_STATION = "Maybe the same animal as at station RIO16."
_LOCALITY = "Loma Verde"
_LATE_TEXT: Final = "I count two guans"


@dataclass
class ConversationFlows:  # pylint: disable=too-many-instance-attributes  # What the steps showed.
    """One conversation, the people of the flow and what its last steps showed.

    Attributes:
        scene: The sequence, its first field and the people who talk about it.
        people: The people that the flow names, by their first names.
        fields: The observation fields of the sequence, by the names that the scenario gives.
        beside: Closes the coordinator's computer and the shell that a flow opened beside.
        desk: Celia's computer with the list of late acts, once a message arrives too late.
        shell: The shell that tells people of the acts refused at their arrival.
        offline: The record of a message written without a connection.
    """

    scene: ConversationScene
    people: dict[str, PersonId] = field(default_factory=dict)
    fields: dict[str, ObservationFieldId] = field(default_factory=dict)
    view: ConversationView | None = None
    refusal: AddresseeCannotRead | None = None
    opened_at: dt.datetime | None = None
    before: tuple[object, ...] = ()
    celias_message: MessageId | None = None
    later_message: MessageId | None = None
    refusal_words: str = ""
    beside: ExitStack = field(default_factory=ExitStack)
    desk: LateDesk | None = None
    shell: ShellBeside | None = None
    offline: Record | None = None

    def given(self, step: Step) -> None:
        """Arrange the people, the fields and the messages that the step names."""
        self._act(step, self._givens())

    def when(self, step: Step) -> None:
        """Act as the step says, through the service."""
        self._act(step, self._whens())

    def then(self, step: Step) -> bool:
        """Tell whether the step's claim holds, reading through the queries."""
        for pattern, claim in self._thens():
            if re.search(pattern, step.text) is not None:
                return claim(step)
        message = f"the binding of UC-45 has no Then for «{step.text}»"
        raise AssertionError(message)

    def _act(self, step: Step, table: list[tuple[str, Callable[[Step], object]]]) -> None:
        for pattern, act in table:
            if re.search(pattern, step.text) is not None:
                act(step)
                return
        message = f"the binding of UC-45 has no act for «{step.text}»"
        raise AssertionError(message)

    # The people, the fields and the messages.

    def _person(self, name: str, *roles: Role) -> PersonId:
        """Give the person of that name, with her roles, and make her on her first mention."""
        if name not in self.people:
            person = self.scene.scene.person(name, *roles)
            self.scene.world.people.names[person] = name
            self.people[name] = person
        return self.people[name]

    def _celia(self) -> PersonId:
        return self._person("Celia", Role.COORDINATOR)

    def _field(self, name: str) -> ObservationFieldId:
        """Give the field of that name; the first name takes the field that the scene holds."""
        if name not in self.fields:
            made = self.scene.field if not self.fields else self.scene.add_field()
            with self.scene.world.own.transaction() as connection:
                connection.execute(
                    "UPDATE observation_field SET name = ? WHERE id = ?",
                    (to_column(wording_of(name)), str(made)),
                )
            self.fields[name] = made
        return self.fields[name]

    def _row(self, name: str) -> FieldOfASequenceId:
        found = self.scene.world.rows(
            "SELECT id FROM field_of_a_sequence WHERE sequence = ? AND field = ?",
            str(self.scene.sequence),
            str(self._field(name)),
        )
        return FieldOfASequenceId(uuid.UUID(str(found[0][0])))

    def _make_final(self, name: str) -> None:
        self.scene.scene.finalise(self.scene.sequence, self._field(name))
        # The consensus rule names the kind of every Final value, which a calibration reads.
        with self.scene.world.own.transaction() as connection:
            connection.execute(
                "UPDATE field_of_a_sequence SET final_kind = ? WHERE state = 'Final'",
                (AnswerKind.VALUE.value,),
            )

    def _write(
        self,
        author: PersonId,
        about: str,
        text: str,
        *,
        addressed_to: PersonId | None = None,
        reply_to: MessageId | None = None,
    ) -> MessageId:
        """Write a message a minute after the last one, so that the order is plain."""
        self.scene.world.clock.advance(dt.timedelta(minutes=1))
        draft = MessageDraft(
            sequence=self.scene.sequence,
            field=self._field(about),
            text=text,
            addressed_to=addressed_to,
            reply_to=reply_to,
            reference=None,
        )
        return self.scene.write(author, draft)

    def _open(self, person: PersonId) -> ConversationView:
        self.view = self.scene.world.service.get_conversation(person, self.scene.sequence)
        return self.view

    def _unchanging(self) -> tuple[object, ...]:
        """Read every answer and every state, which no message may change."""
        world = self.scene.world
        return (
            tuple(world.rows("SELECT * FROM answer ORDER BY id")),
            tuple(world.rows("SELECT id, state FROM field_of_a_sequence ORDER BY id")),
        )

    def _refused(self, read: Callable[[], object]) -> bool:
        try:
            read()
        except ConversationNotReadable:
            return True
        return False

    # Given.

    def _givens(self) -> list[tuple[str, Callable[[Step], object]]]:
        return [
            (r"^Celia, a coordinator who holds no expert role", lambda _: self._celia()),
            (r"was taken at station RIO03", lambda _: self._place()),
            (r"holds messages about the species and about the count$", self._both_fields),
            (r"has answered the species of RIO03_R1-0412 but not", self._irene_answered),
            (r"^Alba Ferrer, an annotator, flagged a doubt on the species", self._alba_flags),
            (r"^Celia, a coordinator, wrote about the species", self._celia_wrote),
            (r"wrote a message about the behaviour", self._behaviour_message),
            (r"holds a message about the count, a field already Final", self._count_message),
            (r"^PACHA offers short replies", lambda _: self._field("species")),
            (r"^Irene holds the coordinator and the expert roles$", self._irene_both),
            (r"species of sequence RIO04_R2-0087 is Final and its count", self._final_and_open),
            (r"^the count holds three messages$", self._three_messages),
            (r"^no expert has escalated the species", self._sara),
            (r"^no coordinator has named Sara", lambda _: None),
            (r"has answered the species of RIO03_R1-0412$", self._irene_answered),
            (r"^Hugo, an annotator, flagged a doubt on the sex", self._hugo_flags),
            (r"flagged the count of sequence RIO04_R2-0087", self._alba_flags_the_count),
            (r"^Celia, a coordinator, begins a message", self._celia_begins),
            (r"^Nuria, an expert, has answered no field", self._nuria_answered_nothing),
            (r"^Irene, an expert, once saw a bear", self._irene_knows_the_spot),
            (r"^the coordinators marked \"Collar\" restricted", self._restrict_the_collar),
            (r"^Irene, an expert, has answered \"Collar\"", self._irene_answered_the_collar),
            (r"about the count$", lambda _: (self._celia(), self._field("count"))),
        ]

    def _place(self) -> None:
        consult = self.scene.world.consult
        self.scene.world.reads.stations[DEPLOYMENT] = _STATION
        place = consult.place_of(DEPLOYMENT)
        consult.places[DEPLOYMENT] = place.model_copy(update={"locality_name": _LOCALITY})

    def _both_fields(self, step: Step) -> None:
        del step
        self._write(self._celia(), "species", "a peccary, I think")
        self._write(self._person("Nuria", Role.EXPERT), "count", "two or three?")

    def _irene_answered(self, step: Step) -> None:
        del step
        irene = self._person("Irene", Role.EXPERT)
        self.scene.answer(irene, self._field("species"))
        # Review work gives the earlier answers to see, which locks her answer (D-737).
        with self.scene.world.own.transaction() as connection:
            connection.execute("UPDATE answer SET locked = 1")

    def _alba_flags(self, step: Step) -> None:
        del step
        alba = self._person("Alba Ferrer", Role.ANNOTATOR)
        self.scene.flag(alba, field=self._field("species"))

    def _celia_wrote(self, step: Step) -> None:
        self.celias_message = self._write(self._celia(), "species", step.quoted[0])

    def _behaviour_message(self, step: Step) -> None:
        del step
        self._write(self._person("Irene", Role.EXPERT), "behaviour", "it looks around")

    def _count_message(self, step: Step) -> None:
        del step
        self._write(self._celia(), "count", "one animal only")
        self._make_final("count")

    def _irene_both(self, step: Step) -> None:
        del step
        self._person("Irene", Role.COORDINATOR, Role.EXPERT)

    def _final_and_open(self, step: Step) -> None:
        del step
        self._write(self._celia(), "species", "a tapir by its trunk")
        self._field("count")
        self._make_final("species")

    def _three_messages(self, step: Step) -> None:
        del step
        for text in ("two or three?", "I see two", "a third behind the trunk"):
            self._write(self._person("Nuria", Role.EXPERT), "count", text)

    def _sara(self, step: Step) -> None:
        del step
        self._field("species")
        self._person("Sara", Role.SPECIALIST)

    def _hugo_flags(self, step: Step) -> None:
        del step
        self.scene.flag(self._person("Hugo", Role.ANNOTATOR), field=self._field("sex"))

    # When.

    def _whens(self) -> list[tuple[str, Callable[[Step], object]]]:
        return [
            (r"^Celia opens the conversation", lambda _: self._open(self._celia())),
            (r"^Celia writes about the species", self._celia_writes),
            (r"^Irene opens the same conversation$", lambda _: self._open(self.people["Irene"])),
            (r"^Irene replies to Celia's message$", self._irene_replies),
            (r"^the species becomes Final", lambda _: self._make_final("species")),
            (r"^Alba opens the conversation$", self._alba_opens),
            (r"^a calibration later reopens the species$", self._calibrate),
            (r"picks \"I need to see the clip\"", self._pick_ready_reply),
            (r"^Irene opens the conversation", lambda _: self._open(self.people["Irene"])),
            # The choice and its warning are the screen's; the confirmation is the operation.
            (r"^Irene chooses to show the messages about the count$", lambda _: None),
            (r"^Irene confirms$", self._irene_confirms),
            (r"^Celia, a coordinator, names Sara", self._name_sara),
            (r"^Celia names Irene instead$", self._name_irene),
            (r"answers the sex as female without writing", self._irene_answers_the_sex),
            (r"^the sex becomes Final$", lambda _: self._make_final("sex")),
            (r"^Irene later writes a message about the sex$", self._irene_writes_the_sex),
            (r"^Celia, a coordinator, opens the conversation", self._celia_opens),
            (r"^Celia writes the first reply", self._celia_replies_first),
            # A draft lives in the window until she sends it, so discarding it calls no operation.
            (r"discards the message$", lambda _: None),
            (r"^Nuria opens the conversation", self._nuria_opens),
            (r"^Irene starts a message .* with the coordinates", self._irene_sends_the_spot),
            (r"^Irene names station RIO16 instead$", self._irene_names_the_station),
            (r"^Celia, a coordinator, writes about \"Collar\"", self._celia_writes_of_the_collar),
            (r"^Celia tries to name Iker", self._name_iker),
            (r"^the connection drops while Celia writes", self._celia_writes_offline),
            (r"^the connection returns$", self._celias_message_arrives),
            (r"^Irene, an expert, writes offline at 09:50", self._irene_writes_offline),
            (r"^Celia removes Irene's expert role at 10:00$", self._celia_removes_the_role),
            (r"^Irene's message arrives at 10:20$", self._irenes_message_arrives),
            (r"^Celia counts the message from that list$", self._celia_counts_the_message),
        ]

    # The message on a restricted field (V9).

    def _restrict_the_collar(self, step: Step) -> None:
        del step
        readers = FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS
        self.fields["Collar"] = self.scene.add_field(readers)

    def _irene_answered_the_collar(self, step: Step) -> None:
        del step
        self.scene.answer(self._person("Irene", Role.EXPERT), self.fields["Collar"])

    def _celia_writes_of_the_collar(self, step: Step) -> None:
        self.celias_message = self._write(self._celia(), "Collar", step.quoted[-1])

    def _name_iker(self, step: Step) -> None:
        del step
        iker = self._person("Iker", Role.ANNOTATOR)
        with pytest.raises(AddresseeCannotRead) as refused:
            self._write(self._celia(), "Collar", "can you look?", addressed_to=iker)
        self.refusal = refused.value

    def _only_in_the_third_folder(self, step: Step) -> bool:
        """File the message through the real rule and outbox, and read what each folder takes."""
        del step
        world = self.scene.world
        fields = FieldView(OwnerFile.of(world.folder, Module.ANNOTATION))
        rule = AnswerFolderRule(ORGANISATION_FOLDERS, fields, folder_rule_of(ORGANISATION_FOLDERS))
        message = world.outbox.appended[-1][0]
        with RecordOutbox(world.folder / "filed.sqlite", rule) as outbox:
            outbox.append(message)
            held = {
                kind: outbox.records_for(folder) for kind, folder in ORGANISATION_FOLDERS.items()
            }
        return held == {
            FolderKind.SHARED_FOLDER: [],
            FolderKind.COORDINATORS_FOLDER: [],
            FolderKind.THIRD_FOLDER: [message],
        }

    def _iker_reads_nothing(self, step: Step) -> bool:
        del step
        readers = self.scene.world.service.list_people_who_may_read(
            self._celia(), self.scene.sequence, self.fields["Collar"]
        )
        return self.refusal is not None and "Iker" not in readers and "Irene" in readers

    def _collar_shown(self, step: Step) -> bool:
        del step
        assert self.view is not None
        return [each.text for each in self.view.messages] == ["the collar in photo 2 reads 17"]

    # The message that arrives after its author lost her role (E2).

    def _celia_writes_offline(self, step: Step) -> None:
        self.celias_message = self._write(self._celia(), "count", step.quoted[0])

    def _celias_message_arrives(self, step: Step) -> None:
        del step
        world = self.scene.world
        self.desk = self.beside.enter_context(LateDesk.beside(world))
        message = world.outbox.appended[-1][0]
        self.desk.synchronise(lambda: world.arrive(message))

    def _last_waits(self) -> bool:
        return self._last_of(self._celia()).waiting_to_be_sent

    def _irene_writes_offline(self, step: Step) -> None:
        del step
        world = self.scene.world
        irene = self._office().admit("Irene", Role.EXPERT)
        self.people["Irene"] = irene
        self.scene.answer(irene, self._field("count"))
        draft = self.scene.draft().model_copy(update={"text": _LATE_TEXT})
        with world.outbox.held() as held:
            world.service.write_message(irene, draft)
        (self.offline,) = list(held)

    def _office(self) -> PeopleBeside:
        """Give the people of Celia's computer, where the coordinators grant and remove roles."""
        assert self.desk is not None
        return PeopleBeside.over(self.desk.computer, self.scene.world, self.desk.coordinator)

    def _celia_removes_the_role(self, step: Step) -> None:
        del step
        self._office().change(self.people["Irene"], roles_to_remove=frozenset({Role.EXPERT}))

    def _irenes_message_arrives(self, step: Step) -> None:
        del step
        world, desk, offline = self.scene.world, self.desk, self.offline
        assert offline is not None
        assert desk is not None
        irene = desk.computer.service.get_person(desk.coordinator, self.people["Irene"])
        kept = RefusedActView(OwnerFile.of(desk.computer.folder, Module.SYNCHRONISATION))
        self.shell = self.beside.enter_context(
            ShellBeside.beside(world, world.folder / "shell", kept=kept)
        )
        self.shell.audience.coordinator_set = frozenset({self._celia()})
        # The arrival check refuses a message of a person whose role the coordinator removed.
        desk.synchronise(lambda: desk.arrive(offline, refused=not irene.roles))

    def _celia_counts_the_message(self, step: Step) -> None:
        del step
        assert self.desk is not None
        ((act,),) = [group.acts for group in self.desk.listed()]
        # PACHA shows her the effect before she decides, and a message casts no vote (CE-7).
        effect = self.scene.world.service.get_late_acts_effect(self._celia(), {act.record})
        assert effect == NO_EFFECT
        self.desk.arrive(self.desk.decide(act.record))

    def _texts(self) -> list[str | None]:
        return [each.text for each in self._open(self._celia()).messages]

    def _kept_out(self, step: Step) -> bool:
        del step
        assert self.offline is not None
        kept = self.scene.world.rows(
            "SELECT text FROM message WHERE id = ?", str(self.offline.identifier)
        )
        return kept == [(_LATE_TEXT,)] and _LATE_TEXT not in self._texts()

    def _told_and_listed(self, step: Step) -> bool:
        del step
        assert self.desk is not None
        assert self.shell is not None
        assert self.offline is not None
        told = [each.kind for each in self.shell.notices_of(self.people["Irene"])]
        (group,) = self.desk.listed()
        (act,) = group.acts
        assert (group.author_name, group.batch) == ("Irene", None)
        assert (group.reason, group.left) == (NotCountedReason.ROLE_OR_ACCESS_ENDED, False)
        return NoticeKind.RECORD_NOT_COUNTED in told and act == LateAct(
            record=self.offline.identifier,
            record_type="Message",
            sequence=self.scene.sequence,
            field=self._field("count"),
            arrived_at=act.arrived_at,
        )

    def _joined(self, step: Step) -> bool:
        del step
        assert self.desk is not None
        return self._texts().count(_LATE_TEXT) == 1 and self.desk.listed() == []

    def _alba_flags_the_count(self, step: Step) -> None:
        del step
        self._field("count")
        self.scene.flag(self._person("Alba", Role.ANNOTATOR), doubt="two or three guans?")

    def _celia_begins(self, step: Step) -> None:
        del step
        self._write(self._person("Nuria", Role.EXPERT), "species", "a bear, or a tapir?")
        self.before = (self._records(), self._open(self._celia()))

    def _nuria_answered_nothing(self, step: Step) -> None:
        del step
        self._write(self._celia(), "species", "a peccary, I think")
        self._person("Nuria", Role.EXPERT)
        self.before = (self._records(),)

    def _irene_knows_the_spot(self, step: Step) -> None:
        del step
        irene = self._person("Irene", Role.EXPERT)
        self.scene.answer(irene, self._field("species"))

    def _celia_opens(self, step: Step) -> None:
        del step
        self._open(self._celia())

    def _celia_replies_first(self, step: Step) -> None:
        del step
        self.celias_message = self._write(
            self._celia(),
            "count",
            "I see two guans in photo 2",
            reply_to=self.scene.last_message(),
        )

    def _nuria_opens(self, step: Step) -> None:
        del step
        try:
            self._open(self.people["Nuria"])
        except ConversationNotReadable as error:
            self.refusal_words = str(error)

    def _irene_sends_the_spot(self, step: Step) -> None:
        del step
        self.before = (self._records(),)
        try:
            self._write(self.people["Irene"], "species", f"The bear I saw at {_SPOT}.")
        except MessageCarriesPrivateData as error:
            self.refusal_words = str(error)

    def _irene_names_the_station(self, step: Step) -> None:
        del step
        self._write(self.people["Irene"], "species", _NAMES_A_STATION)

    def _records(self) -> int:
        return sum(len(act) for act in self.scene.world.outbox.appended)

    def _celia_writes(self, step: Step) -> None:
        self.before = self._unchanging()
        self.celias_message = self._write(self._celia(), "species", step.quoted[0])

    def _irene_replies(self, step: Step) -> None:
        del step
        self._write(
            self.people["Irene"], "species", "agreed, a tapir", reply_to=self.celias_message
        )

    def _alba_opens(self, step: Step) -> None:
        del step
        alba = self.people["Alba Ferrer"]
        self._open(alba)
        self.opened_at = self.scene.world.clock.now()
        self.scene.world.service.open_reply(alba, self.scene.sequence)

    def _calibrate(self, step: Step) -> None:
        """Accept a calibration, after which the rule computes every field's state again.

        The species was made Final by hand with no vote that counts, so the new computation
        leaves it Open again.
        """
        del step
        world = self.scene.world
        calibration = CalibrationScene.found(world)
        # The conversation's fields must belong to the organisation whose rule computes again.
        with world.own.transaction() as connection:
            connection.execute(
                "UPDATE observation_field SET organisation = ?", (str(world.people.organisation),)
            )
        preview = calibration.preview()
        world.service.accept_calibration(calibration.rules.coordinator, preview)
        calibration.land_written()
        self.later_message = self._write(self._celia(), "species", "I still say a tapir")

    def _pick_ready_reply(self, step: Step) -> None:
        picked, added = step.quoted
        assert picked == "I need to see the clip", picked
        offered = self.scene.world.service.list_ready_replies(self._celia())
        # The screen's words are Spanish (the writing directive's rule for screen texts).
        [reply] = [each.text for each in offered if each.text == "Necesito ver el video"]
        self._write(self._celia(), "species", f"{reply} {added}")

    def _irene_confirms(self, step: Step) -> None:
        del step
        self.before = self._unchanging()
        self.scene.world.service.open_field_messages(
            self.people["Irene"], self.scene.sequence, self._field("count")
        )

    def _name_sara(self, step: Step) -> None:
        del step
        try:
            self._write(self._celia(), "species", "can you look?", addressed_to=self.people["Sara"])
        except AddresseeCannotRead as refused:
            self.refusal = refused

    def _name_irene(self, step: Step) -> None:
        del step
        self._write(self._celia(), "species", "can you look?", addressed_to=self.people["Irene"])

    def _irene_answers_the_sex(self, step: Step) -> None:
        del step
        irene = self._person("Irene", Role.EXPERT)
        female = FieldValueId(uuid.uuid4())
        world = self.scene.world
        with world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO field_value (id, name, definition, shown_first, camtrap_term,"
                " added_at, retired, field, position) VALUES (?, ?, NULL, 0, 'female', ?, 0, ?, 0)",
                (
                    str(female),
                    to_column(wording_of("female")),
                    to_column(world.clock.now()),
                    str(self._field("sex")),
                ),
            )
        # A review batch is how a flag's doubt reaches an expert (UC-16).
        world.people.give(COORDINATOR, Role.COORDINATOR)
        offer = self.scene.scene.review_batch_over(
            ((self.scene.sequence, self._field("sex")),), ReviewReason.FLAG
        )
        world.service.take_batch(irene, offer.batch)
        land_waiting(world)
        answer = Answer(
            kind=AnswerKind.VALUE,
            value=str(female),
            rank=None,
            count=None,
            comment=None,
            tracks=(),
        )
        world.service.record_answer(irene, self._row("sex"), answer)

    def _irene_writes_the_sex(self, step: Step) -> None:
        del step
        self._write(self.people["Irene"], "sex", "female, by the neck")

    # Then.

    def _thens(self) -> list[tuple[str, Callable[[Step], bool]]]:
        return [
            (r"^PACHA keeps the message in the third folder", self._only_in_the_third_folder),
            (r"^PACHA shows Irene the message about \"Collar\"$", self._collar_shown),
            (r"^PACHA says that Iker cannot read it$", self._iker_reads_nothing),
            (r"^PACHA shows the message \"por enviar\"$", lambda _: self._last_waits()),
            (r"^the message goes out, and PACHA checks", lambda _: not self._last_waits()),
            (r"marked not counted with its reason and out of", self._kept_out),
            (r"^PACHA tells Irene and lists the message", self._told_and_listed),
            (r"^the message joins the conversation$", self._joined),
            (r"^PACHA shows the messages about every field", self._every_field),
            (r"^PACHA shows the sequence as RIO03", self._heading),
            (r"^PACHA shows the message saved, signed by Celia and dated$", self._saved),
            (r"reaches the other computers", self._waits_for_the_next_synchronisation),
            (r"^no answer changes", lambda _: self._unchanging() == self.before),
            (r"^PACHA shows Irene Celia's message", self._irene_reads_the_species),
            (r"^PACHA hides the messages about the count$", self._count_is_hidden),
            (r"^PACHA keeps Irene's answer on the species locked$", self._locked),
            (r"^the reply takes the species as its field$", self._reply_is_about_the_species),
            (r"^PACHA tells Alba that her doubt was answered", self._alba_is_told),
            (r"^PACHA shows her, read-only, Celia's message", self._alba_reads_celia),
            (r"^PACHA records when Alba opened it", self._opening_is_kept),
            (r"behaviour and about the count stay hidden", self._only_the_species),
            (r"^Alba's answers stay closed$", self._stay_closed),
            (r"^Celia's message and every new message", self._hidden_from_alba),
            (r"^PACHA tells Alba again$", self._alba_is_told),
            (r"^PACHA shows the message \"I need to see the clip", self._ready_reply_saved),
            (r"^PACHA shows the messages about the species and hides", self._species_only),
            (r"^PACHA says that the count holds three messages$", self._three_are_counted),
            (r"^PACHA warns her that the count then leaves", self._three_are_counted),
            (r"^PACHA shows the three messages$", self._three_are_shown),
            (r"^PACHA takes the count out of her review work", self._count_is_shown_to_irene),
            (r"^the answers on the count, its state", self._nothing_else_changed),
            (r"^PACHA says that Sara cannot read the message$", self._sara_cannot_read),
            (r"^PACHA adds that an expert may escalate", self._sara_cannot_read),
            (r"^PACHA accepts Irene", self._irene_is_named),
            (r"^PACHA tells Hugo that the sex is Final", self._hugo_has_no_reply),
            (r"^PACHA shows no message and records nothing$", self._hugo_reads_nothing),
            (r"^Hugo's answers on the sequence stay open$", self._hugo_stays_open),
            (r"^PACHA tells Hugo that his doubt was answered$", self._hugo_is_told),
            (r"^PACHA shows that doubt as the conversation's first", self._doubt_comes_first),
            (r"^PACHA shows the reply saved after the doubt", self._reply_follows_the_doubt),
            (r"^PACHA records nothing$", lambda _: self._records() == self.before[0]),
            (r"^the conversation does not change$", self._conversation_is_the_same),
            (r"only after answering that field herself$", self._says_answer_first),
            (r"^PACHA shows none of its messages and opens nothing$", self._nothing_opens),
            (r"^PACHA says that it found a pair of coordinates", self._says_coordinates),
            (r"^PACHA saves nothing$", lambda _: self._records() == self.before[0]),
            (r"^PACHA saves the message$", self._station_message_is_saved),
        ]

    def _every_field(self, step: Step) -> bool:
        del step
        assert self.view is not None
        shown = self.view.messages
        return (
            [each.field for each in shown] == ["species", "count"]
            and [each.author for each in shown] == ["Celia", "Nuria"]
            and [each.author_role for each in shown] == [Role.COORDINATOR, Role.EXPERT]
            and shown[0].written_at < shown[1].written_at
        )

    def _heading(self, step: Step) -> bool:
        assert self.view is not None
        heading = self.view.sequence
        captured = self.scene.world.consult.descriptions[self.scene.sequence].captured_at
        return (
            heading.station_code,
            heading.date,
            heading.time,
            heading.locality_name,
        ) == (_STATION, captured.date(), captured.time(), step.quoted[0])

    def _last_of(self, author: PersonId) -> MessageView:
        return self.scene.world.service.get_last_message(author, self.scene.sequence)

    def _saved(self, step: Step) -> bool:
        del step
        last = self._last_of(self._celia())
        return (
            last.message == self.celias_message
            and last.author == "Celia"
            and last.written_at == self.scene.world.clock.now()
            and last.field == "species"
        )

    def _waits_for_the_next_synchronisation(self, step: Step) -> bool:
        del step
        sent = {record.identifier for batch in self.scene.world.outbox.appended for record in batch}
        return self.celias_message is not None and uuid.UUID(str(self.celias_message)) in sent

    def _irene_reads_the_species(self, step: Step) -> bool:
        del step
        assert self.view is not None
        return [(each.author, each.field) for each in self.view.messages] == [
            ("Celia", "species"),
            ("Celia", "species"),
        ]

    def _count_is_hidden(self, step: Step) -> bool:
        del step
        assert self.view is not None
        counts = [(each.field, each.messages) for each in self.view.hidden_message_counts]
        return counts == [(str(self._field("count")), 1)] and all(
            each.field != "count" for each in self.view.messages
        )

    def _locked(self, step: Step) -> bool:
        del step
        lock = self.scene.world.service.get_answer_lock(self.people["Irene"], self._row("species"))
        return lock.locked

    def _reply_is_about_the_species(self, step: Step) -> bool:
        del step
        return self._last_of(self.people["Irene"]).field == "species"

    def _alba_is_told(self, step: Step) -> bool:
        del step
        told = self.scene.world.service.list_answered_doubts(self.people["Alba Ferrer"])
        return [(each.sequence, each.field) for each in told] == [(self.scene.sequence, "species")]

    def _alba_reads_celia(self, step: Step) -> bool:
        del step
        assert self.view is not None
        return any(each.message == self.celias_message for each in self.view.messages)

    def _opening_is_kept(self, step: Step) -> bool:
        del step
        assert self.opened_at is not None
        return self._openings() == [(to_column(self.opened_at),)]

    def _openings(self) -> list[tuple[object, ...]]:
        return self.scene.world.rows(
            "SELECT DISTINCT reply_opened_at FROM answer WHERE flagged = 1 AND state = 'Current'"
        )

    def _only_the_species(self, step: Step) -> bool:
        del step
        assert self.view is not None
        fields = {each.field for each in self.view.messages}
        return fields == {"species"} and not self.view.hidden_message_counts

    def _stay_closed(self, step: Step) -> bool:
        del step
        reopened = self.scene.world.rows(
            "SELECT state FROM field_of_a_sequence WHERE id = ?", str(self._row("species"))
        )
        return reopened != [("Final",)] and self._openings() == [(to_column(self.opened_at),)]

    def _hidden_from_alba(self, step: Step) -> bool:
        del step
        service = self.scene.world.service
        alba = self.people["Alba Ferrer"]
        refusals = [self._refused(partial(service.get_conversation, alba, self.scene.sequence))]
        for message in (self.celias_message, self.later_message):
            assert message is not None, "Celia wrote both messages"
            refusals.append(self._refused(partial(service.get_message, alba, message)))
        return all(refusals)

    def _ready_reply_saved(self, step: Step) -> bool:
        last = self._last_of(self._celia())
        added = step.quoted[0].removeprefix("I need to see the clip")
        return (
            last.text == f"Necesito ver el video{added}"
            and last.author == "Celia"
            and last.written_at == self.scene.world.clock.now()
        )

    def _species_only(self, step: Step) -> bool:
        del step
        assert self.view is not None
        return [each.field for each in self.view.messages] == ["species"]

    def _three_are_counted(self, step: Step) -> bool:
        del step
        assert self.view is not None
        counts = [(each.field, each.messages) for each in self.view.hidden_message_counts]
        return counts == [(str(self._field("count")), 3)]

    def _three_are_shown(self, step: Step) -> bool:
        del step
        shown = self._open(self.people["Irene"]).messages
        return [each.field for each in shown].count("count") == 3

    def _count_is_shown_to_irene(self, step: Step) -> bool:
        del step
        # A field that a person showed is left out of her review work (D-1018), which UC-16 reads
        # from the same row.
        showed = self.scene.world.rows(
            "SELECT person FROM shown_field WHERE field_of_a_sequence = ?", str(self._row("count"))
        )
        return showed == [(str(self.people["Irene"]),)]

    def _nothing_else_changed(self, step: Step) -> bool:
        del step
        return self._unchanging() == self.before

    def _sara_cannot_read(self, step: Step) -> bool:
        del step
        barrier = self.scene.world.service.get_reading_barrier(
            self._celia(), self.people["Sara"], self.scene.sequence, self._field("species")
        )
        return (
            self.refusal is not None
            and barrier.reason is NotReadableBecause.SPECIALIST_NOT_ESCALATED_OR_NAMED
        )

    def _irene_is_named(self, step: Step) -> bool:
        del step
        last = self._last_of(self._celia())
        assert last.message is not None
        read = self.scene.world.service.get_message(self.people["Irene"], last.message)
        return read.addressed_to_me

    def _hugo_has_no_reply(self, step: Step) -> bool:
        del step
        service = self.scene.world.service
        hugo = self.people["Hugo"]
        told = service.list_unreplied_final_doubts(hugo)
        return [(each.sequence, each.field) for each in told] == [(self.scene.sequence, "sex")]

    def _hugo_reads_nothing(self, step: Step) -> bool:
        del step
        view = self.scene.world.service.get_conversation(self.people["Hugo"], self.scene.sequence)
        return view.messages == ()

    def _hugo_stays_open(self, step: Step) -> bool:
        del step
        return self._openings() == [(None,)]

    def _hugo_is_told(self, step: Step) -> bool:
        del step
        told = self.scene.world.service.list_answered_doubts(self.people["Hugo"])
        return [(each.sequence, each.field) for each in told] == [(self.scene.sequence, "sex")]

    def _doubt_comes_first(self, step: Step) -> bool:
        del step
        assert self.view is not None
        first = self.view.messages[0]
        return (
            len(self.view.messages) == 1
            and first.text == "two or three guans?"
            and first.author == "Alba"
            and first.field == "count"
        )

    def _reply_follows_the_doubt(self, step: Step) -> bool:
        del step
        reply = self.scene.world.service.get_last_message(self._celia(), self.scene.sequence)
        return (
            [message.author for message in self._open(self._celia()).messages] == ["Alba", "Celia"]
            and reply.message == self.celias_message
            and reply.text == "I see two guans in photo 2"
            and reply.written_at == self.scene.world.clock.now()
        )

    def _conversation_is_the_same(self, step: Step) -> bool:
        del step
        return self._open(self._celia()) == self.before[1]

    def _says_answer_first(self, step: Step) -> bool:
        del step
        return (
            "an expert or a specialist reads the messages about a field only after answering it"
            in self.refusal_words
        )

    def _nothing_opens(self, step: Step) -> bool:
        del step
        return self.view is None and self._records() == self.before[0]

    def _says_coordinates(self, step: Step) -> bool:
        del step
        return (
            "a pair of coordinates" in self.refusal_words
            and "every member reads a message in the shared folder" in self.refusal_words
        )

    def _station_message_is_saved(self, step: Step) -> bool:
        del step
        last = self.scene.world.service.get_last_message(self.people["Irene"], self.scene.sequence)
        return last.text == _NAMES_A_STATION
