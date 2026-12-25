"""The steps of UC-01 that read the offer, the take's result and the open assignments.

UC-01's world hands each step here first, and handles the step itself when no pattern of this
module matches it. Each Given arranges batches through the coordinator's commands and seeds what
later tasks write; each When calls the service; each Then reads a query's answer or the rows.
"""

import hashlib
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Final

import pytest

from pacha.annotation.errors import AssignmentStillOpen, NoRoomForBatchMedia
from pacha.shared_kernel.dtos import BatchOffer, OfferCounts, ReviewBatchOffer, RoomCheck
from pacha.shared_kernel.enumerations import (
    AssignmentKind,
    AssignmentState,
    BatchFilter,
    FieldReaders,
    RecommendationCriterion,
    Role,
    TakeResult,
)
from pacha.shared_kernel.errors import ContractError
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import BatchId, PersonId
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.views import AssignmentView, OwnerFile
from tests.acceptance.steps.scenario import PENDING, Step
from tests.scenario_bindings.annotation.offer_review import ReviewOfferSteps
from tests.support.annotation import PartitionWorld
from tests.support.dropped_send import send_without_connection
from tests.support.offer_scene import OfferScene
from tests.support.store_connection import StoreConnection
from tests.support.take import Offer

_CODE: Final = r"(?P<code>CAM\d{2}-\d{4}-[0-9a-f]{4})"
_GIB: Final = 1024**3
_MEDIA_WAIT: Final = (
    f"{PENDING} the media of a counted take reach the local store through Media's AssignmentMedia,"
    " which the core runs after each exchange, and this world holds Annotation alone"
    " (UC-01 main.4)"
)
_LOST_TAKE_WAIT: Final = (
    f"{PENDING} the words that tell her that her take never reached the cloud store wait for task"
    " S-VERDICT (#558), since VerdictView.get_verdict is still a skeleton (UC-01 E9.3, E9.4)"
)
_FILTERS: Final = {
    "the day batches only": BatchFilter.DAY,
    "all the batches again": BatchFilter.ALL,
}

_DIGESTED: Final = (
    "SELECT * FROM batch",
    "SELECT * FROM assignment",
    "SELECT * FROM batch_assignment",
    "SELECT * FROM answer",
    "SELECT * FROM field_of_a_sequence",
)
"""The rows that tell whether a scenario changed anything."""

Handler = Callable[[re.Match[str]], None]


