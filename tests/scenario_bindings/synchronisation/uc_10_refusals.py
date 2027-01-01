"""The steps of UC-10 E8, E9, E14, E21 and E23, in which the arrival check judges files and acts.

Each episode founds an organisation whose computers run the arrival check of acts: Greta founds
it and holds the coordinator and annotator roles, one member signs up with one role, and
Nadia's computer reads the store (the people are invented). Every computer judges each act
against the state at its arrival
(D-370). The Then steps read the verdicts, the report of the last exchange, the list of refused
acts and, through the Desktop shell's list_notices, what Greta's computer told her. The handlers
serve ``Uc10World`` of ``uc_10``.
"""

import datetime as dt
import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from pacha.annotation.subscriber import AnnotationSubscriber
from pacha.annotation.tables import open_own_file as open_annotation_file
from pacha.desktop_shell.store_notices import ShellStoreNotices
from pacha.desktop_shell.subscriber import DesktopShellSubscriber
from pacha.shared_kernel.dtos import RecordFileRef
from pacha.shared_kernel.enumerations import (
    NoticeKind,
    PersonStatus,
    RefusedActReason,
    Role,
    SynchronisationTrigger,
)
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.views import OwnerFile, RefusedActView
from pacha.synchronisation.act_check import MembershipCheck
from pacha.synchronisation.adapters.clock import StoreClock
from pacha.synchronisation.clock_rule import ClockErrorCheck
from pacha.synchronisation.exchange_parts import FolderPlan
from pacha.synchronisation.records import FOUNDING_RECORD, ORGANISATION
from pacha.synchronisation.room_ports import StoreNotices
from pacha.synchronisation.store import MembershipRows
from tests.acceptance.steps.scenario import Step
from tests.support.annotation import PartitionWorld
from tests.support.annotation_records import copy_seeded_rows
from tests.support.clock import START
from tests.support.consensus import FoundedBatch, take_batch
from tests.support.desktop_shell import shell_in
from tests.support.exchange_world import ORGANISATION as ORGANISATION_ID
from tests.support.exchange_world import PERSON, SHARED, Computer
from tests.support.folder_access import SharedStore, account
from tests.support.membership import found, grant, person_of, put, set_status, sign_up
from tests.support.misplaced_copy import KINDS
from tests.support.notice_audience import FakeAudience
from tests.support.storage_console import ConsoleScript, ScriptedStorage
from tests.support.synchronisation import FakeCloudStore
from tests.support.take import COORDINATOR

if TYPE_CHECKING:
    from tests.scenario_bindings.synchronisation.uc_10 import Uc10World

REFUSAL_FLOWS: Final = frozenset({"E8", "E9", "E14", "E21", "E23"})
_REQUEST: Final = SynchronisationTrigger.REQUEST
_DAY: Final = START.replace(hour=0, minute=0)
_NOT_ALLOWED: Final = "its author held no role that allows it when it arrived"
_ROLE_ENDED: Final = "its author's role that allows it had ended when it arrived"
_BRUNOS_ACCOUNT: Final = "bruno@example.org"

type Handler = Callable[["Uc10World", Step], bool]


@dataclass(frozen=True)
class MemberClock:
    """A member's computer whose own clock PACHA checks against the cloud's time (D-371).

    Attributes:
        clock: The trusted time of the computer, which dates its records.
        check: The check of the computer's clock, which each exchange runs.
        notices: The notices of the computer's shell to its person.
    """

    clock: StoreClock
    check: ClockErrorCheck
    notices: StoreNotices


def _at(hour: int, minute: int) -> dt.datetime:
    return _DAY.replace(hour=hour, minute=minute)


