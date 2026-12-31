"""The adapter of a person's assignments, which her record and the change of her status read.

The kernel's ``AssignmentView`` lists the assignments from Annotation's file, and only
Annotation's rules tell which sequences of one are still left for her. No module may import
another, so the local API, which lies above them all, asks Annotation's reads over its file,
opened read-only, as ``pending_work.py`` does for a person's home (D-1038, D-1057).
"""

from pacha.annotation.reviewing import is_only_expert_among
from pacha.annotation.sequences_left import sequences_left_of
from pacha.shared_kernel.dtos import AssignmentSummary
from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.views import AssignmentView, OwnerFile, PeopleView


def is_only_active_expert(person: PersonId, people: PeopleView) -> bool:
    """Tell whether a person is the only active expert of the organisation (UC-16 E9, D-782).

    She then also answers the doubts whose answers she showed as a coordinator. Her home and her
    record both ask here, so a change of this rule reaches the two at once. Only the holders of the
    expert role count, because no specialist or coordinator takes such a doubt from her.

    Args:
        person: The person.
        people: The view of the people, which names the active experts.

    Returns:
        True when she is an active expert and the organisation has no other.
    """
    experts = {each.person for each in people.active_holders(frozenset({Role.EXPERT}))}
    return is_only_expert_among(person, experts)


class PersonAssignments:
    """Serves Synchronisation and membership's reads of a person's assignments."""

    def __init__(self, annotation: OwnerFile, people: PeopleView) -> None:
        """Keep Annotation's file and the view of the people.

        Args:
            annotation: Annotation's file, which holds the assignments and the answers.
            people: The view of the people, which names the active experts.
        """
        self._annotation = annotation
        self._view = AssignmentView(annotation)
        self._people = people

    def open_of(self, person: PersonId) -> list[AssignmentSummary]:
        """List the assignments that are Issued or Being worked, as the kernel's view gives them.

        Args:
            person: The holder.

        Returns:
            Her open assignments, oldest issue first.
        """
        return self._view.open_of(person)

    def held_by(self, person: PersonId) -> list[AssignmentSummary]:
        """List every assignment that she holds or held, with what is left of each one she works.

        Her page shows how far an assignment went, such as «En curso · 12 %», from its count of
        sequences and those left (UC-36 main-retrieve.2).

        Args:
            person: The holder.

        Returns:
            Her assignments, newest issue first. ``sequences_left`` stays None for an assignment
            that ended or whose record has not arrived, and for an escalation.
        """
        is_only_expert = is_only_active_expert(person, self._people)
        with self._annotation.reading() as connection:
            left = sequences_left_of(connection, person, is_only_expert=is_only_expert)
        return [
            summary.model_copy(update={"sequences_left": left.get(summary.assignment)})
            for summary in self._view.held_by(person)
        ]
