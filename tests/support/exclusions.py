"""Answers that two people gave in two roles, for the exclusion of one person's expert answers.

The scene seeds four counted answers on a review batch's two sequences, since the tasks that
write answers have their own tests (UC-36 V12.3, D-914).
"""

from dataclasses import dataclass
from typing import Self

from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.identifiers import PersonId
from tests.support.annotation import PartitionWorld
from tests.support.review_answers import ReviewScene


@dataclass
class Exclusions:
    """Four counted answers: two of one expert, her annotator answer and another expert's.

    Attributes:
        scene: The review batch, whose sequences hold the answers.
        coordinator: The coordinator who excludes.
        person: The expert whose answers the coordinator excludes.
        other: Another expert, whose answer stays.
        hers: The identifiers of the two expert answers of ``person``.
        as_annotator: The identifier of her answer as an annotator.
        others: The identifier of the other expert's answer.
    """

    scene: ReviewScene
    coordinator: PersonId
    person: PersonId
    other: PersonId
    hers: tuple[str, str]
    as_annotator: str
    others: str

    @classmethod
    def seeded(cls, world: PartitionWorld) -> Self:
        """Take the review batch and seed the four answers with the role each was given in.

        Args:
            world: A fresh world.

        Returns:
            The scene.
        """
        scene = ReviewScene.take(world)
        person, other = scene.another_expert(), scene.another_expert()
        first, second = scene.offer.sequences
        field = scene.observation_field
        made = {
            "first": (scene.scene.seed_answer(person, first, field), Role.EXPERT),
            "second": (scene.scene.seed_answer(person, second, field), Role.EXPERT),
            "annotator": (scene.scene.seed_answer(person, first, field), Role.ANNOTATOR),
            "other": (scene.scene.seed_answer(other, second, field), Role.EXPERT),
        }
        with world.own.transaction() as connection:
            for identifier, role in made.values():
                connection.execute(
                    "UPDATE answer SET author_role = ? WHERE id = ?", (role.value, identifier)
                )
        return cls(
            scene,
            scene.another_expert(Role.COORDINATOR),
            person,
            other,
            (made["first"][0], made["second"][0]),
            made["annotator"][0],
            made["other"][0],
        )

    @property
    def world(self) -> PartitionWorld:
        """The wired module."""
        return self.scene.world
