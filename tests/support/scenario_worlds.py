"""What the scenario bindings of the review acts share: a digest, a refusal and a shell.

Each binding opens a world of its own (tests/acceptance/steps/scenario.py). The digest is what its
``snapshot`` returns, the refusal is what its steps raise for a text that it does not know, and
the shell is the Desktop shell that a step reads a notice from.
"""

import hashlib
import re
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import NoReturn, Self

from pacha.desktop_shell.kept_acts import KeptActsReading
from pacha.desktop_shell.subscriber import DesktopShellSubscriber
from pacha.shared_kernel.dtos import Notice
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import AssignmentId, PersonId
from tests.acceptance.steps.scenario import Keyword, Step
from tests.support.annotation import PartitionWorld
from tests.support.desktop_shell import ShellSetup, shell_in
from tests.support.notice_audience import FakeAudience


def digest_of(world: PartitionWorld) -> bytes:
    """Digest the module's file and the three things that the world's fakes kept.

    Args:
        world: The wired module.

    Returns:
        A digest that changes when a step changes the file, writes a record or lands one.
    """
    digest = hashlib.sha256(str(database_digest(world.own.connection)).encode())
    for kept in (world.outbox.appended, world.history.arrivals):
        digest.update(f"|{len(kept)}".encode())
    return digest.digest()


def unknown_step(use_case: str, step: Step) -> NoReturn:
    """Refuse a step whose text the binding of a use case does not know.

    Args:
        use_case: The use case, such as UC-19.
        step: The step.

    Raises:
        AssertionError: Always, naming the step.
    """
    message = f"the binding of {use_case} has no {step.keyword.value} step «{step.text}»"
    raise AssertionError(message)


@dataclass
class ShellBeside:
    """The Desktop shell wired to an Annotation world, so that a step reads a person's notices.

    The shell subscribes to the world's bus, so a record that lands in Annotation reaches the
    shell as it does in PACHA (D-1056), and ``list_notices`` then answers from the shell's file.

    Attributes:
        shell: The shell's own file and service, in a folder of its own.
        audience: What the other modules tell the shell about who a notice goes to.
    """

    shell: ShellSetup
    audience: FakeAudience

    @classmethod
    @contextmanager
    def beside(
        cls, world: PartitionWorld, folder: Path, *, kept: KeptActsReading | None = None
    ) -> Iterator[Self]:
        """Open the shell's file in a folder and subscribe the shell to the world's bus.

        Args:
            world: The Annotation world.
            folder: A folder for the shell's file, apart from the world's own.
            kept: Which refused acts a coordinator may count; none when None.

        Yields:
            The shell, closed at the end of the block.
        """
        folder.mkdir(parents=True, exist_ok=True)
        with shell_in(folder) as shell:
            audience = FakeAudience()
            subscriber = DesktopShellSubscriber(shell.own, audience, kept=kept)
            world.bus.subscribe(subscriber.subscriber)
            yield cls(shell, audience)

    def issued_by(self, escalation: AssignmentId, expert: PersonId) -> None:
        """Say which expert issued an escalation, as Annotation's view would.

        Args:
            escalation: The escalation.
            expert: The expert who issued it.
        """
        self.audience.escalations[escalation] = expert

    def notices_of(self, person: PersonId) -> list[Notice]:
        """List the person's notices through the shell's operation, as her screen reads them."""
        return self.shell.service.list_notices(person, None)


def run_bound_step[F](
    steps: Sequence[tuple[Keyword, re.Pattern[str], Callable[[F, re.Match[str]], None]]],
    flow: F,
    keyword: Keyword,
    step: Step,
) -> bool:
    """Perform the step with the handler whose keyword and pattern match it, if one does.

    A flow that joins two modules binds its own steps and leaves the shared ones, such as a
    background step, to the world that holds it.

    Args:
        steps: One row per bound step: its keyword, the pattern that matches its whole text, and
            the method of the flow that performs it.
        flow: The flow, which each method takes first.
        keyword: Whether the step arranges, acts or reads.
        step: The step.

    Returns:
        False when no row binds the step.
    """
    for registered, pattern, method in steps:
        found = pattern.fullmatch(step.text)
        if registered is keyword and found is not None:
            method(flow, found)
            return True
    return False
