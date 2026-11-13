"""The contract tests of update_survey, an operation of FieldRegister.

The coordinator changes a survey's name, period, design, contributors or deployments; an expert
changes only its design. The generator tools/contract_tests wrote this file from the operation's
design contract, so a change of the contract reaches the file only through the generator; a coder's
pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register import errors
from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="update_survey",
    query=False,
    definitions=(
        Definition(
            "a_survey",
            ocl="surveys[survey]",
            reads="own store",
        ),
        Definition(
            "change",
            ocl=(
                "get_trap_nights_change(member, survey, changes), read only when member holds the "
                "coordinator role, since an expert changes only the design (D-606)"
            ),
            reads="own store",
        ),
        Definition(
            "seen_record",
            ocl=(
                "the record of a_survey that member read last (D-580, the record a change "
                "supersedes)"
            ),
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the coordinator or expert role "
                "(UC-35 pre)."
            ),
            ocl=(
                "PeopleView[member]->notEmpty() and PeopleView[member].rolesInForce->exists(r | r "
                "= #coordinator or r = #expert)"
            ),
            param="member",
        ),
        Clause.precondition(
            "P2",
            (
                "A survey with this identifier exists and is not deleted (UC-35 main-update.1, "
                "UC-35 V3.3)."
            ),
            ocl="surveys[survey]->notEmpty() and surveys[survey].deletedAt->isEmpty()",
            param="survey",
        ),
        Clause.precondition(
            "P3",
            (
                "Every deployment that the change adds or removes exists, and a deployment to add "
                "is not deleted (UC-35 main-update.1, UC-35 V3.3, D-228)."
            ),
            ocl=(
                "changes.deployments_to_add->forAll(x | deployments[x]->notEmpty() and "
                "deployments[x].deletedAt->isEmpty()) and changes.deployments_to_remove->forAll(x "
                "| deployments[x]->notEmpty())"
            ),
            param="changes",
        ),
        Clause.precondition(
            "P4",
            "An expert changes only the design (UC-35 main-update.1, D-606).",
            ocl=(
                "not PeopleView[member].rolesInForce->includes(#coordinator) implies "
                "(changes.name->isEmpty() and changes.period->isEmpty() and "
                "changes.contributors->isEmpty() and changes.deployments_to_add->isEmpty() and "
                "changes.deployments_to_remove->isEmpty())"
            ),
            param=None,
        ),
        Clause.precondition(
            "P6",
            (
                "Every member named as a contributor exists in the organisation (UC-35 "
                "main-update.1, D-607)."
            ),
            ocl=(
                "changes.contributors->forAll(c | c.member->notEmpty() implies "
                "PeopleView[c.member]->notEmpty())"
            ),
            param="changes",
        ),
        Clause.exception(
            "X1",
            errors.SurveyNameInUse,
            "Another survey that is not deleted carries the name (UC-35 E1, I-82).",
            ocl=(
                "(changes.name->notEmpty() and Survey.allInstances()->exists(s | s <> a_survey and "
                "s.deletedAt->isEmpty() and s.name = changes.name)) IMPLIES raise SurveyNameInUse"
            ),
        ),
        Clause.exception(
            "X2",
            errors.PeriodEndsBeforeStart,
            "The end of the period comes before its start (UC-35 E4).",
            ocl=(
                "(changes.period->notEmpty() and changes.period.end < changes.period.start) "
                "IMPLIES raise PeriodEndsBeforeStart"
            ),
        ),
        Clause.exception(
            "X3",
            errors.WarningNotConfirmed,
            (
                "The change alters the trap-nights of a survey that already counts some, and the "
                "warning is not confirmed (UC-35 E3, D-792, D-609)."
            ),
            ocl=(
                "(PeopleView[member].rolesInForce->includes(#coordinator) and change.before > 0 "
                "and change.before <> change.after and not warning_confirmed) IMPLIES raise "
                "WarningNotConfirmed"
            ),
        ),
        Clause.exception(
            "X4",
            errors.SurveyEditedMeanwhile,
            "Someone else changed the survey after the version she read (UC-35 E5, CE-5).",
            ocl="a_survey.currentRecord() <> seen_record IMPLIES raise SurveyEditedMeanwhile",
        ),
        Clause.postcondition(
            "Q1",
            "The survey carries the new name.",
            ocl="a_survey^set_name(changes.name)",
            guard="changes.name is given",
        ),
        Clause.postcondition(
            "Q2",
            "The survey carries the new period.",
            ocl=(
                "a_survey^set_period(Tuple{start = changes.period.start, end = changes.period.end})"
            ),
            guard="changes.period is given",
        ),
        Clause.postcondition(
            "Q3",
            "The survey carries the new design.",
            ocl="a_survey^set_samplingDesign(changes.design)",
            guard="changes.design is given",
        ),
        Clause.postcondition(
            "Q4",
            "The survey's earlier contributors are replaced.",
            ocl="a_survey.contributors->forAll(k | k^destroy())",
            guard="changes.contributors is given",
        ),
        Clause.postcondition(
            "Q5",
            "One contributor exists for each entry she gave.",
            ocl="changes.contributors->forAll(c | c.new_contributor.new_instance_of(Contributor))",
            guard="changes.contributors is given",
        ),
        Clause.postcondition(
            "Q6",
            "The contributor carries the role she gave.",
            ocl="changes.contributors->forAll(c | c.new_contributor^set_role(c.role))",
            guard="changes.contributors is given",
        ),
        Clause.postcondition(
            "Q7",
            "A member counts as a person, and an unmarked typed name counts as a person's (D-928).",
            ocl=(
                "changes.contributors->forAll(c | c.new_contributor^set_kind(if "
                "c.member->notEmpty() then #person else if c.typed_kind->notEmpty() then "
                "c.typed_kind else #person endif endif))"
            ),
            guard="changes.contributors is given",
        ),
        Clause.postcondition(
            "Q8",
            "The contributor is credited in the survey.",
            ocl="changes.contributors->forAll(c | c.new_contributor^add_survey(a_survey))",
            guard="changes.contributors is given",
        ),
        Clause.postcondition(
            "Q9",
            "The contributor keeps the typed name.",
            ocl="changes.contributors->forAll(c | c.new_contributor^set_name(c.typed_name))",
            guard="changes.contributors is given and the entry is a typed name",
        ),
        Clause.postcondition(
            "Q10",
            "The contributor is the member she chose.",
            ocl="changes.contributors->forAll(c | c.new_contributor^add_member(c.member))",
            guard="changes.contributors is given and the entry is a member",
        ),
        Clause.postcondition(
            "Q11",
            "The survey groups each deployment she added.",
            ocl="changes.deployments_to_add->forAll(x | a_survey^add_deployments(deployments[x]))",
            guard="changes.deployments_to_add is not empty",
        ),
        Clause.postcondition(
            "Q12",
            "The survey no longer groups each deployment she removed.",
            ocl=(
                "changes.deployments_to_remove->forAll(x | "
                "a_survey^remove_deployments(deployments[x]))"
            ),
            guard="changes.deployments_to_remove is not empty",
        ),
    ),
)

TestContract = CONTRACT.tests()