def organisation(  # noqa: PLR0913  # pylint: disable=too-many-arguments,too-many-locals  # Each episode sets which parts react.
    world: "Uc10World",
    start: dt.datetime,
    member: str,
    *,
    greta_reads: FolderPlan | None = None,
    shell_reacts: bool = False,
    role: Role = Role.ANNOTATOR,
    member_reacts: bool = False,
    countersigned: bool = False,
    member_clock: MemberClock | None = None,
    storage: ScriptedStorage | None = None,
    member_account: str | None = None,
) -> Record:
    """Found the organisation from Greta's computer and sign up one member with one role.

    Greta's computer tells her of the files that fail the arrival check through the shell's file
    of the episode, and her computer's exchanges run for her, the world's default person. Nadia's
    computer joins as the reader of the shared folder: no person signs up from it, and its
    subscriber applies the records of Synchronisation that arrive.

    Args:
        world: The scenario's world, which opens a new episode at ``start``.
        start: The first instant of the episode.
        member: The name of the member's computer and person.
        greta_reads: The folders of Greta's computer, which then removes the misplaced copies it
            finds (UC-10 E22.1); None gives her the shared folder only.
        shell_reacts: True to let the shell of Greta's computer list the notices that records
            give the coordinators, such as a reused identifier or a removed copy.
        role: The member's role.
        member_reacts: True to let the member's computer write the rows of the records that
            arrive, as a computer that later makes acts of its own needs.
        countersigned: True to let Greta's and Nadia's computers check each file through the
            chain of trust, so that a key outside the world's registry counts only from a
            coordinator's countersignature, as in the running core (D-954).
        member_clock: The clock of the member's computer (UC-10 E19); None gives it the time of
            the world and no check of a clock.
        storage: The storage that Greta's computer asks who can open each folder (UC-10 E10); None
            runs no access check.
        member_account: The member's account of that storage, which then refuses each folder that
            it no longer shares with her; None lets her computer reach the whole store.

    Returns:
        The grant of the member's role, which a later record may remove.
    """
    world.open_episode(start)
    world.world.acts = MembershipCheck()
    folder = world.world.root / "greta-shell"
    folder.mkdir(parents=True)
    world.shell = world.keep_open(shell_in(folder))
    if storage is not None and member_account is not None:
        world.world.reached[member] = SharedStore(world.world.cloud, storage.script, member_account)
    greta = world.world.computer(
        "greta",
        notices=ShellStoreNotices(world.shell.own, world.shell.clock),
        reacts=True,
        plan=greta_reads,
        kinds=None if greta_reads is None and storage is None else KINDS,
        countersigned=countersigned,
        sharing=storage,
    )
    annotator = _computer_of(world, member, member_clock, reacts=member_reacts)
    reader = world.world.computer(
        "nadia", author=person_of("nadia"), reacts=True, countersigned=countersigned
    )
    world.computers.update(greta=greta, annotator=annotator, nadia=reader)
    found(greta)
    # The founding file also names the organisation, whose row a member's computer needs before
    # it makes an act of its own, such as a new key after a restore (UC-46, UC-10 E12.3).
    put(greta, ORGANISATION, {"organisation": str(ORGANISATION_ID), "name": "Ridge Trust"})
    for held in (Role.COORDINATOR, Role.ANNOTATOR):
        grant(greta, greta.author, held, world.world.clock.now())
    greta.synchronise(_REQUEST)
    sign_up(annotator)
    granted = grant(greta, annotator.author, role, world.world.clock.now())
    world.world.advance()
    annotator.synchronise(_REQUEST)
    greta.synchronise(_REQUEST)
    if shell_reacts:
        _let_the_shell_react(world, greta)
    return granted


def _computer_of(
    world: "Uc10World", member: str, own_clock: MemberClock | None, *, reacts: bool
) -> Computer:
    person = person_of(member)
    if own_clock is None:
        return world.world.computer(member, author=person, reacts=reacts)
    return world.world.computer(
        member,
        author=person,
        reacts=reacts,
        clock=own_clock.clock,
        clock_error=own_clock.check,
        notices=own_clock.notices,
    )


