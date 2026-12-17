"""The steps of UC-10 E13, E16, E17 and E22, in which someone alters the record files in the store.

Each episode founds the organisation of ``uc_10_refusals``: Greta is a coordinator, Iker or Olga
writes the files, and Nadia's computer reads the store (the people are invented). Someone edits,
damages, strips, forges, copies back or misplaces a file in the store, and the computers then
exchange. The Then steps read each computer's rows of the files, its verdicts and, through the
Desktop shell's list_notices, what Greta's computer told her (D-267, D-583). The handlers serve
``Uc10World`` of ``uc_10``.
"""

import datetime as dt
import json
from collections.abc import Callable, Mapping
from typing import TYPE_CHECKING, Final, NoReturn

import pytest

from pacha.shared_kernel.enumerations import FolderKind, NoticeKind, Role, SynchronisationTrigger
from pacha.shared_kernel.identifiers import RecordId
from pacha.shared_kernel.records import Record, Verdict
from pacha.synchronisation.exchange_sources import FolderList
from pacha.synchronisation.exchange_store import FileState
from pacha.synchronisation.file_parts import last_line_of, lines_of
from pacha.synchronisation.records import MISPLACED_COPY_REMOVAL
from tests.acceptance.steps.scenario import Step
from tests.scenario_bindings.synchronisation.uc_10_refusals import (
    advance_to,
    greta_hears_of_the_missing_file,
    organisation,
    verdicts,
)
from tests.support.clock import START
from tests.support.exchange_world import PERSON, SHARED, Computer
from tests.support.membership import grant, person_of
from tests.support.misplaced_copy import COORDINATORS, THIRD

if TYPE_CHECKING:
    from tests.scenario_bindings.synchronisation.uc_10 import Uc10World

TAMPER_FLOWS: Final = frozenset({"E13", "E16", "E17", "E22"})
_REQUEST: Final = SynchronisationTrigger.REQUEST
_DAY: Final = START.replace(hour=0, minute=0)
_FRIDAY: Final = _DAY + dt.timedelta(days=4)
_EDITED: Final = "a record of the file no longer matches the fingerprint that its author signed"
_FORGED: Final = "a stamp of the file does not verify against its notary's certificate"
_REPEATED: Final = "the file is a copy of a file that this computer applied already"
_POSITIONS: Final = "DeploymentForCoordinators"
# The coordinators restrict a field, open it to experts and specialists or blank its earlier
# answers through one operation of Annotation, which task A16 builds.
_RESTRICTION_TASK: Final = (
    "restrict_observation_field of task A16 (#196), still a skeleton, which restricts a field to "
    "its readers and blanks its earlier answers (UC-43 V5.1, E8.2)"
)
# The notary table of the core lists the notaries without the moments from which they count, so
# no part judges a stamp by the list of its own time.
_DATED_NOTARIES: Final = (
    "task S24 (#559), which dates each row of the notary list, so that each stamp is judged by "
    "the list of its own time (UC-10 E16.2, D-596, D-599)"
)

type Handler = Callable[["Uc10World", Step], bool]


def _at(hour: int, minute: int, day: dt.datetime = _DAY) -> dt.datetime:
    return day.replace(hour=hour, minute=minute)


def _send(world: "Uc10World", computer: Computer, *records: Record) -> str:
    """Send the records in one file of their own a minute after the last send, and give its path."""
    files = world.world.store.files
    before = set(files)
    world.world.advance(1)
    computer.outbox.append(*records)
    computer.synchronise(_REQUEST)
    (path,) = set(files) - before
    world.originals[path] = files[path]
    return path


def _exchange(world: "Uc10World", *names: str) -> None:
    for name in names:
        world.world.advance(1)
        world.computers[name].synchronise(_REQUEST)


def _uploads_of(world: "Uc10World", original: str) -> list[str]:
    """List the uploads of a file again, which D-582 names by upload time, then key and number."""
    key_and_number = original.rsplit("/", 1)[1].split("-", 1)[1]
    return [
        path
        for path in world.world.store.files
        if path != original and path.endswith(f"-{key_and_number}")
    ]


