"""The contract tests of record_period_without_work, an operation of FieldRegister.

The coordinator records a period inside a deployment when its camera did not work, with its reason;
the sampling effort leaves it out. The generator tools/contract_tests wrote this file from the
operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register import errors
from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="record_period_without_work",
    query=False,
    definitions=(
        Definition(
            "a_dep",
            ocl="deployments[deployment]",
            reads="own store",
        ),
        Definition(
            "check",
            ocl="get_period_without_work_check(coordinator, deployment, period)",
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
                "A deployment with this identifier exists and is not deleted (UC-13 V7.1, UC-13 "
                "E12.2)."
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
                "A period that she keeps over imported photos or videos carries its reason (UC-13 "
                "E12.2, PeriodWithoutWork.reason, D-667)."
            ),
            ocl="warning_confirmed implies reason->notEmpty()",
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.PeriodWithoutWorkNotAllowed,
            (
                "The period is outside the deployment, overlaps another deployment of the camera, "
                "or overlaps another period without work (UC-13 E12, D-667, I-09)."
            ),
            ocl=(
                "(check.outside_deployment or check.overlapping_deployment->notEmpty() or "
                "a_dep.periodsWithoutWork->exists(p | overlapsPeriod(p, period))) IMPLIES raise "
                "PeriodWithoutWorkNotAllowed"
            ),
        ),
        Clause.exception(
            "X2",
            errors.WarningNotConfirmed,
            (
                "The period covers imported photos or videos and the warning is not confirmed "
                "(UC-13 E12, D-667)."
            ),
            ocl=(
                "((check.photo_count + check.video_count) > 0 and not warning_confirmed) IMPLIES "
                "raise WarningNotConfirmed"
            ),
        ),
        Clause.postcondition(
            "Q1",
            "A period without work exists, which the sampling effort leaves out (D-667).",
            ocl="new_period.new_instance_of(PeriodWithoutWork)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The period covers the days she gave.",
            ocl="new_period^set_period(Tuple{start = period.start, end = period.end})",
            guard=None,
        ),
        Clause.postcondition(
            "Q3",
            "The period belongs to the deployment.",
            ocl="new_period^add_deployment(a_dep)",
            guard=None,
        ),
        Clause.postcondition(
            "Q4",
            "The period keeps the reason she typed.",
            ocl="new_period^set_reason(reason)",
            guard="a reason is given",
        ),
    ),
)

TestContract = CONTRACT.tests()
