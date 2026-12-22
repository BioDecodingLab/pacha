"""The rules that read what the models' runs left for the sequences (UC-14 V13, UC-20 E3).

A run covers the sequences it classified and proposes values for some of them. A sequence that
no run covered has no result, and a covered sequence where the detector drew no box has a result
that is empty. The two cases differ for the person, who reruns the first and trusts the second
(UC-14 V13.1). Each rule reads only its arguments, so a test checks it without a file (C15 of
D-1066).
"""

from collections.abc import Collection, Iterable, Mapping

from pacha.models.ports import SequenceFacts
from pacha.shared_kernel.dtos import CardModelResult, SequenceLabel
from pacha.shared_kernel.identifiers import ModelId, SequenceId


def lacking_usual_result(
    facts: Iterable[SequenceFacts], usual: Mapping[ModelId, frozenset[SequenceId]]
) -> list[SequenceFacts]:
    """Keep the sequences that lack the usual result of at least one current model (D-835).

    With no current model, no sequence lacks a result, since there is no model to run.

    Args:
        facts: The sequences of the scope.
        usual: The sequences that carry the usual result of each current model.

    Returns:
        The sequences that some current model has not covered, in the order given.
    """
    return [
        found for found in facts if any(found.sequence not in covered for covered in usual.values())
    ]


def card_result(
    card_sequences: Collection[SequenceId],
    covered: frozenset[SequenceId],
    labels: Iterable[SequenceLabel],
) -> CardModelResult:
    """Sort what the runs over a card proposed, and name the sequences that have nothing.

    Args:
        card_sequences: Every sequence of the card.
        covered: The sequences that a finished run over the card covered.
        labels: The proposals of those runs, each marked with whether its model automates the
            category.

    Returns:
        The proposals that the model automates, the proposals that it does not, the sequences
        that no run covered, and the covered sequences where the detector drew no box.
    """
    ordered = sorted(
        labels, key=lambda label: (str(label.sequence), label.model, label.scientific_name)
    )
    labelled = {label.sequence for label in ordered}
    return CardModelResult(
        labelled_sequences=tuple(label for label in ordered if label.automated),
        listed_apart=tuple(label for label in ordered if not label.automated),
        without_result=tuple(sorted(set(card_sequences) - covered, key=str)),
        detector_found_nothing=tuple(sorted(covered - labelled, key=str)),
    )