def _the_original_goes_up_again(world: "Uc10World", _step: Step) -> bool:
    original = world.forged_path
    uploads = _uploads_of(world, original)
    files = world.world.store.files
    return len(uploads) == 1 and files[uploads[0]] == world.originals[original]


def _kept_rejected(world: "Uc10World", *names: str, reason: str | None = None) -> bool:
    """Tell whether the tampered file lies in the store and each computer rejected it."""
    rows = [world.computers[name].store.file_at(world.forged_path) for name in names]
    return world.forged_path in world.world.store.files and all(
        row is not None
        and row.state is FileState.REJECTED
        and bool(row.reason)
        and (reason is None or row.reason == reason)
        for row in rows
    )


def _texts(world: "Uc10World", kind: NoticeKind) -> list[str]:
    notices = world.shell.service.list_notices(PERSON, None)
    return [notice.text or "" for notice in notices if notice.kind is kind]


def _with_stamps(content: bytes, stamps: list[str]) -> bytes:
    # The stamps lie outside the signed part of the last line, so the signature still checks.
    changed = last_line_of(content).model_copy(update={"stamps": tuple(stamps)})
    return b"\n".join([*lines_of(content)[:-1], changed.model_dump_json().encode()]) + b"\n"


def _greta_hears_of_the_tampered_file(world: "Uc10World", _step: Step) -> bool:
    # The notice names the file by its path beside its key, folder and number (UC-10 E13.1).
    path = json.dumps(world.forged_path)
    return any(path in text for text in _texts(world, NoticeKind.RECORD_FILE_REJECTED))


def _greta_is_told(world: "Uc10World", step: Step) -> bool:
    # One step text closes three flows, and each flow tells Greta of its own finding.
    told: Mapping[str, Handler] = {
        "E13": _greta_hears_of_the_tampered_file,
        "E14": greta_hears_of_the_missing_file,
        "E17": _the_reused_identifier_notice,
    }
    return told[step.flow](world, step)


# E13: someone edits a record file in the cloud store -----------------------------------------


def _olga_received_file_0004_at_1056(world: "Uc10World", _step: Step) -> bool:
    organisation(world, _at(10, 40), "iker")
    iker = world.computers["annotator"]
    world.computers["olga"] = world.world.computer("olga", author=person_of("olga"))
    # Iker's sign-up filled file 0001, so his answers fill files 0002 to 0004. His computer stays
    # off from then on, so only Olga's copy can repair file 0004.
    species = iker.record("Answer", species="Cervicabra")
    world.sent["edited"] = [species]
    world.sent_paths = (
        _send(world, iker, *iker.append()),
        _send(world, iker, *iker.append()),
        _send(world, iker, species),
    )
    world.forged_path = world.sent_paths[-1]
    advance_to(world, _at(10, 56))
    world.computers["olga"].synchronise(_REQUEST)
    return True


def _nadia_has_not_received_file_0004(world: "Uc10World", _step: Step) -> bool:
    return world.computers["nadia"].arrived() == []


def _someone_changes_cervicabra_to_venado(world: "Uc10World", _step: Step) -> bool:
    files = world.world.store.files
    world.world.store.write_file(
        world.forged_path, files[world.forged_path].replace(b"Cervicabra", b"Venado")
    )
    # Greta's and Nadia's computers find the edited file first, then Olga's repairs it, and
    # Nadia's takes the original at its next exchange (UC-10 E13.2).
    _exchange(world, "greta", "nadia", "olga", "nadia")
    return True


def _no_computer_applies_the_edited_file(world: "Uc10World", _step: Step) -> bool:
    return _kept_rejected(world, "greta", "nadia", "olga", reason=_EDITED)


def _the_file_stays_marked_rejected(world: "Uc10World", _step: Step) -> bool:
    return _kept_rejected(world, "greta", "nadia")