def _let_the_shell_react(world: "Uc10World", greta: Computer) -> None:
    audience = FakeAudience(coordinator_set=frozenset({greta.author}))
    kept = RefusedActView(OwnerFile.of(greta.folder, Module.SYNCHRONISATION))
    shell = DesktopShellSubscriber(world.shell.own, audience, kept=kept)
    greta.bus.subscribe(shell.subscriber)


def advance_to(world: "Uc10World", instant: dt.datetime) -> None:
    """Move the episode's clock and the notaries' counter to the instant.

    Args:
        world: The scenario's world.
        instant: A later instant of the episode.
    """
    world.world.advance((instant - world.world.clock.now()).total_seconds() / 60)


def verdicts(world: "Uc10World", name: str, records: list[Record]) -> set[Verdict | None]:
    """Give the verdicts that one computer gave the records at their arrival.

    Args:
        world: The scenario's world.
        name: The computer's name in the world, such as ``nadia``.
        records: Records that arrived on that computer.

    Returns:
        The set of their verdicts.
    """
    arrived = {arrival.record.identifier: arrival for arrival in world.computers[name].arrived()}
    return {arrived[record.identifier].record.verdict for record in records}


# E8: a person's access ends before what she sent arrived -------------------------------------


def _bruno_sends_answers_at_955(world: "Uc10World", _step: Step) -> bool:
    # The storage shares the folder with Bruno's account, which his computer reads it with, and
    # Greta's computer knows him by that account (D-933).
    script = ConsoleScript(accesses={SHARED.folder: [account(_BRUNOS_ACCOUNT)]})
    storage = ScriptedStorage(FakeCloudStore(), script)
    organisation(world, _at(9, 40), "bruno", storage=storage, member_account=_BRUNOS_ACCOUNT)
    world.storage = script
    bruno = world.computers["annotator"]
    with world.computers["greta"].own.transaction() as connection:
        MembershipRows(connection).put_person_names(bruno.author, None, _BRUNOS_ACCOUNT)
    advance_to(world, _at(9, 55))
    world.sent["counted"] = bruno.append(2)
    bruno.synchronise(_REQUEST)
    return True


def _greta_ends_brunos_access(world: "Uc10World", _step: Step) -> bool:
    greta = world.computers["greta"]
    advance_to(world, _at(10, 0))
    set_status(greta, world.computers["annotator"].author, PersonStatus.INACTIVE)
    # The storage stops answering who can open the folder, so the check of this exchange leaves
    # Bruno's access for the next one, and his answers still reach the store at 10:12.
    world.storage.storage_answers = False
    greta.synchronise(SynchronisationTrigger.URGENT_ACT)
    world.storage.storage_answers = True
    return True


def _more_answers_arrive_at_1012(world: "Uc10World", _step: Step) -> bool:
    bruno = world.computers["annotator"]
    advance_to(world, _at(10, 12))
    world.sent["late"] = bruno.append(3)
    bruno.synchronise(_REQUEST)
    # Greta's next exchange receives them, withdraws his access and sends a record of hers.
    # Nadia's computer then exchanges, and Bruno's too, whose account the storage now refuses.
    greta, nadia = world.computers["greta"], world.computers["nadia"]
    world.sent["after"] = greta.append(1)
    for computer in (greta, bruno, nadia):
        world.world.advance()
        computer.synchronise(_REQUEST)
    return True


def _the_answers_of_955_count(world: "Uc10World", _step: Step) -> bool:
    return verdicts(world, "greta", world.sent["counted"]) == {Verdict.COUNTS}


def _the_answers_of_1012_are_kept_not_counted(world: "Uc10World", _step: Step) -> bool:
    greta = world.computers["greta"]
    report = greta.service.get_exchange_report(greta.author)
    late = world.sent["late"]
    return report.records_not_counted == len(late) and verdicts(world, "greta", late) == {
        Verdict.NOT_COUNTED
    }


