"""The contract tests of recompute_proposals, an operation of Models.

The annotator asks the detector to propose again for one sequence, with a lower detection threshold,
a brighter copy of the media, or both; the run is hers alone. The generator tools/contract_tests
wrote this file from the operation's design contract, so a change of the contract reaches the file
only through the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="recompute_proposals",
    query=False,
    definitions=(
        Definition(
            "detector",
            ocl="models[currentDetector()]",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists (UC-02 pre).",
            ocl="PeopleView[annotator]->notEmpty()",
            param="annotator",
        ),
        Clause.precondition(
            "P2",
            "A sequence with this identifier exists (UC-02 V16.1).",
            ocl="SequenceView[sequence]->notEmpty()",
            param="sequence",
        ),
        Clause.precondition(
            "P3",
            (
                "She holds an assignment, Issued or Being worked, on a batch that holds the "
                "sequence (UC-02 pre)."
            ),
            ocl=(
                "AssignmentView[annotator]->exists(a | (a.state = #Issued or a.state = "
                "#BeingWorked) and a.batch.sequences->includes(sequence))"
            ),
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            "A new inference run exists for the recompute.",
            ocl="new_run.new_instance_of(InferenceRun)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The run names the annotator who asked for it.",
            ocl="new_run^add_startedBy(annotator)",
            guard=None,
        ),
        Clause.postcondition(
            "Q3",
            (
                "The run uses the current detector, through a ModelUse that keeps its role, "
                "whether it was untested and the threshold of this recompute."
            ),
            ocl=(
                "new_run^add_models(detector) and new_run.modelUse[detector]^set_role(#current) "
                "and new_run.modelUse[detector]^set_untestedWhenRun(detector.untested) and "
                "new_run.modelUse[detector]^set_detectionThreshold(if "
                "settings.detection_threshold->notEmpty() then settings.detection_threshold else "
                "detector.detectionThreshold endif)"
            ),
            guard=None,
        ),
        Clause.postcondition(
            "Q4",
            (
                "The run is marked as not using the usual settings, so everyone else and every "
                "figure keep the usual result."
            ),
            ocl="new_run^set_usesUsualSettings(false)",
            guard=None,
        ),
        Clause.postcondition(
            "Q5",
            "The run reads the brighter copy of the media.",
            ocl="new_run^set_usesBrighterCopy(true)",
            guard="settings.brighter_copy",
        ),
    ),
)

TestContract = CONTRACT.tests()
