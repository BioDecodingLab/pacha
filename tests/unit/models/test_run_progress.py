"""The sequences that a run finished, as the line and its journal count them (UC-33 main.4)."""

import dataclasses
from pathlib import Path
from typing import TYPE_CHECKING

from pacha.models.run_estimates import LineStanding
from pacha.models.worker_messages import Detected, Ended, JobOutcome
from pacha.shared_kernel.dtos import RecomputeSettings
from tests.support.inference import current_detector, interrupt
from tests.support.models import PRACTITIONER, ModelsWorld
from tests.support.run_line import (
    current_model,
    detect,
    end,
    journal_of,
    start_over,
    start_runs,
    task_of,
)

if TYPE_CHECKING:
    from pacha.shared_kernel.identifiers import MediaId


def test_a_sequence_is_finished_once_the_worker_finished_every_medium_of_it(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        (run,) = start_runs(world, [2])
        (sheet,) = world.worker.submitted
        counts = [world.runs.sequences_done(run)]
        for path in sheet.media_paths:
            world.runs.receive(Detected(subject=sheet.subject, medium=path, boxes=()))
            world.runs.deliver()
            counts.append(world.runs.sequences_done(run))

        assert counts == [0, 0, 1]


def test_a_run_counts_a_sequence_as_finished_without_its_left_out_media(tmp_path: Path) -> None:
    aside: set[MediaId] = set()
    with ModelsWorld.open(tmp_path) as world:
        current_detector(world)
        world.line_ports = dataclasses.replace(world.line_ports, left_out=lambda _sequences: aside)
        world.restart()
        world.runs.start_owed()
        card = world.import_card([2, 1])
        of_two, of_one = (card.media[sequence] for sequence in card.sequences)
        aside.add(of_two[0])
        run = start_over(world, card)
        (sheet,) = world.worker.submitted
        detect(world, sheet, 2)
        at_work = world.runs.sequences_done(run)
        interrupt(world, run)
        world.restart()
        cut = world.runs.sequences_done(run)
        # A result that the journal holds stays counted when its medium is left out since.
        aside.update(of_one)
        world.restart()
        since = world.runs.sequences_done(run)

        assert (len(sheet.media_paths), at_work, cut, since) == (2, 2, 2, 2)


def test_the_standing_of_a_run_tells_its_task_its_media_and_how_many_are_finished(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        current_detector(world)
        world.runs.start_owed()
        card = world.import_card([2])
        run = start_over(world, card)
        (sheet,) = world.worker.submitted
        detect(world, sheet, 1)
        at_work = LineStanding(
            run=run,
            detector=current_model(world),
            media=2,
            done=1,
            task=task_of(world, run).task,
            works=True,
            quick=False,
        )
        assert world.runs.standings() == [at_work]
        end(world, sheet)

        world.service.recompute_proposals(
            PRACTITIONER,
            card.sequences[0],
            RecomputeSettings(detection_threshold=None, brighter_copy=False),
        )

        (recompute,) = world.runs.standings()
        assert (recompute.media, recompute.done, recompute.quick) == (2, 0, True)


def test_the_standings_list_the_run_at_work_first_and_leave_out_a_run_that_ended(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        first, second = start_runs(world, [1], [1])
        standings = world.runs.standings()
        assert [(found.run, found.works) for found in standings] == [(first, True), (second, False)]
        (sheet,) = world.worker.submitted

        world.runs.receive(Ended(subject=sheet.subject, outcome=JobOutcome.FINISHED))
        world.runs.deliver()

        assert [found.run for found in world.runs.standings()] == [second]


def test_a_run_at_work_counts_its_finished_sequences_from_memory(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        (run,) = start_runs(world, [1, 1])
        (sheet,) = world.worker.submitted
        detect(world, sheet, 1)
        # A full disk may refuse a line of the journal, and the run still counts its result.
        journal_of(world, run).unlink()

        assert world.runs.sequences_done(run) == 1


def test_an_interrupted_run_counts_its_finished_sequences_from_its_journal(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        (run,) = start_runs(world, [1, 1, 1])
        (sheet,) = world.worker.submitted
        detect(world, sheet, 2)
        interrupt(world, run)
        world.restart()

        assert world.runs.sequences_done(run) == 2
        # A journal that grew is read again, and one that is gone counts nothing.
        with journal_of(world, run).open("ab") as journal:
            journal.write(b"\n")
        assert world.runs.sequences_done(run) == 2
        journal_of(world, run).unlink()
        assert world.runs.sequences_done(run) == 0


def test_a_medium_whose_copy_left_the_store_keeps_no_sequence_unfinished(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        (run,) = start_runs(world, [2])
        (sheet,) = world.worker.submitted
        detect(world, sheet, 1)
        interrupt(world, run)
        world.restart()
        assert world.runs.sequences_done(run) == 0

        sheet.media_paths[1].unlink()
        with journal_of(world, run).open("ab") as journal:
            journal.write(b"\n")

        assert world.runs.sequences_done(run) == 1