def _bruno_receives_nothing_more(world: "Uc10World", _step: Step) -> bool:
    (after,) = world.sent["after"]
    reached = {
        name: after.identifier in {arrival.record.identifier for arrival in computer.arrived()}
        for name, computer in world.computers.items()
    }
    return world.storage.accesses == {SHARED.folder: []} and reached == {
        "greta": True,
        "annotator": False,
        "nadia": True,
    }


# E9: an expert's role is removed while she reviews offline -----------------------------------


def _olga_reviews_offline(world: "Uc10World", _step: Step) -> bool:
    expert = organisation(world, _at(9, 40), "olga", role=Role.EXPERT, shell_reacts=True)
    world.sent["grant"] = [expert]
    advance_to(world, _at(9, 50))
    world.sent["reviews"] = world.computers["annotator"].append(3)
    return True


def remove_expert_role(world: "Uc10World", expert: Record) -> None:
    """Remove the member's expert role from Greta's computer now, an urgent act (D-372).

    Args:
        world: The scenario's world, whose organisation has a member who is an expert.
        expert: The grant that ``organisation`` gave.
    """
    greta, member = world.computers["greta"], world.computers["annotator"].author
    grant(greta, member, Role.EXPERT, world.world.clock.now(), removing=expert.identifier)
    greta.synchronise(SynchronisationTrigger.URGENT_ACT)


def _greta_removes_olgas_expert_role(world: "Uc10World", _step: Step) -> bool:
    (expert,) = world.sent["grant"]
    advance_to(world, _at(10, 0))
    remove_expert_role(world, expert)
    return True


def _olgas_reviews_arrive_at_1020(world: "Uc10World", _step: Step) -> bool:
    advance_to(world, _at(10, 20))
    world.computers["annotator"].synchronise(_REQUEST)
    world.world.advance()
    world.computers["greta"].synchronise(_REQUEST)
    return True


def _olgas_reviews_are_kept_not_counted(world: "Uc10World", _step: Step) -> bool:
    # Olga held only the expert role, which ended at 10:00, before her file arrived (D-370).
    greta = world.computers["greta"]
    report = greta.service.get_exchange_report(greta.author)
    reviews = world.sent["reviews"]
    reasons = {
        arrival.record.reason
        for arrival in greta.arrived()
        if arrival.record.identifier in {review.identifier for review in reviews}
    }
    return (
        report.records_not_counted == len(reviews)
        and verdicts(world, "greta", reviews) == {Verdict.NOT_COUNTED}
        and reasons == {_ROLE_ENDED}
    )


def coordinators_hear_of_late_acts(world: "Uc10World", acts: int) -> bool:
    """Tell whether one notice gives Greta the member's acts that came after her role ended.

    Args:
        world: The scenario's world, whose organisation lets the shell react.
        acts: How many acts the notice must count.

    Returns:
        Whether her notices of kept acts are that one.
    """
    author = world.computers["annotator"].author
    notices = world.shell.service.list_notices(PERSON, None)
    kept = [n.text or "" for n in notices if n.kind is NoticeKind.RECORDS_KEPT_NOT_COUNTED]
    group = {"author": str(author), "acts": acts, "cause": _ROLE_ENDED}
    return [json.loads(text) for text in kept] == [group]


def _the_coordinators_are_told(world: "Uc10World", _step: Step) -> bool:
    return coordinators_hear_of_late_acts(world, len(world.sent["reviews"]))


def _a_coordinator_may_count_the_reviews(world: "Uc10World", _step: Step) -> bool:
    # The list of refused acts holds only the acts that no coordinator can count, so the reviews
    # stay out of it while the exchange report counts them (UC-10 E9.1, CE-7).
    greta, reviews = world.computers["greta"], world.sent["reviews"]
    listed = {act.record for act in greta.service.list_refused_acts(greta.author)}
    report = greta.service.get_exchange_report(greta.author)
    return report.records_not_counted == len(reviews) and listed.isdisjoint(
        review.identifier for review in reviews
    )


# E23: an annotator grants himself the coordinator role ---------------------------------------


