"""The contract tests of list_files_in_other_deployment, an operation of MediaService.

The operation lists the files that PACHA already holds under another deployment. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="list_files_in_other_deployment",
    query=True,
    definitions=(
        Definition(
            "files",
            ocl="SourceFolder.files(card_folder)",
            reads="the card folder",
        ),
        Definition(
            "rows",
            ocl=(
                "files->collect(f | Tuple{source = f, medium = allMedia->select(m | m.fingerprint "
                "= f.fingerprint)->any(true)})->select(r | r.medium->notEmpty())"
            ),
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the coordinator role (UC-14 pre, "
                "QA-5, D-392)."
            ),
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->includes(#Coordinator)"
            ),
            param="coordinator",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: file, deployment, code, "
                "survey_name."
            ),
            ocl=(
                "rows->collect(r | Tuple{file = r.source, deployment = r.medium.deployment, code = "
                "DeploymentView[r.medium.deployment].code, survey_name = "
                "SurveyView.nameOf(r.medium.deployment)})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
