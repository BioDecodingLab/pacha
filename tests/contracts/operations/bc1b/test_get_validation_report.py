"""The contract tests of get_validation_report, an operation of Annotation.

The operation replays the sequences that experts checked at random under four decision methods and
reports their accuracy, the experts' agreement and the detector's misses. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_validation_report",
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
            "A person with this identifier exists and holds the coordinator role (UC-47 pre).",
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->exists(r | r = #Coordinator)"
            ),
            param="coordinator",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: sequences, "
                "below_validation_size, methods, months, expert_agreement, confirmation_by_kind, "
                "detector_misses, strict_rule_fields."
            ),
            ocl=(
                "let r = replayCheckedSequences(rule_in_force) in Tuple{sequences = "
                "r.sequences()->size(), below_validation_size = r.sequences()->size() < "
                "validationSize(), methods = r.methodFigures(), months = r.monthlyAccuracy(), "
                "expert_agreement = r.expertAgreement(), confirmation_by_kind = "
                "r.confirmationByKind(), detector_misses = r.detectorMisses(), strict_rule_fields "
                "= r.fieldsGoingToExperts(#Strict)}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
