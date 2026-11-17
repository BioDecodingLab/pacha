"""The contract tests of get_restriction_impact, an operation of Annotation.

The operation counts the answers a field already has and lists the dataset versions and the packages
that carry it. The generator tools/contract_tests wrote this file from the operation's design
contract, so a change of the contract reaches the file only through the generator; a coder's pull
request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_restriction_impact",
    query=True,
    definitions=(
        Definition(
            "a_field",
            ocl="observationFields[field]",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the coordinator role (UC-43 pre).",
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->exists(r | r = #Coordinator)"
            ),
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            (
                "An observation field with this identifier exists (UC-43 main-update.1, UC-43 "
                "main-delete.1)."
            ),
            ocl="observationFields[field]->notEmpty()",
            param="field",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: answers, dataset_versions, "
                "packages."
            ),
            ocl=(
                "Tuple{answers = a_field.fieldsOfSequences->collect(f | f.observations)->select(o "
                "| o.oclIsKindOf(Answer))->size(), dataset_versions = "
                "DatasetVersionView.carrying(field)->collect(v | v.name), packages = "
                "PackageView.carrying(field)->collect(p | p.name)}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
