"""The scenario binding of UC-45, Converse on a sequence.

V5 cites a photo in a message, and E4 refuses a moment outside a clip. For these two flows the
world joins two modules that never share a file: Media, which holds the sequence's media and builds
each reference, and Annotation, which keeps the message that carries it (D-1057). The binding reads
the reference from Media's service and hands it to Annotation's draft, as the window does.

The flows that read a conversation run in uc_45_flows. A flow that needs what no merged task has
built, and a flow of another task, report pending at their first step.
"""

import datetime as dt
import hashlib
import re
import uuid
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import Final

import pytest

from pacha.media.tables import CardMediumRow, MediaRow
from pacha.shared_kernel.dtos import MediaReference, MediaSummary, MessageDraft
from pacha.shared_kernel.enumerations import MediaKind
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import MediaId, SequenceId
from tests.acceptance.steps.scenario import PENDING, Step
from tests.scenario_bindings.annotation.uc_45_flows import ConversationFlows
from tests.support.annotation import PartitionWorld
from tests.support.conversation import ConversationScene
from tests.support.media_world import MediaWorld, burst, local

_REFERENCE_FLOWS: Final = frozenset({"V5", "E4"})
_CONVERSATION_FLOWS: Final = frozenset(
    {"main", "V2", "V3", "V4", "V6", "V8", "E1", "E3", "E5", "E6"}
)

_WAITS: Final[Mapping[str, str]] = {
    "V1": "a task that lists a person's unread messages and tells the person that a message names",
    "V7": "a task that backs up the record files and drops an erased text from them",
    "V9": "a task that files a message on a restricted field in the third folder",
    "E2": "a task that counts a record from the list of records not counted",
}
"""What the flows wait for that need an operation or a rule that no merged task has built."""

_CARD: Final = "/cards/RIO03_R1"
_CLIP_SECONDS: Final = 15
_MICROSECONDS: Final = 1_000_000