def _iker_runs_a_changed_copy(world: "Uc10World", _step: Step) -> bool:
    organisation(world, _at(9, 0), "iker")
    world.world.advance()
    return True


def _ikers_copy_grants_him_the_coordinator_role(world: "Uc10World", _step: Step) -> bool:
    iker = world.computers["annotator"]
    world.sent["grant"] = [grant(iker, iker.author, Role.COORDINATOR, world.world.clock.now())]
    world.sent["answers"] = iker.append(2)
    iker.synchronise(_REQUEST)
    world.world.advance()
    for name in ("greta", "nadia"):
        world.computers[name].synchronise(_REQUEST)
    return True


def _every_computer_checks_the_act_at_its_arrival(world: "Uc10World", _step: Step) -> bool:
    (own_grant,) = world.sent["grant"]
    reasons = {
        arrival.record.reason
        for name in ("greta", "nadia")
        for arrival in world.computers[name].arrived()
        if arrival.record.identifier == own_grant.identifier
    }
    return reasons == {_NOT_ALLOWED}


def _the_grant_counts_for_nothing(world: "Uc10World", _step: Step) -> bool:
    greta, iker = world.computers["greta"], world.computers["annotator"]
    with greta.own.transaction() as connection:
        roles = MembershipRows(connection).roles_in_force(iker.author, world.world.clock.now())
    return roles == {Role.ANNOTATOR}


def _the_grant_stays_marked_not_counted(world: "Uc10World", _step: Step) -> bool:
    return verdicts(world, "greta", world.sent["grant"]) == {Verdict.NOT_COUNTED}


def _greta_sees_it_among_the_acts_never_allowed(world: "Uc10World", _step: Step) -> bool:
    greta = world.computers["greta"]
    (own_grant,) = world.sent["grant"]
    acts = greta.service.list_refused_acts(greta.author)
    return [(act.record, act.reason, act.author) for act in acts] == [
        (
            own_grant.identifier,
            RefusedActReason.ACT_NOT_ALLOWED,
            world.computers["annotator"].author,
        )
    ]


def _ikers_answers_count(world: "Uc10World", _step: Step) -> bool:
    answers = world.sent["answers"]
    return all(verdicts(world, name, answers) == {Verdict.COUNTS} for name in ("greta", "nadia"))


# E14: someone deletes a record file from the cloud store ---------------------------------


def _send_one_file(world: "Uc10World", name: str, records: list[Record]) -> None:
    """Send Iker's records in a file of their own, and keep them by the file's number."""
    files = world.world.store.files
    before = set(files)
    world.computers["annotator"].outbox.append(*records)
    world.computers["annotator"].synchronise(_REQUEST)
    (path,) = set(files) - before
    world.sent_paths = (*world.sent_paths, path)
    world.sent[name] = records


def _iker_answers_a_batch(world: "Uc10World") -> tuple[list[Record], list[Record], list[Record]]:
    """Cut a batch, let Iker take it and answer its sequence, and give the records of each act.

    Annotation's test scene makes the records from Greta's founding record, and seeds the rows
    that no record gives, such as the sequence's track, into Nadia's file of Annotation. Each
    record then takes the key of the computer that sends it: the coordinator's records go to
    Greta's, the annotator's to Iker's. Nadia's Annotation subscriber derives the founding's
    fields and their states from the records that arrive (D-1056, D-1098).
    """
    greta, iker, nadia = (world.computers[name] for name in ("greta", "annotator", "nadia"))
    founding = next(a.record for a in greta.arrived() if a.record.type == FOUNDING_RECORD)
    scene = world.keep_open(PartitionWorld.open(world.world.root / "scene"))
    batch = FoundedBatch.found(scene, founding)
    folder = nadia.folder / "annotation"
    folder.mkdir()
    world.annotation = world.keep_open(open_annotation_file(folder))
    # The rows go over before Iker answers, so Nadia's file starts without the fields of the
    # sequence that his first answers create.
    copy_seeded_rows(scene.own, world.annotation)
    nadia.bus.subscribe(AnnotationSubscriber(world.annotation).subscriber)
    # Iker himself takes the batch and answers it. The arrival check refuses an answer that names
    # anyone but the person whose key signs it (UC-10 E23).
    taken = take_batch(scene, batch.offer, scene.people.give(iker.author, Role.ANNOTATOR))
    batch.answer(taken, "Animal", "Camina")
    written = [record for act in scene.outbox.appended for record in act]
    signed = [
        record.model_copy(update={"author": computer.author, "key": computer.key})
        for record in written
        for computer in [greta if record.author == COORDINATOR else iker]
    ]
    cut = [record for old, record in zip(written, signed, strict=True) if old.author == COORDINATOR]
    take, *answer = signed[len(cut) :]
    return cut, [take], answer


