"""The contract tests of list_job_values, an operation of Annotation.

The operation lists every value of the job's field, current and retired, so that a model's category
mapped to a retired value still shows that value's name. A restricted field that does not admit the
ML practitioner lists no value (D-955). The generator tools/contract_tests wrote this file from the
operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="list_job_values",
    query=True,
    definitions=(
        Definition(
            "a_field",
            ocl="observationFields[job]",
            reads="own store",
        ),
        Definition(
            "hid",
            ocl=(
                "a_field.readers <> #EveryMember and not "
                "PeopleView[ml_practitioner].mayRead(a_field)"
            ),
            reads="own store and BC2 view",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the ML practitioner role (UC-28 pre).",
            ocl=(
                "PeopleView[ml_practitioner]->notEmpty() and "
                "PeopleView[ml_practitioner].rolesInForce->exists(r | r = #MLPractitioner)"
            ),
            param="ml_practitioner",
        ),
        Clause.precondition(
            "P2",
            "An observation field with this identifier exists (UC-28 main.1).",
            ocl="observationFields[job]->notEmpty()",
            param="job",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: value, name, "
                "name_translations, scientific_name, rank, status."
            ),
            ocl=(
                "if hid then Sequence{} else a_field.values->sortedBy(v | Tuple{folded = "
                "v.name.folded(), name = v.name})->collect(v | Tuple{value = v.id, name = v.name, "
                "name_translations = v.name.translations(), scientific_name = if "
                "v.oclIsKindOf(Species) then v.scientificName else None endif, rank = if "
                "v.oclIsKindOf(Species) then v.rank else None endif, status = if v.retired then "
                "#Retired else #Current endif}) endif"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