class ReferenceWorld:
    """Media with the sequence's media, and Annotation with the conversation about its field."""

    def __init__(self, media: MediaWorld, scene: ConversationScene) -> None:
        """Keep both worlds, and what the last steps showed."""
        self.media = media
        self.scene = scene
        self.reference: MediaReference | None = None
        self.refusal: InvalidInputError | None = None
        self.sequence = SequenceId(uuid.uuid4())
        self.photos: list[MediaId] = []
        self.clip: MediaId | None = None

    def given(self, step: Step) -> None:
        """Arrange the sequence's media, or accept a Given that the scene already holds."""
        if re.search(r"holds three photos and a clip that lasts 15 seconds$", step.text):
            self._import_sequence(clip=True)
        elif re.search(r"has answered the species of sequence", step.text):
            self._import_sequence(clip=False)
        else:
            message = f"the binding of UC-45 has no Given for «{step.text}»"
            raise AssertionError(message)

    def _import_sequence(self, *, clip: bool) -> None:
        """Import four files that one burst took, and make the last one a clip when asked."""
        media = self.media
        files = burst(local(2025, 10, 5, 10, 0), [2, 3, 4])
        media.source.add_card(_CARD, files)
        media.import_card(_CARD)
        with media.own.bound():
            rows = CardMediumRow.select().order_by(CardMediumRow.timestamp)
            # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
            found = list(rows)
            self.sequence = SequenceId(uuid.UUID(found[0].sequence))
            last = found[-1]
            if clip:
                # The import reads a clip's length from its container; the row says it directly.
                MediaRow.update(kind=MediaKind.CLIP.value).where(MediaRow.id == last.id).execute()
                CardMediumRow.update(duration=_CLIP_SECONDS * _MICROSECONDS).where(
                    CardMediumRow.id == last.id
                ).execute()
            self.photos = [MediaId(uuid.UUID(row.id)) for row in found[: 3 if clip else 4]]
            self.clip = MediaId(uuid.UUID(last.id)) if clip else None
        ordered = tuple(MediaId(uuid.UUID(row.id)) for row in found)
        self.scene.world.media.orders[self.scene.sequence] = ordered

    def when(self, step: Step) -> None:
        """Act as the step says, through the services of both modules."""
        for pattern, act in self._whens():
            if re.search(pattern, step.text) is not None:
                act()
                return
        message = f"the binding of UC-45 has no When for «{step.text}»"
        raise AssertionError(message)

    def _whens(self) -> list[tuple[str, Callable[[], object]]]:
        return [
            (r"writes \"look at the trunk here\" about the species and cites photo 2", self._cite),
            (r"^Irene opens the reference$", self._open_reference),
            (r"cites the clip of RIO03_R1-0412 at 0:21$", self._cite_outside),
            (r"^Celia cites 0:07$", self._cite_inside),
        ]

    def _reference_to(self, medium: MediaId, instant: dt.timedelta | None) -> MediaReference:
        return self.media.service.get_media_reference(
            self.scene.coordinator, self.sequence, medium, instant
        )

    def _write(self, reference: MediaReference) -> None:
        draft = MessageDraft(
            sequence=self.scene.sequence,
            field=self.scene.field,
            text="look at the trunk here",
            addressed_to=None,
            reply_to=None,
            reference=reference,
        )
        self.scene.world.service.write_message(self.scene.coordinator, draft)

    def _cite(self) -> None:
        self.reference = self._reference_to(self.photos[1], None)
        self._write(self.reference)

    def _open_reference(self) -> None:
        assert self.reference is not None, "the message carries a reference"
        self.reference = self._reference_to(self.reference.medium, self.reference.instant)

    def _cite_outside(self) -> None:
        assert self.clip is not None, "the sequence holds a clip"
        try:
            self._reference_to(self.clip, dt.timedelta(seconds=21))
        except InvalidInputError as refused:
            self.refusal = refused

    def _cite_inside(self) -> None:
        assert self.clip is not None, "the sequence holds a clip"
        self.reference = self._reference_to(self.clip, dt.timedelta(seconds=7))
        self._write(self.reference)

    def then(self, step: Step) -> bool:
        """Tell whether the step's claim holds, reading through the queries."""
        for pattern, claim in self._thens():
            if re.search(pattern, step.text) is not None:
                return claim()
        message = f"the binding of UC-45 has no Then for «{step.text}»"
        raise AssertionError(message)

    def _thens(self) -> list[tuple[str, Callable[[], bool]]]:
        return [
            (r"^PACHA adds the reference to her message$", self._reference_is_kept),
            (r"^the sequence opens at photo 2$", self._opens_at_photo_two),
            (
                r"^PACHA says that the sequence holds three photos and a clip of 15 seconds",
                self._lists,
            ),
        ]

    def _reference_is_kept(self) -> bool:
        assert self.reference is not None
        kept = self.scene.world.service.get_last_message(
            self.scene.coordinator, self.scene.sequence
        )
        return kept.reference == self.reference

    def _opens_at_photo_two(self) -> bool:
        return (
            self.reference is not None
            and self.reference.medium == self.photos[1]
            and self.reference.instant is None
        )

    def _lists(self) -> bool:
        """The list names the three photos and the clip, whose length bounds the moment."""
        listed: list[MediaSummary] = self.media.service.list_sequence_media(
            self.scene.coordinator, self.sequence
        )
        clips = [item for item in listed if item.kind is MediaKind.CLIP]
        return (
            self.refusal is not None
            and len(listed) == len(clips) + 3
            and [item.duration for item in clips] == [dt.timedelta(seconds=_CLIP_SECONDS)]
        )

    def snapshot(self) -> bytes:
        """Digest the files of both modules and the records that Annotation received."""
        world = self.scene.world
        digest = hashlib.sha256(self.media.snapshot())
        digest.update(str(database_digest(world.own.connection)).encode())
        digest.update(f"{len(world.outbox.appended)}:{len(world.history.arrivals)}".encode())
        return digest.digest()


class Uc45World:
    """The world of one scenario, which its first step gives to the binding of its flow."""

    def __init__(self, reference: ReferenceWorld, conversation: ConversationFlows) -> None:
        """Keep the two bindings, which share one Annotation world."""
        self._reference = reference
        self._conversation = conversation
        self._chosen: ReferenceWorld | ConversationFlows = conversation

    def given(self, step: Step) -> None:
        """Choose the binding of the step's flow and hand it the step, or report pending."""
        if step.flow in _WAITS:
            pytest.skip(f"{PENDING} UC-45 {step.flow} waits for {_WAITS[step.flow]}")
        if step.flow in _REFERENCE_FLOWS:
            self._chosen = self._reference
        elif step.flow not in _CONVERSATION_FLOWS:
            pytest.skip(f"{PENDING} UC-45 {step.flow} waits for the task that binds it")
        self._chosen.given(step)

    def when(self, step: Step) -> None:
        """Hand a When to the flow's binding."""
        self._chosen.when(step)

    def then(self, step: Step) -> bool:
        """Hand a Then to the flow's binding."""
        return self._chosen.then(step)

    def snapshot(self) -> bytes:
        """Digest both modules, which holds every file that either binding can change."""
        return self._reference.snapshot()


@contextmanager
def open_world(folder: Path) -> Iterator[Uc45World]:
    """Open both worlds, each in a folder of its own."""
    with (
        MediaWorld.open(folder / "media") as media,
        PartitionWorld.open(folder / "annotation") as world,
    ):
        scene = ConversationScene.open(world)
        yield Uc45World(ReferenceWorld(media, scene), ConversationFlows(scene))
