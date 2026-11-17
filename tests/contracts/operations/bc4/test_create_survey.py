"""The contract tests of create_survey, an operation of FieldRegister.

The coordinator creates a survey with its name, period, design and contributors. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register import errors
from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="create_survey",
    query=False,
    definitions=(
        Definition(
            "org",
            ocl="OrganisationView.current",
            reads="view of BC2",
        ),
        Definition(
            "a_survey",
            ocl="new_survey",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the coordinator role (UC-35 pre, "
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
                "Every member named as a contributor exists in the organisation (UC-35 "
                "main-create.1, D-607)."
            ),
            ocl=(
                "survey.contributors->forAll(c | c.member->notEmpty() implies "
                "PeopleView[c.member]->notEmpty())"
            ),
            param="survey",
        ),
        Clause.precondition(
            "P3",
            (
                "Each contributor is a member or a typed name, exactly one, and carries a role "
                "(UC-35 main-create.1, D-607, I-83)."
            ),
            ocl=(
                "survey.contributors->forAll(c | c.member->size() + c.typed_name->size() = 1 and "
                "c.role->notEmpty())"
            ),
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.SurveyNameInUse,
            "Another survey that is not deleted carries the name (UC-35 E1, I-82).",
            ocl=(
                "Survey.allInstances()->exists(s | s.deletedAt->isEmpty() and s.name = "
                "survey.name) IMPLIES raise SurveyNameInUse"
            ),
        ),
        Clause.exception(
            "X2",
            errors.PeriodEndsBeforeStart,
            "The end of the period comes before its start (UC-35 E4).",
            ocl="survey.period.end < survey.period.start IMPLIES raise PeriodEndsBeforeStart",
        ),
        Clause.postcondition(
            "Q1",
            "A new survey exists.",
            ocl="new_survey.new_instance_of(Survey)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The survey carries the name she gave.",
            ocl="new_survey^set_name(survey.name)",
            guard=None,
        ),
        Clause.postcondition(
            "Q3",
            (
                "The survey carries the short code that starts the readable code of its batches "
                "(D-348)."
            ),
            ocl="new_survey^set_code(surveyCode(survey.name))",
            guard=None,
        ),
        Clause.postcondition(
            "Q4",
            "The survey carries its period.",
            ocl=(
                "new_survey^set_period(Tuple{start = survey.period.start, end = survey.period.end})"
            ),
            guard=None,
        ),
        Clause.postcondition(
            "Q5",
            "The survey belongs to the organisation.",
            ocl="new_survey^add_organisation(org)",
            guard=None,
        ),
        Clause.postcondition(
            "Q6",
            "The survey carries its sampling design.",
            ocl="new_survey^set_samplingDesign(survey.design)",
            guard=None,
        ),
        Clause.postcondition(
            "Q7",
            "One contributor exists for each entry she gave.",
            ocl="survey.contributors->forAll(c | c.new_contributor.new_instance_of(Contributor))",
            guard=None,
        ),
        Clause.postcondition(
            "Q8",
            "The contributor carries the role she gave.",
            ocl="survey.contributors->forAll(c | c.new_contributor^set_role(c.role))",
            guard=None,
        ),
        Clause.postcondition(
            "Q9",
            "A member counts as a person, and an unmarked typed name counts as a person's (D-928).",
            ocl=(
                "survey.contributors->forAll(c | c.new_contributor^set_kind(if "
                "c.member->notEmpty() then #person else if c.typed_kind->notEmpty() then "
                "c.typed_kind else #person endif endif))"
            ),
            guard=None,
        ),
        Clause.postcondition(
            "Q10",
            "The contributor is credited in the survey.",
            ocl="survey.contributors->forAll(c | c.new_contributor^add_survey(a_survey))",
            guard=None,
        ),
        Clause.postcondition(
            "Q11",
            "The contributor keeps the typed name.",
            ocl="survey.contributors->forAll(c | c.new_contributor^set_name(c.typed_name))",
            guard="the entry is a typed name",
        ),
        Clause.postcondition(
            "Q12",
            "The contributor is the member she chose.",
            ocl="survey.contributors->forAll(c | c.new_contributor^add_member(c.member))",
            guard="the entry is a member",
        ),
    ),
)

TestContract = CONTRACT.tests()
