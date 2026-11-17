"""The contract tests of get_observation_field_by_name, an operation of Annotation.

The operation returns the field that carries a name, as get_observation_field does; the screen asks
it right after a save. The generator tools/contract_tests wrote this file from the operation's
design contract, so a change of the contract reaches the file only through the generator; a coder's
pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_observation_field_by_name",
    query=True,
    definitions=(
        Definition(
            "a_field",
            ocl="observationFields->any(f | f.name.holds(name))",
            reads="own store",
        ),
        Definition(
            "rule_in_force",
            ocl="consensusRules->any(r | r.replacedBy->isEmpty())",
            reads="own store",
        ),
        Definition(
            "hid",
            ocl="a_field.readers <> #EveryMember and not PeopleView[member].mayRead(a_field)",
            reads="own store and BC2 view",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the expert or coordinator role "
                "(UC-43 pre)."
            ),
            ocl=(
                "PeopleView[member]->notEmpty() and PeopleView[member].rolesInForce->exists(r | r "
                "= #Expert or r = #Coordinator)"
            ),
            param="member",
        ),
        Clause.precondition(
            "P2",
            (
                "A field of the organisation carries this name in one of its languages (UC-43 "
                "main-create.2)."
            ),
            ocl="observationFields->exists(f | f.name.holds(name))",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: field, name, hidden, "
                "name_translations, description, kind, several_values, answer_granularity, unit, "
                "range, tolerance, depends_on, retired, fixed, readers, values."
            ),
            ocl=(
                "let hid = a_field.readers <> #EveryMember and not "
                "PeopleView[member].mayRead(a_field) in Tuple{field = a_field.id, name = "
                "a_field.name, hidden = hid, name_translations = a_field.name.translations(), "
                "description = if hid then None else a_field.description endif, kind = if hid then "
                "None else a_field.kind endif, several_values = if hid then None else "
                "a_field.severalValues endif, answer_granularity = if hid then None else "
                "a_field.answerGranularity endif, unit = if hid then None else a_field.unit endif, "
                "range = if hid then None else rule_in_force.numberFieldSetting[a_field].range "
                "endif, tolerance = if hid then None else "
                "rule_in_force.numberFieldSetting[a_field].tolerance endif, depends_on = "
                "a_field.dependsOn->collect(f | f.name), retired = if hid then None else "
                "a_field.retired endif, fixed = a_field.fixed, readers = if hid then None else "
                "a_field.readers endif, values = if hid then Sequence{} else "
                "a_field.values->collect(v | valueView(v)) endif}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