def _nadia_applies_the_original(world: "Uc10World", _step: Step) -> bool:
    nadia = world.computers["nadia"]
    (upload,) = _uploads_of(world, world.forged_path)
    row = nadia.store.file_at(upload)
    applied = verdicts(world, "nadia", world.sent["edited"]) == {Verdict.COUNTS}
    return row is not None and row.state is FileState.ACCEPTED and applied


def _the_storage_damages_another_file(world: "Uc10World", _step: Step) -> bool:
    # Two bytes of file 0003 rot into bytes that no UTF-8 text holds, and its size changes. Greta's
    # computer holds its original, so it repairs the file at the exchange that finds it damaged.
    damaged = world.sent_paths[1]
    rotten = world.world.store.files[damaged].replace(b'"n":0', b'"n":\xff\xfe', 1)
    world.world.store.write_file(damaged, rotten)
    world.forged_path = damaged
    _exchange(world, "greta", "nadia")
    return True


def _no_computer_applies_the_damaged_file(world: "Uc10World", _step: Step) -> bool:
    return _kept_rejected(world, "greta", "nadia")


# E16: someone removes or forges the stamps of a record file ----------------------------------


def _olgas_file_0007_went_up_at_955(world: "Uc10World", _step: Step) -> bool:
    organisation(world, _at(9, 30), "olga")
    greta, olga = world.computers["greta"], world.computers["annotator"]
    world.computers["olga"] = olga
    world.sent["expert"] = [grant(greta, olga.author, Role.EXPERT, world.world.clock.now())]
    greta.synchronise(_REQUEST)
    # Olga's sign-up filled file 0001, so five files of one answer each fill 0002 to 0006.
    advance_to(world, _at(9, 49))
    for _ in range(5):
        _send(world, olga, *olga.append())
    world.sent["reviews"] = olga.append(30)
    world.forged_path = _send(world, olga)
    return True


def _greta_removes_olgas_expert_role(world: "Uc10World", _step: Step) -> bool:
    greta, olga = world.computers["greta"], world.computers["olga"]
    advance_to(world, _at(10, 0))
    (expert,) = world.sent["expert"]
    now = world.world.clock.now()
    grant(greta, olga.author, Role.EXPERT, now, removing=RecordId(expert.identifier))
    greta.synchronise(SynchronisationTrigger.URGENT_ACT)
    return True


def _someone_deletes_the_two_stamps(world: "Uc10World", _step: Step) -> bool:
    files = world.world.store.files
    world.world.store.write_file(world.forged_path, _with_stamps(files[world.forged_path], []))
    return True


def _olga_finds_the_copy_changed(world: "Uc10World", _step: Step) -> bool:
    _exchange(world, "olga", "greta", "nadia")
    return True


def _every_computer_counts_the_original_from_955(world: "Uc10World", _step: Step) -> bool:
    reviews = {record.identifier for record in world.sent["reviews"]}
    for name in ("greta", "nadia"):
        arrived = [a for a in world.computers[name].arrived() if a.record.identifier in reviews]
        if len(arrived) != len(reviews) or {(a.key.stamp, a.record.verdict) for a in arrived} != {
            (_at(9, 55), Verdict.COUNTS)
        }:
            return False
    return True


def _the_altered_copy_stays_rejected(world: "Uc10World", _step: Step) -> bool:
    return _kept_rejected(world, "greta", "nadia")


def _a_stamp_of_another_file_does_not_verify(world: "Uc10World", _step: Step) -> bool:
    olga = world.computers["olga"]
    world.sent["forged"] = olga.append()
    path = _send(world, olga)
    content = world.world.store.files[path]
    stamps = list(last_line_of(content).stamps)
    forged = json.loads(stamps[0])
    forged["response"] = "00" + forged["response"][2:]
    stamps[0] = json.dumps(forged)
    world.world.store.write_file(path, _with_stamps(content, stamps))
    world.forged_path = path
    _exchange(world, "greta", "nadia")
    return True


