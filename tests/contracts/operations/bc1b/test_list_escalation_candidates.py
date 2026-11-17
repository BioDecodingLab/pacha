"""The contract tests of list_escalation_candidates, an operation of Annotation.

The operation lists the active experts and specialists who may see the fields and have neither
answered nor flagged them; an empty list means nobody can take them. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="list_escalation_candidates",
    query=True,
    definitions=(
        Definition(
            "the_fields",
            ocl="fieldsOfSequences[fields_of_a_sequence]",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the expert role (UC-19 pre).",
            ocl=(
                "PeopleView[member]->notEmpty() and PeopleView[member].rolesInForce->exists(r | r "
                "= #Expert)"
            ),
            param="member",
        ),
        Clause.precondition(
            "P2",
            "Every field of a sequence with these identifiers exists (UC-19 pre, UC-19 E1.1).",
            ocl="fields_of_a_sequence->forAll(f | fieldsOfSequences[f]->notEmpty())",
            param="fields_of_a_sequence",
        ),
        Clause.precondition(
            "P3",
            (
                "She holds each field in her review batch or by escalation to her, and no field is "
                "Final (UC-19 pre)."
            ),
            ocl="the_fields->forAll(g | g.state <> #Final)",
            param=None,
        ),
        Clause.result(
            "The result holds the fields that its definition gives: person, display_name, role.",
            ocl=(
                "PeopleView.activeExpertsAndSpecialists()->select(p | p.id <> member and "
                "the_fields->forAll(g | g.acceptsEscalationTo(p)))->collect(p | "
                "p.escalationRoles()->collect(r | Tuple{person = p.id, display_name = "
                "p.displayName, role = r}))->flatten()"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