def _olga_holds_file_0003(world: "Uc10World", _step: Step) -> bool:
    organisation(world, _at(10, 20), "iker")
    greta, iker = world.computers["greta"], world.computers["annotator"]
    olga = world.world.computer("olga", author=person_of("olga"))
    world.computers["olga"] = olga
    batch, take, answer = _iker_answers_a_batch(world)
    world.world.advance()
    greta.outbox.append(*batch)
    greta.synchronise(_REQUEST)
    # Iker's take fills file 0002 and his answers file 0003, and Olga receives both. Iker then
    # sends file 0004, and his computer stays off from then on, so only Olga's copy can repair
    # file 0003.
    for name, records in (("0002", take), ("0003", answer)):
        world.world.advance()
        _send_one_file(world, name, records)
    world.world.advance()
    olga.synchronise(_REQUEST)
    world.world.advance()
    _send_one_file(world, "0004", [iker.record("Answer", n=4)])
    return True


def _nadia_has_not_received_file_0003(world: "Uc10World", _step: Step) -> bool:
    return world.computers["nadia"].arrived() == []


def _someone_deletes_file_0003(world: "Uc10World", _step: Step) -> bool:
    advance_to(world, _at(11, 0))
    del world.world.store.files[world.sent_paths[1]]
    return True


def _nadia_finds_0004_but_not_0003(world: "Uc10World", _step: Step) -> bool:
    advance_to(world, _at(11, 2))
    for name in ("nadia", "greta"):
        world.computers[name].synchronise(_REQUEST)
    return True


def _nadia_names_the_missing_file(world: "Uc10World", _step: Step) -> bool:
    nadia = world.computers["nadia"]
    report = nadia.service.get_exchange_report(nadia.author)
    iker = world.computers["annotator"]
    applied = world.sent["0002"] + world.sent["0004"]
    return report.files_missing == (
        RecordFileRef(computer_key=iker.key, folder="shared", number=3),
    ) and verdicts(world, "nadia", applied) == {Verdict.COUNTS}


def greta_hears_of_the_missing_file(world: "Uc10World", _step: Step) -> bool:
    notices = world.shell.service.list_notices(PERSON, None)
    missing = [
        notice.text or "" for notice in notices if notice.kind is NoticeKind.RECORD_FILE_MISSING
    ]
    return len(missing) == 1 and '"number":3' in missing[0]


def _olga_finds_file_0003_gone(world: "Uc10World", _step: Step) -> bool:
    advance_to(world, _at(11, 5))
    world.computers["olga"].synchronise(_REQUEST)
    world.fields = _fields(world)
    # Nadia's next exchange takes the upload, as the step after the upload's own says (E14.2).
    advance_to(world, _at(11, 6))
    world.computers["nadia"].synchronise(_REQUEST)
    return True


def _olga_uploads_file_0003_again(world: "Uc10World", _step: Step) -> bool:
    # The upload names the file by its time of upload, then its key and number (D-582).
    _, key_and_number = world.sent_paths[1].rsplit("/", 1)[1].split("-", 1)
    return [path for path in world.world.store.files if path.endswith(f"-{key_and_number}")] == [
        f"shared/records/2030-01-07/110500-{key_and_number}"
    ]


