"""The contract tests of keep_view, an operation of Publication.

The expert keeps the filters under a name on this computer. The generator tools/contract_tests wrote
this file from the operation's design contract, so a change of the contract reaches the file only
through the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.publication import errors
from pacha.publication.service import Publication
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Publication,
    operation="keep_view",
    query=False,
    definitions=(
        Definition(
            "a_person",
            ocl="PeopleView[expert]",
            reads="view of BC2",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-21 pre).",
            ocl="PeopleView[expert]->notEmpty()",
            param="expert",
        ),
        Clause.precondition(
            "P2",
            "The actor holds the expert role in force (UC-21 V13.1).",
            ocl="PeopleView[expert].rolesInForce->includes(#expert)",
            param=None,
        ),
        Clause.precondition(
            "P3",
            (
                "Every survey, deployment, camera, card and individual that the filters name "
                "exists, and the independence interval is more than 0 minutes (UC-21 V13.1)."
            ),
            ocl=(
                "(filters.survey->isEmpty() or SurveyView[filters.survey]->notEmpty()) and "
                "filters.independence_interval > 0 and filters.included_deployments->forAll(d | "
                "DeploymentView[d]->notEmpty())"
            ),
            param="filters",
        ),
        Clause.precondition(
            "P4",
            "The name is not empty (UC-21 V13.1).",
            ocl="name <> ''",
            param="name",
        ),
        Clause.exception(
            "X1",
            errors.ViewNameTaken,
            "She already keeps a view of that name (UC-21 E6).",
            ocl="NamedView.of(expert)->exists(x | x.name = name) IMPLIES raise ViewNameTaken",
        ),
        Clause.postcondition(
            "Q1",
            (
                "A named view exists for the expert with her filters, kept on this computer (UC-21 "
                "V13.2)."
            ),
            ocl=(
                "new_view.new_instance_of(NamedView) and new_view^set_name(name) and "
                "new_view^set_filters(filters) and new_view^add_person(expert)"
            ),
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
