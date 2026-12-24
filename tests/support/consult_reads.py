"""A fake of ConsultReads: the sequences, places and model mark that Consult sequences reads.

A test describes each sequence once, and every scope that names it reads the same description, as
the real views give the same sequence to every scope (D-1038).
"""

from collections.abc import Collection, Mapping
from dataclasses import dataclass, field

from pacha.annotation.consulting import SequenceDescription
from pacha.shared_kernel.dtos import ConsultScope, DeploymentView, InferenceScope, Position
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.identifiers import DeploymentId, SequenceId
from pacha.shared_kernel.views import CoveringRun


@dataclass
class FakeConsult:
    """Fakes Media's and the Field register's reads for Consult sequences.

    Attributes:
        covered: The sequences of each scope of a listing; a scope the test did not give is empty.
        requested: The sequences of each request to run models; one the test did not give is empty.
        descriptions: The description of each sequence.
        places: The place of each deployment; one the test did not give reads an invented place.
        untested: Whether the current model is marked untested.
        runs: The runs that listed each sequence, the oldest first; none unless the test gave one.
        follows_imports: Whether an import made now would start a run.
    """

    covered: dict[ConsultScope, frozenset[SequenceId]] = field(default_factory=dict)
    requested: dict[InferenceScope, frozenset[SequenceId]] = field(default_factory=dict)
    descriptions: dict[SequenceId, SequenceDescription] = field(default_factory=dict)
    places: dict[DeploymentId, DeploymentView] = field(default_factory=dict)
    untested: bool = False
    runs: dict[SequenceId, list[CoveringRun]] = field(default_factory=dict)
    follows_imports: bool = True

    def sequences_in_scope(self, scope: ConsultScope) -> frozenset[SequenceId]:
        """Give the sequences that the test said the scope covers.

        Args:
            scope: The scope.

        Returns:
            Its sequences.
        """
        return self.covered.get(scope, frozenset())

    def sequences_of_request(self, scope: InferenceScope) -> frozenset[SequenceId]:
        """Give the sequences that the test said the request covers.

        Args:
            scope: The scope of the request.

        Returns:
            Its sequences.
        """
        return self.requested.get(scope, frozenset())

    def describe(
        self, sequences: Collection[SequenceId]
    ) -> Mapping[SequenceId, SequenceDescription]:
        """Give the description of each sequence, as Media's view does.

        Args:
            sequences: The sequences.

        Returns:
            Their descriptions.

        Raises:
            UnknownIdentifierError: When the test described none for one of them.
        """
        missing = [sequence for sequence in sequences if sequence not in self.descriptions]
        if missing:
            message = f"no sequence has the identifier {min(map(str, missing))}"
            raise UnknownIdentifierError(message)
        return {sequence: self.descriptions[sequence] for sequence in sequences}

    def place_of(self, deployment: DeploymentId) -> DeploymentView:
        """Give the place of a deployment, or an invented one when the test gave none.

        Args:
            deployment: The deployment.

        Returns:
            Its place.
        """
        found = self.places.get(deployment)
        if found is not None:
            return found
        return DeploymentView(
            deployment=deployment,
            station=next(
                d.station for d in self.descriptions.values() if d.deployment == deployment
            ),
            camera=next(d.camera for d in self.descriptions.values() if d.deployment == deployment),
            locality_name="Valle invented",
            habitat_name="Bosque invented",
            height=2500.0,
            coordinates=Position(latitude=-0.5, longitude=-78.5),
        )

    def current_is_untested(self) -> bool:
        """Say whether the test marked the current model untested.

        Returns:
            The test's mark.
        """
        return self.untested

    def a_run_follows_an_import(self) -> bool:
        """Say whether the test left a run that follows an import.

        Returns:
            What the test set.
        """
        return self.follows_imports

    def runs_over(self, sequence: SequenceId) -> list[CoveringRun]:
        """Give the runs that the test said covered the sequence.

        Args:
            sequence: The sequence.

        Returns:
            Its runs, the oldest first.
        """
        return self.runs.get(sequence, [])