def _fields(world: "Uc10World") -> list[tuple[object, ...]]:
    """Read the state and the answers still needed of each field in Nadia's Annotation file."""
    return world.annotation.connection.execute(
        "SELECT state, answers_still_needed FROM field_of_a_sequence ORDER BY field"
    ).fetchall()


def _nadia_takes_file_0003_in_its_place(world: "Uc10World", _step: Step) -> bool:
    # Iker's answers are the first to the observation type and the behaviour, so his file creates
    # both fields (D-1114). Nadia's file therefore holds neither before the file comes, and both
    # Open after it (UC-10 E14.2, D-1056).
    answers = [record for record in world.sent["0003"] if record.type == "Answer"]
    counted = world.annotation.connection.execute(
        "SELECT COUNT(*) FROM answer WHERE counted = 1"
    ).fetchone()
    return (
        verdicts(world, "nadia", world.sent["0003"]) == {Verdict.COUNTS}
        and counted == (len(answers),)
        and world.fields == []
        and [state for state, _ in _fields(world)] == ["Open", "Open"]
    )


def _someone_deletes_file_0004(world: "Uc10World", _step: Step) -> bool:
    advance_to(world, _at(11, 10))
    del world.world.store.files[world.sent_paths[2]]
    # Greta's computer holds file 0004 since 11:02 and exchanges next (UC-10 E14.3).
    advance_to(world, _at(11, 11))
    world.computers["greta"].synchronise(_REQUEST)
    return True


def _greta_names_file_0004(world: "Uc10World", _step: Step) -> bool:
    greta, iker = world.computers["greta"], world.computers["annotator"]
    report = greta.service.get_exchange_report(greta.author)
    return report.files_missing == (
        RecordFileRef(computer_key=iker.key, folder="shared", number=4),
    )


def _greta_uploads_file_0004_again(world: "Uc10World", _step: Step) -> bool:
    _, key_and_number = world.sent_paths[2].rsplit("/", 1)[1].split("-", 1)
    return [path for path in world.world.store.files if path.endswith(f"-{key_and_number}")] == [
        f"shared/records/2030-01-07/111100-{key_and_number}"
    ]


# E21: someone swaps the names of two record files ----------------------------------------


def _someone_swaps_the_names_of_two_files(world: "Uc10World", _step: Step) -> bool:
    organisation(world, _at(10, 0), "iker")
    iker, files = world.computers["annotator"], world.world.store.files
    for answer in ("first", "second"):
        world.world.advance()
        world.sent[answer] = iker.append()
        before = set(files)
        iker.synchronise(_REQUEST)
        (path,) = set(files) - before
        world.sent_paths = (*world.sent_paths, path)
    first, second = world.sent_paths
    files[first], files[second] = files[second], files[first]
    world.world.advance()
    for name in ("nadia", "greta"):
        world.computers[name].synchronise(_REQUEST)
    return True


def _each_file_is_read_from_its_first_line(world: "Uc10World", _step: Step) -> bool:
    store = world.computers["nadia"].store
    first, second = world.sent_paths
    numbers = [file.number for file in (store.file_at(first), store.file_at(second)) if file]
    return numbers == [3, 2]


def _both_files_apply_in_their_place(world: "Uc10World", _step: Step) -> bool:
    answers = world.sent["first"] + world.sent["second"]
    return verdicts(world, "nadia", answers) == {Verdict.COUNTS}


def _greta_hears_that_two_names_no_longer_match(world: "Uc10World", _step: Step) -> bool:
    notices = world.shell.service.list_notices(PERSON, None)
    named = sorted(
        notice.text or "" for notice in notices if notice.kind is NoticeKind.FILE_NAME_MISMATCH
    )
    return len(named) == len(world.sent_paths) and all(
        any(path in text for text in named) for path in world.sent_paths
    )


