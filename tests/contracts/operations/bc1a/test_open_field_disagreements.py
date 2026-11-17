"""The contract tests of open_field_disagreements, an operation of Annotation.

The operation creates a shown field for the observation field on each sequence of the scope where
people disagree, after she confirms the warning. The generator tools/contract_tests wrote this file
from the operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="open_field_disagreements",
    query=False,
    definitions=(
        Definition(
            "disagreeing",
            ocl=(
                "fields->select(f | f.field.id = field and scopeCovers(scope, f.sequence) and "
                "f.peopleDisagree(taxon_rank) and f.shownBy->excludes(coordinator))"
            ),
            reads=(
                "own store, ObservationField.fieldsOfSequences, Person.fieldsShown; the scope "
                "through the Field register and Media views"
            ),
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-09 V3.2).",
            ocl="PeopleView[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "Every survey, deployment, batch and person that the scope names exists (UC-09 V3.2).",
            ocl=(
                "scope.surveys->forAll(s | SurveyView[s]->notEmpty()) and "
                "scope.deployments->forAll(d | SurveyView[d]->notEmpty()) and "
                "scope.batches->forAll(b | batches[b]->notEmpty()) and scope.people->forAll(p | "
                "PeopleView[p]->notEmpty())"
            ),
            param="scope",
        ),
        Clause.precondition(
            "P3",
            "An observation field with this identifier exists (UC-09 V3.2).",
            ocl="observationFields[field]->notEmpty()",
            param="field",
        ),
        Clause.precondition(
            "P4",
            (
                "She has seen the warning that the field then leaves her review work on those "
                "sequences, and confirmed (UC-09 V3.2, UC-09 V3.3, D-744)."
            ),
            ocl="disagreeing->forAll(f | f.shownWarningConfirmed(coordinator))",
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            "A new shown field exists for each field she opens.",
            ocl="new_shown.new_instance_of(ShownField)",
            guard="for each field f of disagreeing",
        ),
        Clause.postcondition(
            "Q2",
            "The coordinator showed the answers of that field on purpose.",
            ocl="f^add_shownBy(coordinator)",
            guard="for each field f of disagreeing",
        ),
        Clause.postcondition(
            "Q3",
            "The shown field records the moment.",
            ocl="new_shown^set_shownAt(TrustedClock.now())",
            guard="for each field f of disagreeing",
        ),
    ),
)

TestContract = CONTRACT.tests()
