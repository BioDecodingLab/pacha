"""A version of the consensus rule that a coordinator is setting and has not signed (UC-37 main.2).

The rule page judges every field as if the version being set arrived now, since a signed version
judges every answer again on arrival (D-694). The judge reads the versions of the rule and the
calibrations in one line of arrivals (D-731), so this version takes its place after every arrival
and reads the calibration in force, as a signed version would.

Example: version 7 arrived with a notary stamp two seconds after this computer's clock. The
version being set still comes after version 7, because the coordinator sets its values over it.
"""

from collections.abc import Mapping
from dataclasses import dataclass, replace

from pacha.annotation.consensus.calibrated import VersionArrival, Weights
from pacha.annotation.consensus.judgement import RuleVersion, RuleVersions
from pacha.annotation.consensus.taxa import Placement, SpeciesList
from pacha.shared_kernel.identifiers import ObservationFieldId
from pacha.shared_kernel.values import ArrivalKey


@dataclass(frozen=True)
class ProposedVersion:
    """A version being set, with the arrival that the preview gives it.

    Attributes:
        version: The values being set, the species they mark sensitive and the accepted ranks.
        weights: The weights of an animal and a blank answer being set, which turn the
            calibration in force into points (D-731).
        arrival: The trusted time, with the highest record identifier, so the version follows
            every record that arrived at that instant (D-1091).
        placement: The species group in which the version being set places each species (A67).
        agreeing_answers: The agreeing answers that the version sets on each restricted field it
            names (A114, D-955). A field that it leaves out keeps the number in force.
    """

    version: RuleVersion
    weights: Weights
    arrival: ArrivalKey
    placement: Placement
    agreeing_answers: Mapping[ObservationFieldId, int]

    def arriving_after(self, line: RuleVersions, species: SpeciesList | None) -> VersionArrival:
        """Place the version after every version and calibration that arrived.

        Args:
            line: The versions in force at each arrival, the calibrations' arrivals included.
            species: The species list of a field that votes at every rank, or None.

        Returns:
            The version with an arrival that the order of every computer puts last.
        """
        # A notary may stamp a version or a calibration after this computer's clock. The
        # coordinator sets these values over what is in force, so the version being set takes
        # the latest of the stamps and still comes last in the shared order (D-694, D-1091).
        stamp = max([self.arrival.stamp, *(key.stamp for key, _ in line.later)])
        last = ArrivalKey(stamp, self.arrival.record)
        version = replace(
            self.version, species=None if species is None else species.placed_in(self.placement)
        )
        return VersionArrival(last, version, self.weights, self.arrival.record, self.placement)
