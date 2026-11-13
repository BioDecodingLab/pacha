"""The contract tests of record_habitat, an operation of FieldRegister.

The coordinator records the habitat of a station; the coordinators' folder keeps the name and the
shared folder the number. The generator tools/contract_tests wrote this file from the operation's
design contract, so a change of the contract reaches the file only through the generator; a coder's
pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="record_habitat",
    query=False,
    definitions=(
        Definition(
            "org",
            ocl="OrganisationView.current",
            reads="view of BC2",
        ),
        Definition(
            "a_station",
            ocl="stations[station]",
            reads="own store",
        ),
        Definition(
            "the_habitat",
            ocl="if habitats[habitat]->notEmpty() then habitats[habitat] else new_habitat endif",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the coordinator role (UC-13 pre, "
                "QA-5)."
            ),
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->includes(#coordinator)"
            ),
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "A station with this identifier exists (UC-13 V7.1).",
            ocl="stations[station]->notEmpty()",
            param="station",
        ),
        Clause.postcondition(
            "Q1",
            "A new habitat exists on the list.",
            ocl="new_habitat.new_instance_of(Habitat)",
            guard="no habitat of that name exists yet",
        ),
        Clause.postcondition(
            "Q2",
            "The new habitat gets the unnamed number that every member sees.",
            ocl="new_habitat^set_number(nextHabitatNumber())",
            guard="no habitat of that name exists yet",
        ),
        Clause.postcondition(
            "Q3",
            "The new habitat carries the name she typed, which only coordinators see.",
            ocl="new_habitat^set_name(habitat)",
            guard="no habitat of that name exists yet",
        ),
        Clause.postcondition(
            "Q4",
            "The new habitat belongs to the organisation.",
            ocl="new_habitat^add_organisation(org)",
            guard="no habitat of that name exists yet",
        ),
        Clause.postcondition(
            "Q5",
            "The station takes the habitat.",
            ocl="a_station^add_habitat(the_habitat)",
            guard="the station has no habitat yet",
        ),
        Clause.postcondition(
            "Q6",
            "The station takes the habitat in place of its earlier one.",
            ocl="a_station^replace_habitat(the_habitat)",
            guard="the station has a habitat",
        ),
    ),
)

TestContract = CONTRACT.tests()