def _that_file_fails_its_checks(world: "Uc10World", _step: Step) -> bool:
    forged = {record.identifier for record in world.sent["forged"]}
    arrived = {
        arrival.record.identifier
        for name in ("greta", "nadia")
        for arrival in world.computers[name].arrived()
    }
    return _kept_rejected(world, "greta", "nadia", reason=_FORGED) and not forged & arrived


def _the_forged_file_stays_rejected(world: "Uc10World", _step: Step) -> bool:
    return _kept_rejected(world, "greta", "nadia", reason=_FORGED)


def _certum_leaves_the_list(_world: "Uc10World", step: Step) -> bool:
    return _pending(step, _DATED_NOTARIES)


# E17: someone copies a record file or a record back into the cloud store ----------------------


def _every_computer_holds_file_0003(world: "Uc10World", _step: Step) -> bool:
    organisation(world, _at(9, 0), "iker", shell_reacts=True)
    iker = world.computers["annotator"]
    _send(world, iker, *iker.append())
    world.sent["monday"] = iker.append(18)
    world.sent_paths = (_send(world, iker),)
    _exchange(world, "greta", "nadia")
    return True


def _someone_copies_file_0003_back_on_friday(world: "Uc10World", _step: Step) -> bool:
    (original,) = world.sent_paths
    advance_to(world, _at(10, 0, _FRIDAY))
    key_and_number = original.rsplit("/", 1)[1].split("-", 1)[1]
    copy = f"shared/records/{_FRIDAY:%Y-%m-%d}/100000-{key_and_number}"
    world.world.store.write_file(copy, world.world.store.files[original])
    world.forged_path = copy
    _exchange(world, "greta", "nadia")
    return True


def _every_computer_finds_it_holds_the_file(world: "Uc10World", _step: Step) -> bool:
    rows = [world.computers[name].store.file_at(world.forged_path) for name in ("greta", "nadia")]
    return all(row is not None and row.state is FileState.REPEATED for row in rows)


def _no_computer_applies_it_again(world: "Uc10World", _step: Step) -> bool:
    monday = {record.identifier for record in world.sent["monday"]}
    for name in ("greta", "nadia"):
        arrived = [a.record.identifier for a in world.computers[name].arrived()]
        if sorted(i for i in arrived if i in monday) != sorted(monday):
            return False
    return True


def _the_copy_is_kept_repeated(world: "Uc10World", _step: Step) -> bool:
    row = world.computers["nadia"].store.file_at(world.forged_path)
    return (
        world.forged_path in world.world.store.files
        and row is not None
        and (row.reason == _REPEATED)
    )


def _a_copied_record_reuses_an_identifier(world: "Uc10World", _step: Step) -> bool:
    nadia = world.computers["nadia"]
    first = world.sent["monday"][0]
    reuse = nadia.record("Answer", n=99).model_copy(update={"identifier": first.identifier})
    world.sent["reused"] = [first]
    world.sent_paths = (*world.sent_paths, _send(world, nadia, reuse))
    _exchange(world, "greta")
    return True


def _the_earliest_copy_counts(world: "Uc10World", _step: Step) -> bool:
    (first,) = world.sent["reused"]
    counted = [
        arrival.record
        for arrival in world.computers["greta"].arrived()
        if arrival.record.identifier == first.identifier and arrival.reused is None
    ]
    return [(record.verdict, record.body) for record in counted] == [(Verdict.COUNTS, first.body)]


def _the_other_copy_is_kept_as_reused(world: "Uc10World", _step: Step) -> bool:
    (first,) = world.sent["reused"]
    reused = [
        arrival
        for arrival in world.computers["greta"].arrived()
        if arrival.record.identifier == first.identifier and arrival.reused is not None
    ]
    return len(reused) == 1 and reused[0].record.body == {"n": 99}


def _the_reused_identifier_notice(world: "Uc10World", _step: Step) -> bool:
    # The notice names the identifier, the file whose copy counts and the file whose copy is kept
    # as reused, so Greta can find both (UC-10 E17.2, D-583).
    (first,) = world.sent["reused"]
    original, reusing = world.sent_paths
    named = {"identifier": str(first.identifier), "counted_in": original, "kept_in": reusing}
    return [json.loads(text) for text in _texts(world, NoticeKind.REUSED_IDENTIFIER)] == [named]


