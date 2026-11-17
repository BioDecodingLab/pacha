"""The contract tests of get_rule_preview, an operation of Annotation.

The operation shows what the new values of the rule ask of a field to become Final and what they
change in the batches, assignments, boxes and station positions. The generator tools/contract_tests
wrote this file from the operation's design contract, so a change of the contract reaches the file
only through the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation import errors
from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_rule_preview",
    query=True,
    definitions=(
        Definition(
            "rule_in_force",
            ocl="consensusRules->any(r | r.replacedBy->isEmpty())",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the coordinator role (UC-37 pre).",
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->exists(r | r = #Coordinator)"
            ),
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            (
                "Every species, species group, field and threat category proposal that the "
                "parameters name exists (UC-37 main.1, UC-37 V2.1)."
            ),
            ocl=(
                "parameters.sensitive_species->forAll(s | species[s]->notEmpty()) and "
                "parameters.accepted_ranks->forAll(a | speciesGroups[a.species_group]->notEmpty()) "
                "and parameters.number_field_limits->forAll(l | "
                "observationFields[l.field]->notEmpty()) and "
                "parameters.restricted_field_agreements->forAll(a | "
                "observationFields[a.field]->notEmpty()) and "
                "parameters.accepted_proposals->forAll(p | threatCategoryProposals[p]->notEmpty())"
            ),
            param="parameters",
        ),
        Clause.exception(
            "X1",
            errors.ParameterOutsideRange,
            (
                "A value lies outside the range of its parameter, or outside a range that another "
                "value sets (UC-37 E1, I-36, D-700)."
            ),
            ocl="rangeViolations(parameters)->notEmpty() IMPLIES raise ParameterOutsideRange",
        ),
        Clause.exception(
            "X2",
            errors.SensitiveSpeciesStaysSensitive,
            (
                "A species that the species table lists as vulnerable or worse is not among the "
                "sensitive species of the parameters (UC-37 E5, I-62, D-696)."
            ),
            ocl=(
                "species->exists(s | s.listedVulnerableOrWorse() and not "
                "parameters.sensitive_species->includes(s.id)) IMPLIES raise "
                "SensitiveSpeciesStaysSensitive"
            ),
        ),
        Clause.result(
            "The result holds the fields that its definition gives: requirements, effect.",
            ocl=(
                "let p = previewOf(rule_in_force, parameters) in Tuple{requirements = "
                "p.finalityRequirements(), effect = p.effect()}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
