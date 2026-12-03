"""The contract tests of list_fields_to_answer, an operation of Annotation.

The operation lists the fields that the annotator answers in the assignment, with their names, kinds
and choices. The generator tools/contract_tests wrote this file from the operation's design
contract, so a change of the contract reaches the file only through the generator; a coder's pull
request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="list_fields_to_answer",
    query=True,
    definitions=(
        Definition(
            "a",
            ocl="assignments[assignment]",
            reads="own store",
        ),
        Definition(
            "roles",
            ocl="PeopleView[annotator].rolesInForce",
            reads="BC2 view",
        ),
        Definition(
            "asked",
            ocl="a.batch.askedFields->select(f | f.readersAsRoles()->includesAny(roles))",
            reads="own store, AnnotationBatch.askedFields",
        ),
        Definition(
            "rule",
            ocl="organisation.ruleInForce",
            reads="own store, Organisation.ruleInForce; one organisation for each local store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-02 pre).",
            ocl="PeopleView[annotator]->notEmpty()",
            param="annotator",
        ),
        Clause.precondition(
            "P2",
            "An assignment with this identifier exists in Annotation's store (UC-02 main.1).",
            ocl="assignments[assignment]->notEmpty()",
            param="assignment",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: field, name, "
                "name_translations, kind, several_values, answer_granularity, unit, range, "
                "depends_on, choices."
            ),
            ocl=(
                "asked->collect(f | Tuple{field = f.id, name = f.name, kind = f.kind, "
                "several_values = f.severalValues, answer_granularity = f.answerGranularity, unit "
                "= f.unit, range = rule.numberFieldSettings[f].range, depends_on = f.dependsOn.id, "
                "choices = f.values->reject(v | v.retired)})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