def _someone_copies_back_a_blanked_original(_world: "Uc10World", step: Step) -> bool:
    return _pending(step, _RESTRICTION_TASK)


# E22: someone copies a file of the coordinators' folder into the shared folder ----------------


def _gretas_file_0012_holds_three_positions(world: "Uc10World", _step: Step) -> bool:
    plan = FolderList((SHARED, THIRD, COORDINATORS))
    organisation(world, _at(9, 0), "iker", greta_reads=plan, shell_reacts=True)
    greta = world.computers["greta"]
    # The deployments' positions go to the coordinators' folder, whose series of Greta's key
    # starts at 0001, so eleven files of one position each come before file 0012 (D-354).
    for _ in range(11):
        _send(world, greta, greta.record(_POSITIONS, n=0))
    world.sent["positions"] = [greta.record(_POSITIONS, n=n) for n in range(3)]
    world.sent_paths = (_send(world, greta, *world.sent["positions"]),)
    return True


def _someone_copies_file_0012_into_the_shared_folder(world: "Uc10World", _step: Step) -> bool:
    (original,) = world.sent_paths
    copy = original.replace("coordinators/", "shared/", 1)
    world.world.store.write_file(copy, world.world.store.files[original])
    world.forged_path = copy
    # Nadia's computer takes the copy before Greta's removes it, and deletes its own copy at its
    # next exchange; Greta's computer reads its own record of the removal at its next one (E22.1).
    _exchange(world, "nadia", "greta", "nadia", "greta")
    return True


def _removal_of(world: "Uc10World") -> dict[str, object] | None:
    removals = [
        arrival.record.body
        for arrival in world.computers["greta"].arrived()
        if arrival.record.type == MISPLACED_COPY_REMOVAL
    ]
    return dict(removals[0]) if len(removals) == 1 else None


def _no_computer_applies_the_copy(world: "Uc10World", _step: Step) -> bool:
    positions = {record.identifier for record in world.sent["positions"]}
    arrived = {arrival.record.identifier for arrival in world.computers["nadia"].arrived()}
    removal = _removal_of(world)
    return not positions & arrived and removal is not None and removal["folder"] == "coordinators"


def _greta_removes_the_copy_at_once(world: "Uc10World", _step: Step) -> bool:
    removal = _removal_of(world)
    return (
        world.forged_path not in world.world.store.files
        and removal is not None
        and removal["found_in"] == FolderKind.SHARED_FOLDER.value
        and removal["number"] == 12
    )


def _every_coordinator_hears_what_was_removed(world: "Uc10World", _step: Step) -> bool:
    # Greta is the one coordinator in force, and her notice names the file by its key, folder and
    # number beside the folder where the copy lay (UC-10 E22.1).
    greta = world.computers["greta"]
    removed = [json.loads(text) for text in _texts(world, NoticeKind.COPY_REMOVED)]
    return [
        (body["computer_key"], body["folder"], body["number"], body["found_in"]) for body in removed
    ] == [(greta.key, "coordinators", 12, FolderKind.SHARED_FOLDER.value)]


def _every_computer_deletes_its_copy(world: "Uc10World", _step: Step) -> bool:
    return world.computers["nadia"].store.file_at(world.forged_path) is None


def _the_coordinators_open_a_restricted_field(_world: "Uc10World", step: Step) -> bool:
    return _pending(step, _RESTRICTION_TASK)


def _pending(step: Step, waits_for: str) -> NoReturn:
    pytest.skip(f"pending: the step «{step.text}» of UC-10 {step.flow} waits for {waits_for}")


