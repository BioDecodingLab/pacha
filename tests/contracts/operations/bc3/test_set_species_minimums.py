"""The contract tests of set_species_minimums, an operation of Models.

The expert raises, for one or more species, the minimum of test tracks that the F1 drop needs to
judge a category; PACHA creates a new, signed version for each. The generator tools/contract_tests
wrote this file from the operation's design contract, so a change of the contract reaches the file
only through the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models import errors
from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="set_species_minimums",
    query=False,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists (UC-25 pre).",
            ocl="PeopleView[expert]->notEmpty()",
            param="expert",
        ),
        Clause.precondition(
            "P2",
            (
                "Every species named exists, and each minimum is higher than the one in force "
                "(UC-25 V6.1)."
            ),
            ocl=(
                "minimums->forAll(m | SpeciesView[m.species]->notEmpty() and m.minimum > "
                "minimumInForce(m.species))"
            ),
            param="minimums",
        ),
        Clause.exception(
            "X1",
            errors.SignerRoleNotAllowed,
            "The person who signs holds no expert role in force (UC-25 V6.2, D-190).",
            ocl=(
                "not PeopleView[expert].rolesInForce->exists(r | r = #Expert) IMPLIES raise "
                "SignerRoleNotAllowed"
            ),
        ),
        Clause.postcondition(
            "Q1",
            "One new target version exists for each species she raised.",
            ocl="minimums->forAll(m | m.new_minimum.new_instance_of(AcceptanceTarget))",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The version is a minimum of test tracks for the F1 test.",
            ocl="new_minimum^set_kind(#MinimumTestTracksForF1)",
            guard=None,
        ),
        Clause.postcondition(
            "Q3",
            "The version keeps the minimum she set.",
            ocl="new_minimum^set_line(m.minimum)",
            guard=None,
        ),
        Clause.postcondition(
            "Q4",
            "The version records when she signed it.",
            ocl="new_minimum^set_signedAt(TrustedClock.now())",
            guard=None,
        ),
        Clause.postcondition(
            "Q5",
            "The version belongs to the organisation.",
            ocl="new_minimum^add_organisation(OrganisationView.current)",
            guard=None,
        ),
        Clause.postcondition(
            "Q6",
            "The version names the expert who signed it.",
            ocl="new_minimum^add_signedBy(expert)",
            guard=None,
        ),
        Clause.postcondition(
            "Q7",
            "The version names its species.",
            ocl="new_minimum^add_species(SpeciesView[m.species])",
            guard=None,
        ),
        Clause.postcondition(
            "Q8",
            "The version replaces the minimum of the species in force.",
            ocl="new_minimum^add_replaces(minimumsInForce->any(t | t.species = m.species))",
            guard="a minimum of the species was in force",
        ),
    ),
)

TestContract = CONTRACT.tests()