# Several flows of UC-10 share these step texts, so ``uc_10`` hands each step of this binding's
# flows to the handler here and every other flow's step to the binding that holds it.
SHARED_THEN: Final[Mapping[str, Handler]] = {
    "PACHA tells the coordinators": _the_coordinators_are_told,
}
GIVEN: Final[Mapping[str, Handler]] = {
    "Olga's computer holds Iker's file 0003": _olga_holds_file_0003,
    "Nadia's computer has not received file 0003": _nadia_has_not_received_file_0003,
    "Bruno, an annotator, sends answers that arrive at 9:55": _bruno_sends_answers_at_955,
    "Iker, an annotator, runs a changed copy of PACHA": _iker_runs_a_changed_copy,
    "Olga, an expert, reviews offline": _olga_reviews_offline,
}
WHEN: Final[Mapping[str, Handler]] = {
    "at 11:00 someone deletes file 0003 from the cloud store": _someone_deletes_file_0003,
    "at 11:02 Nadia's computer finds file 0004 of Iker's key but not 0003": (
        _nadia_finds_0004_but_not_0003
    ),
    "at 11:05 Olga's computer finds file 0003 gone": _olga_finds_file_0003_gone,
    "someone deletes Iker's last file, 0004, which no later file names": _someone_deletes_file_0004,
    "someone renames Iker's files 0003 and 0004 in Drive, swapping their names": (
        _someone_swaps_the_names_of_two_files
    ),
    "at 10:00 Greta, a coordinator, ends Bruno's access": _greta_ends_brunos_access,
    "more of Bruno's answers arrive at 10:12": _more_answers_arrive_at_1012,
    "at 10:00 Greta, a coordinator, removes Olga's expert role": _greta_removes_olgas_expert_role,
    "Olga's reviews arrive at 10:20": _olgas_reviews_arrive_at_1020,
    "Iker's copy writes a record that grants him the coordinator role, signed with his real key, "
    "beside his answers": _ikers_copy_grants_him_the_coordinator_role,
}
THEN: Final[Mapping[str, Handler]] = {
    "Nadia's computer names the missing file by its computer and number and applies everything "
    "else": _nadia_names_the_missing_file,
    "Olga's computer uploads file 0003 again": _olga_uploads_file_0003_again,
    "at its next exchange Nadia's computer takes file 0003 in its place and recalculates the "
    "fields it touched": _nadia_takes_file_0003_in_its_place,
    "Iker's computer, or any other computer that holds file 0004, finds it gone and names it": (
        _greta_names_file_0004
    ),
    "that computer uploads file 0004 again": _greta_uploads_file_0004_again,
    "Bruno's answers that arrived at 9:55 count": _the_answers_of_955_count,
    "Bruno's answers that arrived at 10:12 are kept, marked not counted": (
        _the_answers_of_1012_are_kept_not_counted
    ),
    "Bruno's computer receives nothing more": _bruno_receives_nothing_more,
    "Olga's reviews are kept but do not count as an expert's answers": (
        _olgas_reviews_are_kept_not_counted
    ),
    "a coordinator may count the reviews": _a_coordinator_may_count_the_reviews,
    "every computer checks the act against the state at its arrival": (
        _every_computer_checks_the_act_at_its_arrival
    ),
    "the record counts for nothing, since an annotator cannot grant roles": (
        _the_grant_counts_for_nothing
    ),
    "the record stays in the history, marked not counted with its reason": (
        _the_grant_stays_marked_not_counted
    ),
    "Greta, a coordinator, sees it among the acts that were never allowed, which no coordinator "
    "can count": _greta_sees_it_among_the_acts_never_allowed,
    "Iker's answers in the same file count as usual": _ikers_answers_count,
    "PACHA reads each file's computer and number from its signed first line": (
        _each_file_is_read_from_its_first_line
    ),
    "PACHA applies both files in their place": _both_files_apply_in_their_place,
    "PACHA tells Greta, a coordinator, that two files' names no longer match their first lines": (
        _greta_hears_that_two_names_no_longer_match
    ),
}
