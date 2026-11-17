"""The contract tests of delete_deployment, an operation of FieldRegister.

The coordinator deletes a deployment and keeps its record for restoring, and reopens the deployment
it replaced when she asks. The generator tools/contract_tests wrote this file from the operation's
design contract, so a change of the contract reaches the file only through the generator; a coder's
pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register import errors
from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="delete_deployment",
    query=False,
    definitions=(
        Definition(
            "a_dep",
            ocl="deployments[deployment]",
            reads="own store",
        ),
        Definition(
            "replaced",
            ocl="a_dep.previous",
            reads="own store",
        ),
        Definition(
            "offer",
            ocl="get_reopen_offer(coordinator, deployment)",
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
            (
                "A deployment with this identifier exists and is not deleted (UC-13 Delete, step "
                "1, UC-13 V17.2, UC-13 E3.2)."
            ),
            ocl=(
                "deployments[deployment]->notEmpty() and "
                "deployments[deployment].deletedAt->isEmpty()"
            ),
            param="deployment",
        ),
        Clause.precondition(
            "P3",
            (
                "She asks to reopen the replaced deployment only when the offer exists (UC-13 "
                "V17.1, UC-13 V17.2, D-670)."
            ),
            ocl="reopen_replaced_deployment implies offer.offer_available",
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.WarningNotConfirmed,
            "The deployment holds media and the warning is not confirmed (UC-13 E3, D-671, D-390).",
            ocl=(
                "(MediaView.mediaCount(a_dep) > 0 and not warning_confirmed) IMPLIES raise "
                "WarningNotConfirmed"
            ),
        ),
        Clause.postcondition(
            "Q1",
            (
                "The deployment keeps the time of its deletion and leaves the lists; its media "
                "keep their link and stop counting while the deletion stands (D-228, D-390)."
            ),
            ocl="a_dep^set_deletedAt(TrustedClock.now())",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The replaced deployment has no ending event, so it is Active again.",
            ocl="replaced^remove_endingEvent()",
            guard="she accepted the offer to reopen the replaced deployment",
        ),
        Clause.postcondition(
            "Q3",
            "The reopened deployment has no end.",
            ocl="replaced^set_period(Tuple{start = replaced.period.start, end = None})",
            guard="she accepted the offer to reopen the replaced deployment",
        ),
    ),
)

TestContract = CONTRACT.tests()