@dataclass
class OfferSteps:  # pylint: disable=too-many-instance-attributes  # One scenario's state.
    """The offer's steps of one UC-01 scenario.

    Attributes:
        offers: The scene that cuts batches with their facts.
        batches: The batches by the code that the feature file gives them, shared with the world.
        person: Finds a person by name, making an annotator the first time.
        shown: The last list of annotation batches that a When asked for.
        reviews: The last list of review batches that a When asked for.
        refused: The exception that the last list or take of this module raised, or None.
        taken: The last take's record that this computer wrote, or None.
        frozen: A digest that a later Then compares with, taken where the scenario says so.
        planned: The batches that V3's Givens describe before they are cut: total, night,
            with proposals.
        counts: The last offer counts that a When asked for.
        flow: The flow of the scenario, which tells whether a take reaches the cloud store.
        asked_review: Whether the last list asked for was the list of review batches.
        review: The steps of V1, which arrange the review batches, once a step needs them.
        dropped: Nadia's connection, once a step drops it (E6).
        needs_store: Whether PACHA refused her last request or take, because the cloud store does
            not answer.
    """

    offers: OfferScene
    batches: dict[str, Offer]
    person: Callable[[str], PersonId]
    shown: list[BatchOffer] = field(default_factory=list)
    reviews: list[ReviewBatchOffer] = field(default_factory=list)
    refused: Exception | None = None
    taken: Record | None = None
    frozen: bytes = b""
    planned: list[int] = field(default_factory=list)
    counts: OfferCounts | None = None
    flow: str = ""
    asked_review: bool = False
    review: ReviewOfferSteps | None = None
    dropped: StoreConnection | None = None
    needs_store: bool = False

    @property
    def _world(self) -> PartitionWorld:
        return self.offers.scene.world

    # --- Given

    def given(self, step: Step) -> bool:
        """Arrange a Given step that belongs to the offer.

        Args:
            step: The step.

        Returns:
            True when this module arranged it; False leaves it to the world.
        """
        if step.flow == "V1":
            if self.review is None:
                self.review = ReviewOfferSteps(self.offers, self.batches)
            return self.review.given(step)
        table: list[tuple[str, Handler]] = [
            (r"Nadia holds the annotator role and has no unfinished assignment", self._nadia),
            (
                (
                    r"Nadia has answered more than 30 sequences (?P<kind>with|without) proposals"
                    r" at a median of (?P<seconds>\d+) seconds"
                ),
                self._timed,
            ),
            (r"too few of Nadia's answers lie on Final fields .*", self._few_on_final_fields),
            (
                (
                    rf"batch {_CODE} has (?P<count>\d+) sequences left for Nadia,"
                    r" (?P<which>none|all) with proposals"
                ),
                self._sized_batch,
            ),
            (r"both batches have the same priority", self._same_priority),
            (
                rf"batch {_CODE} is held by three other annotators who answered it in full",
                self._full,
            ),
            (rf"the one open field of {_CODE} is a species .*", _nothing),
            (
                r"that field went to the experts with the reason «Especie sensible» .*",
                self._sensitive,
            ),
            (
                rf"the only fields left for Nadia in batch {_CODE} are restricted .*",
                self._restricted,
            ),
            (rf"batch {_CODE} is held by Wilma, Kurt and Iker, .*", self._three_holders),
            (rf"Wilma, Kurt and Iker all answered «Venado» on one field of {_CODE}", self._venado),
            (rf"Bruno, an annotator, completed his assignment on batch {_CODE} .*", self._bruno),
            (r"the 50 sequences Bruno answered .* are not complete, .*", _nothing),
            (r"PACHA offers Nadia batches she can take", self._some_batch),
            (r"PACHA offers Nadia (?P<count>\d+) batches", self._plan),
            (
                r"(?P<day>\d+) of them are day batches and (?P<night>\d+) are night batches",
                self._plan,
            ),
            (r"(?P<with>\d+) of them carry proposals and (?P<without>\d+) do not", self._cut_plan),
            (rf"Nadia holds batch {_CODE}, which she has not finished", self._nadia_holds),
            (
                r"Olga holds the expert and the annotator roles and an unfinished .*",
                self._olga_holds,
            ),
            (r"every batch is complete or already answered by Nadia", self._nothing_for_nadia),
            (r"no review batch holds a doubtful field that Olga, .*", self._nothing_for_olga),
            (r"the only fields left for Nadia are restricted .*", self._restricted),
            (r"in the rainy season, Hanna is the only active expert", self._hanna),
            (
                r"the one doubtful field left for Hanna is a species she escalated .*",
                self._escalated,
            ),
            (rf"the media of batch {_CODE} need (?P<gb>[\d.]+) GB", self._media_size),
            (r"Nadia's computer has (?P<gb>[\d.]+) GB free", self._free),
            (r"Nadia's internet connection is down", self._connection_down),
            (r"Nadia's connection is back", self._connection_back),
            (rf"batch {_CODE} has (?:one|a) place left", self._one_place),
        ]
        return _dispatch(table, step)

    def _nadia(self, _: re.Match[str]) -> None:
        self.person("Nadia")

    def _timed(self, found: re.Match[str]) -> None:
        self.offers.timed(
            self.person("Nadia"),
            count=31,
            seconds=int(found["seconds"]),
            proposals=found["kind"] == "with",
        )

    def _few_on_final_fields(self, _: re.Match[str]) -> None:
        # 29 answers of each kind stay one short of the 30 that PACHA needs to compare her day
        # results with her night results (UC-01 main.2).
        nadia = self.person("Nadia")
        self.offers.judged(nadia, count=29, night=False, matched=29)
        self.offers.judged(nadia, count=29, night=True, matched=0)

    def _sized_batch(self, found: re.Match[str]) -> None:
        self.batches[found["code"]] = self.offers.batch(
            sequences=int(found["count"]), proposals=found["which"] == "all"
        )

    def _same_priority(self, _: re.Match[str]) -> None:
        # The two batches share the highest priority, so the other batches of the scene, which
        # have none, leave the first criterion at once (UC-01 main.2).
        with self._world.own.transaction() as connection:
            for offer in self.batches.values():
                connection.execute(
                    "UPDATE annotation_batch SET priority = 1 WHERE id = ?", (str(offer.batch),)
                )

    def _full(self, found: re.Match[str]) -> None:
        offer = self.batches[found["code"]] = self.offers.batch(sequences=1)
        for name in ("Lena", "Mira", "Omar"):
            holder = self.person(name)
            self.offers.take(holder, offer)
            for sequence in offer.sequences:
                self.offers.scene.seed_answer(holder, sequence, offer.fields[0])

    def _sensitive(self, _: re.Match[str]) -> None:
        offer = self.batches["CAM26-0602-4b8d"]
        self.offers.queue_as_sensitive(offer.sequences[0], offer.fields[0])

    def _restricted(self, found: re.Match[str]) -> None:
        code = found.groupdict().get("code") or "restricted"
        self.batches[code] = self.offers.batch(readers=FieldReaders.COORDINATORS_ONLY)

    def _three_holders(self, found: re.Match[str]) -> None:
        offer = self.batches[found["code"]] = self.offers.batch(sequences=30)
        # The limit stands for the rule's sum: 2.46 points of three answers against 2.94 leave a
        # place for a fourth annotator at the default 1.39 points (UC-01 main.2, D-905).
        self._world.limits.allowed[offer.batch] = 4
        for name in ("Wilma", "Kurt", "Iker"):
            self.offers.take(self.person(name), offer)

    def _venado(self, found: re.Match[str]) -> None:
        offer = self.batches[found["code"]]
        for name in ("Wilma", "Kurt", "Iker"):
            self.offers.scene.seed_answer(self.person(name), offer.sequences[0], offer.fields[0])

    def _bruno(self, found: re.Match[str]) -> None:
        offer = self.batches[found["code"]] = self.offers.batch(sequences=50)
        bruno = self.person("Bruno")
        self.offers.take(bruno, offer)
        for sequence in offer.sequences:
            self.offers.scene.seed_answer(bruno, sequence, offer.fields[0])
        # Ending a batch is a command of UC-02 that no merged task builds, so its row is seeded.
        with self._world.own.transaction() as connection:
            connection.execute(
                "UPDATE assignment SET state = 'Complete' WHERE holder = ?", (str(bruno),)
            )

    def _some_batch(self, _: re.Match[str]) -> None:
        self.batches["some"] = self.offers.batch()
        self.frozen = self.snapshot()

    def _plan(self, found: re.Match[str]) -> None:
        self.person("Nadia")
        self.planned.extend(int(value) for value in found.groupdict().values())

    def _cut_plan(self, found: re.Match[str]) -> None:
        total, _, night = self.planned
        with_proposals = int(found["with"])
        for number in range(total):
            self.batches[f"V3-{number}"] = self.offers.batch(
                night=number < night, proposals=number < with_proposals
            )
        self.frozen = self.snapshot()

    def _nadia_holds(self, found: re.Match[str]) -> None:
        offer = self.batches[found["code"]] = self.offers.batch()
        self.offers.take(self.person("Nadia"), offer)

    def _olga_holds(self, _: re.Match[str]) -> None:
        olga = self.offers.scene.person("Olga", Role.EXPERT, Role.ANNOTATOR)
        self.offers.take(olga, self.offers.batch())
        self.batches["review"] = self.offers.review()

    def _nothing_for_nadia(self, _: re.Match[str]) -> None:
        nadia = self.person("Nadia")
        complete, answered = self.offers.batch(), self.offers.batch()
        for sequence in complete.sequences:
            self.offers.scene.finalise(sequence, complete.fields[0])
        for sequence in answered.sequences:
            self.offers.scene.seed_answer(nadia, sequence, answered.fields[0])

    def _nothing_for_olga(self, _: re.Match[str]) -> None:
        olga = self.offers.expert("Olga")
        review = self.batches["answered review"] = self.offers.review()
        for sequence in review.sequences:
            self.offers.scene.seed_answer(olga, sequence, review.fields[0])

    def _hanna(self, _: re.Match[str]) -> None:
        hanna = self.offers.expert("Hanna")
        # Hanna has answered the review batch that Olga answered, so the field she escalated is
        # the one doubtful field left for her.
        review = self.batches["answered review"]
        for sequence in review.sequences:
            self.offers.scene.seed_answer(hanna, sequence, review.fields[0])

    def _escalated(self, _: re.Match[str]) -> None:
        review = self.batches["escalated"] = self.offers.review(doubts=1)
        hanna = self.offers.scene.people["Hanna"]
        self.offers.escalate_to_nobody(hanna, review.sequences[0], review.fields[0])

    def _media_size(self, found: re.Match[str]) -> None:
        offer = self.batches[found["code"]] = self.offers.batch()
        self._world.media.sizes[offer.batch] = round(float(found["gb"]) * _GIB)

    def _free(self, found: re.Match[str]) -> None:
        self._world.store.free = round(float(found["gb"]) * _GIB)

    def _connection_down(self, _: re.Match[str]) -> None:
        self.batches["CAM26-0625-a71f"] = self.offers.batch()
        self.dropped = StoreConnection(self._world.folder, self._world.people)
        self.dropped.drop()

    def _connection_back(self, _: re.Match[str]) -> None:
        assert self.dropped is not None, "her connection was down"
        self.dropped.restore()

    def _one_place(self, found: re.Match[str]) -> None:
        offer = self.batches[found["code"]] = self.offers.batch()
        self._world.limits.allowed[offer.batch] = 1
        self._world.arrive(*self.offers.scene.written())
        self.frozen = self._others_digest()

    # --- When

    def when(self, step: Step) -> bool:
        """Carry out a When step that belongs to the offer.

        Args:
            step: The step.

        Returns:
            True when this module carried it out; False leaves it to the world.
        """
        self.flow = step.flow
        table: list[tuple[str, Handler]] = [
            (
                (
                    r"(?P<name>\w+) (?:asks (?:again )?for|looks at) (?:the |a )?batch(?:es)?"
                    r"(?: (?:she|he) can take| on offer and leaves without taking one)?"
                ),
                self._ask,
            ),
            (
                r"Nadia asks for (?P<choice>the day batches only|all the batches again)",
                self._filter,
            ),
            (r"(?P<name>\w+) asks for (?:the )?review batches", self._ask_review),
            (rf"(?P<name>\w+) takes {_CODE}", self._take),
            (rf"Nadia and Kurt, annotators, take {_CODE} .*", self._same_second),
            (r"Nadia's take reaches the cloud store first", self._nadia_first),
            (rf"Kurt asks again for the batches he can take and takes {_CODE}", self._kurt_again),
            (
                (
                    rf"Nadia's connection drops just as she takes {_CODE},"
                    r" before her take leaves her computer"
                ),
                self._take_that_never_left,
            ),
            (r"Nadia's connection drops two seconds later, .*", _nothing),
            (r"the connection returns ten minutes later and PACHA reads the cloud store", _nothing),
            (r"the cloud store shows that (?P<state>.+)", self._store_shows),
        ]
        return _dispatch(table, step)

    def _ask(self, found: re.Match[str]) -> None:
        person = self.person(found["name"])
        if self.dropped is not None:
            self.needs_store = self.dropped.refuses("list_offered_batches", person)
        self._list(person, BatchFilter.ALL)

    def _list(self, person: PersonId, choice: BatchFilter) -> None:
        self.refused, self.asked_review = None, False
        try:
            self.shown = self._world.service.list_offered_batches(person, choice)
        except AssignmentStillOpen as refusal:
            self.refused = refusal

    def _filter(self, found: re.Match[str]) -> None:
        nadia = self.person("Nadia")
        self.counts = self._world.service.get_offer_counts(nadia)
        self._list(nadia, _FILTERS[found["choice"]])

    def _ask_review(self, found: re.Match[str]) -> None:
        self.asked_review = True
        self.reviews = self._world.service.list_offered_review_batches(
            self.offers.scene.people[found["name"]], local_media_only=False
        )

    def _take(self, found: re.Match[str]) -> None:
        offer = self.batches[found["code"]]
        world = self._world
        world.arrive(
            *[r for r in self.offers.scene.written() if r.identifier not in self._landed()]
        )
        self.refused = None
        try:
            world.service.take_batch(self.person(found["name"]), offer.batch)
        except ContractError as refusal:
            self.refused = refusal
            return
        (self.taken,) = world.outbox.appended[-1]
        if self.flow != "E9":
            # Her record reaches the cloud store at once, except in E9, where her connection drops
            # before PACHA reads the store again (UC-01 main.4, E9).
            world.arrive(self.taken)

    def _take_that_never_left(self, found: re.Match[str]) -> None:
        nadia, batch = self.person("Nadia"), self.batches[found["code"]].batch
        assert self.dropped is not None, "her connection was down before"
        # PACHA does not know yet that the connection dropped, so her take passes the check that
        # refused her list, and only its send finds that the store does not answer.
        assert not self.dropped.refuses("take_batch", nadia)
        self.frozen = self.snapshot()
        self.needs_store = send_without_connection(
            self._world, "take_batch", lambda: self._world.service.take_batch(nadia, batch)
        )
        # A take that left a row behind would refuse her the list of batches (UC-01 E1).
        self._list(nadia, BatchFilter.ALL)

    def _landed(self) -> set[object]:
        return {item.record.identifier for item in self._world.history.arrivals.values()}

    def _same_second(self, found: re.Match[str]) -> None:
        offer = self.batches[found["code"]]
        self._world.service.take_batch(self.person("Nadia"), offer.batch)
        (self.taken,) = self._world.outbox.appended[-1]

    def _nadia_first(self, _: re.Match[str]) -> None:
        # Kurt took on his own computer, so his record reaches this one after Nadia's; every
        # computer keeps the takes in arrival order, his own included (D-694).
        assert self.taken is not None
        offer = self.batches["CAM26-0625-a71f"]
        self._world.arrive(self.taken, self.offers.scene.foreign_take(self.person("Kurt"), offer))
        self.frozen = self._mine_digest()

    def _kurt_again(self, found: re.Match[str]) -> None:
        kurt = self.person("Kurt")
        self.batches[found["code"]] = offer = self.offers.batch()
        self._list(kurt, BatchFilter.ALL)
        assert any(o.batch == offer.batch for o in self.shown)
        self.offers.take(kurt, offer)

    def _store_shows(self, found: re.Match[str]) -> None:
        assert self.taken is not None
        state = found["state"]
        if state.startswith("her record is among"):
            self._world.arrive(self.taken)
        elif state.startswith("her record is not there"):
            pytest.skip(_LOST_TAKE_WAIT)
        elif state.startswith("Kurt's take"):
            offer = self.batches["CAM26-0518-3c9e"]
            self._world.arrive(
                self.offers.scene.foreign_take(self.person("Kurt"), offer), self.taken
            )

    # --- Then

    def then(self, step: Step) -> bool | None:
        """Read a Then step that belongs to the offer.

        Args:
            step: The step.

        Returns:
            Whether it holds, or None when this module does not read it.
        """
        table: list[tuple[str, Callable[[re.Match[str]], bool]]] = [
            (
                (
                    rf"PACHA shows {_CODE} with (?P<left>\d+) sequences left for her and about"
                    r" (?P<time>.+) of work"
                ),
                self._shows,
            ),
            (rf"PACHA does not show {_CODE}(?:, because .*)?", self._hides),
            (
                rf"PACHA recommends {_CODE} because that batch should take her the least time",
                self._picks,
            ),
            (rf"PACHA issues an assignment of {_CODE} in the state Issued", self._issued),
            (r"the assignment names Nadia as the annotator and as the issuer", self._named_twice),
            (rf"the media of {_CODE} arrive in Nadia's local store", self._media_arrive),
            (r"nothing changes", lambda _: self.snapshot() == self.frozen),
            (r"PACHA shows the (?P<count>\d+) day batches", self._day_batches),
            (
                (
                    r"PACHA shows how many batches match each choice: (?P<day>\d+) day,"
                    r" (?P<night>\d+) night, (?P<with>\d+) with proposals"
                    r" and (?P<without>\d+) without"
                ),
                self._counts_hold,
            ),
            (r"PACHA recommends one of the 7 day batches by .*", lambda _: self._one_pick()),
            (
                r"PACHA shows the (?P<count>\d+) batches",
                lambda f: len(self.shown) == int(f["count"]),
            ),
            (r"PACHA draws its recommendation again from all 12", lambda _: self._one_pick()),
            (r"PACHA records nothing", lambda _: self.snapshot() == self.frozen),
            (rf"PACHA shows Nadia that {_CODE} is still open", self._still_open),
            (r"PACHA gives Nadia no second batch", self._no_second),
            (r"PACHA offers Olga the review batches, .*", lambda _: bool(self.reviews)),
            (r"PACHA says that no batch is left to take", self._none_left),
            (r"PACHA refuses the whole batch, since .*, and issues no assignment", self._no_room),
            (
                (
                    r"PACHA says the batch needs (?P<need>[\d.]+) GB and (?P<room>[\d.]+) GB is"
                    r" free above the 2 GB that PACHA keeps free"
                ),
                self._room,
            ),
            (r"PACHA tells Nadia that (?P<advice>.+)", self._advice),
            (
                r"PACHA (?P<smaller>offers her no smaller batch|lets her take a smaller .*)",
                self._smaller,
            ),
            (
                r"PACHA says that she can take a batch only while the cloud store answers",
                self._only_the_store_refused,
            ),
            (r"PACHA issues Nadia the assignment", lambda _: self._counted("Nadia", None)),
            (r"PACHA tells Kurt that another person's take .*", self._kurt_lost),
            (r"PACHA issues Kurt nothing and sends no media to his computer", self._kurt_nothing),
            (rf"PACHA issues Kurt an assignment of {_CODE}", self._kurt_issued),
            (
                r"Nadia's assignment and media do not change",
                lambda _: self._mine_digest() == self.frozen,
            ),
            (
                r"PACHA tells Nadia that it cannot yet tell whether her take counted",
                self._undecided,
            ),
            (r"PACHA issues her nothing and sends her no media", self._nothing_issued),
            (
                (
                    r"PACHA (?P<outcome>shows her assignment|says that her take never"
                    r"|tells her that)\b.*"
                ),
                self._outcome,
            ),
            (
                r"no answer, batch or other assignment changes",
                lambda _: self._others_digest() == self.frozen,
            ),
        ]
        if step.text == "PACHA shows her the batches again" and self.refused is not None:
            return isinstance(self.refused, NoRoomForBatchMedia)
        for pattern, check in table:
            found = re.fullmatch(pattern, step.text)
            if found is not None:
                return check(found)
        return None

    def _offer(self, code: str) -> BatchOffer | None:
        wanted = self.batches[code].batch
        return next((o for o in self.shown if o.batch == wanted), None)

    def _shows(self, found: re.Match[str]) -> bool:
        shown = self._offer(found["code"])
        minutes = {"20 minutes": 20, "1 hour 5 minutes": 65}[found["time"]]
        return (
            shown is not None
            and shown.sequences_left == int(found["left"])
            and round(shown.expected_duration.total_seconds() / 60) == minutes
        )

    def _hides(self, found: re.Match[str]) -> bool:
        return self._offer(found["code"]) is None

    def _picks(self, found: re.Match[str]) -> bool:
        shown = self._offer(found["code"])
        picked = [o for o in self.shown if o.recommended_by is not None]
        return (
            shown is not None
            and picked == [shown]
            and shown.recommended_by is RecommendationCriterion.SHORTEST_TIME
        )

    def _counted(self, name: str, code: str | None) -> bool:
        person = self.person(name)
        service = self._world.service
        held = service.get_open_assignment(person, AssignmentKind.ANNOTATION)
        if held is None:
            return False
        wanted = held.batch if code is None else self.batches[code].batch
        return (
            held.batch == wanted
            and held.state is AssignmentState.ISSUED
            and service.get_take_result(person, wanted) is TakeResult.COUNTED
        )

    def _issued(self, found: re.Match[str]) -> bool:
        return self._counted("Nadia", found["code"])

    def _named_twice(self, _: re.Match[str]) -> bool:
        nadia = str(self.person("Nadia"))
        rows = self._world.rows(
            "SELECT holder, assigned_by FROM assignment WHERE holder = ?", nadia
        )
        return rows == [(nadia, nadia)]

    def _day_batches(self, found: re.Match[str]) -> bool:
        return len(self.shown) == int(found["count"]) and all(
            o.night_share <= 0.5 for o in self.shown
        )

    def _counts_hold(self, found: re.Match[str]) -> bool:
        counts = self.counts
        assert counts is not None  # The When of V3 asked for the counts.
        return (counts.day, counts.night, counts.with_proposals, counts.without_proposals) == tuple(
            int(value) for value in found.groupdict().values()
        )

    def _one_pick(self) -> bool:
        return sum(1 for o in self.shown if o.recommended_by is not None) == 1

    def _still_open(self, found: re.Match[str]) -> bool:
        held = self._world.service.get_open_assignment(
            self.person("Nadia"), AssignmentKind.ANNOTATION
        )
        return (
            isinstance(self.refused, AssignmentStillOpen)
            and held is not None
            and held.batch == self.batches[found["code"]].batch
        )

    def _no_second(self, _: re.Match[str]) -> bool:
        rows = self._world.rows(
            "SELECT 1 FROM assignment WHERE holder = ?", str(self.person("Nadia"))
        )
        return isinstance(self.refused, AssignmentStillOpen) and len(rows) == 1

    def _none_left(self, _: re.Match[str]) -> bool:
        listed: list[BatchOffer] | list[ReviewBatchOffer] = (
            self.reviews if self.asked_review else self.shown
        )
        return self.refused is None and not listed

    def _room_check(self) -> RoomCheck:
        return self._world.service.get_room_check(
            self.person("Nadia"), self.batches["CAM26-0518-3c9e"].batch
        )

    def _no_room(self, _: re.Match[str]) -> bool:
        rows = self._world.rows(
            "SELECT 1 FROM assignment WHERE holder = ?", str(self.person("Nadia"))
        )
        return isinstance(self.refused, NoRoomForBatchMedia) and not rows

    def _room(self, found: re.Match[str]) -> bool:
        room = self._room_check()
        return round(room.media_size / _GIB, 1) == float(found["need"]) and round(
            room.free_above_floor / _GIB, 1
        ) == float(found["room"])

    def _advice(self, found: re.Match[str]) -> bool:
        # The window words the advice from the room above the floor: none means free room first,
        # some means free room or take a smaller batch that fits (UC-01 E5.1).
        free = self._room_check().free_above_floor
        return (free == 0) is found["advice"].startswith("she must free room first")

    def _smaller(self, found: re.Match[str]) -> bool:
        free = round(self._room_check().free_above_floor / _GIB, 1)
        if found["smaller"] == "offers her no smaller batch":
            return free == 0
        return free == 1.0

    def _only_the_store_refused(self, _: re.Match[str]) -> bool:
        # The service below the enforcement point still lists the batch, so the silent store
        # alone keeps it from her.
        offered = {offer.batch for offer in self.shown}
        return self.needs_store and self.batches["CAM26-0625-a71f"].batch in offered

    def _kurt_lost(self, _: re.Match[str]) -> bool:
        offer = self.batches["CAM26-0625-a71f"]
        result = self._world.service.get_take_result(self.person("Kurt"), offer.batch)
        return result is TakeResult.ANOTHER_TAKE_CAME_FIRST

    def _kurt_nothing(self, _: re.Match[str]) -> bool:
        return not self._world.rows(
            "SELECT 1 FROM assignment WHERE holder = ?", str(self.person("Kurt"))
        )

    def _kurt_issued(self, found: re.Match[str]) -> bool:
        return self._counted("Kurt", found["code"])

    def _media_wanted(self, batch: BatchId) -> bool:
        # Media brings a batch's media while Annotation's view says that the take counted and
        # the assignment has not ended, so the step reads that view (UC-01 main.4, D-1038).
        view = AssignmentView(OwnerFile.of(self._world.folder, Module.ANNOTATION))
        return view.is_open(self.person("Nadia"), batch)

    def _media_arrive(self, found: re.Match[str]) -> bool:
        assert self._media_wanted(self.batches[found["code"]].batch)
        pytest.skip(_MEDIA_WAIT)

    def _undecided(self, _: re.Match[str]) -> bool:
        # Her record has not arrived, so no verdict tells yet whether her take counted, and the
        # take's result answers as its contract says for a take without one (UC-01 E9.1).
        assert self.taken is not None
        offer = self.batches["CAM26-0518-3c9e"]
        result = self._world.service.get_take_result(self.person("Nadia"), offer.batch)
        waiting = self.taken.identifier not in self._landed()
        return waiting and result is TakeResult.NEVER_REACHED_CLOUD_STORE

    def _nothing_issued(self, _: re.Match[str]) -> bool:
        # The screen shows what get_open_assignment gives, and Media reads Annotation's view
        # before it sends a medium (UC-01 E9.1).
        offer = self.batches["CAM26-0518-3c9e"]
        held = self._world.service.get_open_assignment(
            self.person("Nadia"), AssignmentKind.ANNOTATION
        )
        return held is None and not self._media_wanted(offer.batch)

    def _outcome(self, found: re.Match[str]) -> bool:
        nadia = self.person("Nadia")
        offer = self.batches["CAM26-0518-3c9e"]
        service = self._world.service
        held = service.get_open_assignment(nadia, AssignmentKind.ANNOTATION)
        result = service.get_take_result(nadia, offer.batch)
        match found["outcome"]:
            case "shows her assignment":
                assert self._counted("Nadia", "CAM26-0518-3c9e")
                assert self._media_wanted(offer.batch)
                pytest.skip(_MEDIA_WAIT)
            case "says that her take never":
                # She returns to step 1, so the list of batches must answer her (UC-01 E9.4).
                self._list(nadia, BatchFilter.ALL)
                return result is TakeResult.NEVER_REACHED_CLOUD_STORE and self.refused is None
            case _:
                return held is None and result is TakeResult.ANOTHER_TAKE_CAME_FIRST

    # --- digests

    def snapshot(self) -> bytes:
        """Digest the rows of the module's file and the records written and arrived."""
        world = self._world
        digest = hashlib.sha256()
        for statement in _DIGESTED:
            digest.update(repr(sorted(world.rows(statement))).encode())
        digest.update(f"{world.outbox.real.size()}:{len(world.history.arrivals)}".encode())
        return digest.digest()

    def _mine_digest(self) -> bytes:
        nadia = str(self.person("Nadia"))
        rows = self._world.rows(
            "SELECT a.*, b.* FROM assignment a JOIN batch_assignment b ON b.id = a.id"
            " WHERE a.holder = ?",
            nadia,
        )
        return repr(sorted(rows)).encode()

    def _others_digest(self) -> bytes:
        # Kurt's take is the rival of the scenario's third case, so only the rows that were
        # there before the two takes count (UC-01 E9).
        rivals = (str(self.person("Nadia")), str(self.person("Kurt")))
        world = self._world
        parts = [
            world.rows("SELECT * FROM answer"),
            world.rows("SELECT * FROM batch"),
            world.rows("SELECT * FROM assignment WHERE holder NOT IN (?, ?)", *rivals),
        ]
        return repr([sorted(part) for part in parts]).encode()


def _dispatch(table: list[tuple[str, Handler]], step: Step) -> bool:
    for pattern, handler in table:
        found = re.fullmatch(pattern, step.text)
        if found is not None:
            handler(found)
            return True
    return False


def _nothing(_: re.Match[str]) -> None:
    """Arrange nothing: the rows already show what the step says."""
