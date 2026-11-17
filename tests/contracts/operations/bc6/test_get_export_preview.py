"""The contract tests of get_export_preview, an operation of Publication.

The operation returns what the package would hold for the request, with its warnings. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.publication.service import Publication
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Publication,
    operation="get_export_preview",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-11 pre).",
            ocl="PeopleView[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "The actor holds the coordinator role in force (UC-11 main.1).",
            ocl="PeopleView[coordinator].rolesInForce->includes(#coordinator)",
            param=None,
        ),
        Clause.precondition(
            "P3",
            (
                "Every survey, deployment and earlier package that the request names exists (UC-11 "
                "main.1, UC-11 V1.3, UC-11 E1)."
            ),
            ocl=(
                "request.scope.surveys->forAll(s | SurveyView[s]->notEmpty()) and "
                "request.scope.deployments->forAll(d | DeploymentView[d]->notEmpty()) and "
                "(request.earlier_package->isEmpty() or "
                "PackageView[request.earlier_package]->notEmpty())"
            ),
            param="request",
        ),
        Clause.precondition(
            "P4",
            (
                "The files of media showing people are chosen only when the organisation allowed "
                "them with a signed choice, and a password is given then (UC-11 E2, D-961)."
            ),
            ocl=(
                "request.people_files implies (OrganisationView[organisation].includesPeopleMedia "
                "and request.password->notEmpty())"
            ),
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: evidence_level, packages, "
                "left_out, observation_tags, package_marks."
            ),
            ocl=(
                "let in_scope = DeploymentView.inScope(request.scope) in Tuple{evidence_level = "
                "request.evidence_level, packages = packagesByDesign(in_scope, request)->collect(g "
                "| Tuple{design = g.design, deployments = g.deployments->size(), media = "
                "g.media->size(), observations = g.observations->size(), species = g.species, "
                "individuals = g.individuals->size()}), left_out = leftOut(in_scope, request), "
                "observation_tags = FieldView.observationTags(in_scope), package_marks = "
                "marksOf(request)}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