GIVEN: Final[Mapping[str, Handler]] = {
    "Olga's computer received Iker's file 0004 at 10:56": _olga_received_file_0004_at_1056,
    "Nadia's computer has not received file 0004": _nadia_has_not_received_file_0004,
    "Olga's file 0007, with her 30 reviews, went up at 9:55 with both stamps": (
        _olgas_file_0007_went_up_at_955
    ),
    "at 10:00 Greta, a coordinator, removes Olga's expert role": _greta_removes_olgas_expert_role,
    "in 2027 Certum ends its free service, and PACHA 1.3 drops it from the list for new stamps": (
        _certum_leaves_the_list
    ),
    "every computer holds Iker's file 0003, with his 18 answers of Monday": (
        _every_computer_holds_file_0003
    ),
    "Greta's file 0012 in the coordinators' folder holds the exact coordinates of three new "
    "deployments": _gretas_file_0012_holds_three_positions,
    "the coordinators opened a restricted field to experts and specialists, whose values sit in "
    "the third folder": _the_coordinators_open_a_restricted_field,
}
WHEN: Final[Mapping[str, Handler]] = {
    "someone opens file 0004 in Drive and changes Cervicabra to Venado": (
        _someone_changes_cervicabra_to_venado
    ),
    "the storage itself damages another of Iker's files": _the_storage_damages_another_file,
    "someone deletes the two stamps from the file's last line": _someone_deletes_the_two_stamps,
    "Olga's computer finds at its next exchange that the store's copy no longer matches its own": (
        _olga_finds_the_copy_changed
    ),
    "a stamp of another of Olga's files does not verify against its notary's certificate": (
        _a_stamp_of_another_file_does_not_verify
    ),
    "on Friday someone copies file 0003 back into the store": (
        _someone_copies_file_0003_back_on_friday
    ),
    "a record in another copied file carries an identifier already used with other content": (
        _a_copied_record_reuses_an_identifier
    ),
    "on Saturday someone copies back the original of one of Iker's files whose «Madriguera» "
    "answer Greta blanked": _someone_copies_back_a_blanked_original,
    "someone copies file 0012 into the shared folder": (
        _someone_copies_file_0012_into_the_shared_folder
    ),
}
THEN: Final[Mapping[str, Handler]] = {
    "PACHA tells Greta, a coordinator": _greta_is_told,
    "PACHA tells Greta": _greta_hears_of_the_tampered_file,
    "the changed record no longer matches its own fingerprint, so no computer applies the file": (
        _no_computer_applies_the_edited_file
    ),
    "the file stays in the folder, marked rejected with the reason": (
        _the_file_stays_marked_rejected
    ),
    "Olga's computer uploads the original again": _the_original_goes_up_again,
    "Nadia's computer receives the original, checks it and applies it": (
        _nadia_applies_the_original
    ),
    "no computer applies the damaged file, which stays in the folder, marked rejected with the "
    "reason": _no_computer_applies_the_damaged_file,
    "the first computer that holds the file's original uploads it again": (
        _the_original_goes_up_again
    ),
    "every computer counts the original from its stamps, 9:55": (
        _every_computer_counts_the_original_from_955
    ),
    "the altered copy stays, marked rejected": _the_altered_copy_stays_rejected,
    "that file fails its checks, so no computer applies it": _that_file_fails_its_checks,
    "that file stays in the folder, marked rejected with the reason": (
        _the_forged_file_stays_rejected
    ),
    "every computer finds that it already holds file 0003 of Iker's key, byte for byte": (
        _every_computer_finds_it_holds_the_file
    ),
    "no computer applies it again": _no_computer_applies_it_again,
    "the copy is kept, marked repeated": _the_copy_is_kept_repeated,
    "the copy of that record with the earliest stamp counts": _the_earliest_copy_counts,
    "the other copy is kept, marked as a reused identifier": _the_other_copy_is_kept_as_reused,
    "no computer applies the copy from there, since its first line names the coordinators' "
    "folder": _no_computer_applies_the_copy,
    "Greta's computer, the first coordinator's computer to find the copy, removes it at once from "
    "the shared folder": _greta_removes_the_copy_at_once,
    "PACHA tells every coordinator what it removed and from where": (
        _every_coordinator_hears_what_was_removed
    ),
    "every computer that took the copy deletes its own": _every_computer_deletes_its_copy,
}
