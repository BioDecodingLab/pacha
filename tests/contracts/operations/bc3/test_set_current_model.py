"""The contract tests of set_current_model, an operation of Models.

The expert makes the model the current one for the job; the model that held the job before becomes
Superseded, and the new model is prepared for inference. The generator tools/contract_tests wrote
this file from the operation's design contract, so a change of the contract reaches the file only
through the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models import errors
from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="set_current_model",
    query=False,
    definitions=(
        Definition(
            "the_field",
            ocl="fields[job]",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the expert role (UC-26 pre).",
            ocl=(
                "PeopleView[expert]->notEmpty() and PeopleView[expert].rolesInForce->exists(r | r "
                "= #Expert)"
            ),
            param="expert",
        ),
        Clause.precondition(
            "P2",
            "A job, an observation field, with this identifier exists (UC-26 main.5).",
            ocl="FieldView[job]->notEmpty()",
            param="job",
        ),
        Clause.precondition(
            "P3",
            "A model with this identifier exists (UC-26 main.5, UC-26 E3.2).",
            ocl="models[model]->notEmpty()",
            param="model",
        ),
        Clause.precondition(
            "P4",
            "The model may do the job (UC-26 main.1, UC-26 main.2).",
            ocl="models[model].jobs->includes(job)",
            param=None,
        ),
        Clause.precondition(
            "P5",
            (
                "When the model proposes a value the organisation retired, she confirmed the "
                "warning (UC-26 E3, UC-26 E3.2)."
            ),
            ocl="listRetiredValuesProposed(model)->notEmpty() implies warning_confirmed",
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.ModelNotUsable,
            (
                "The model is neither Accepted, nor Superseded with its weights, nor an imported "
                "public model that is Registered and never tested (UC-26 E1, D-851)."
            ),
            ocl=(
                "not (models[model].state = #Accepted or (models[model].state = #Superseded and "
                "not models[model].weightsRetired) or (models[model].importedPublic and "
                "models[model].state = #Registered and models[model].untested)) IMPLIES raise "
                "ModelNotUsable"
            ),
        ),
        Clause.exception(
            "X2",
            errors.CurrentModelChanged,
            (
                "Another expert made another model current for the job meanwhile (UC-26 E2, CE-5, "
                "D-832, D-841)."
            ),
            ocl=(
                "fields[job].currentModel <> currentModelWhenShown(job) IMPLIES raise "
                "CurrentModelChanged"
            ),
        ),
        Clause.exception(
            "X3",
            errors.DetectorBoxesNeverEvaluated,
            (
                "The model is a detector, and a current species model was never evaluated on its "
                "boxes (UC-26 E5, D-920)."
            ),
            ocl=(
                "models[model].oclIsKindOf(Detector) and speciesModelsReadingBoxes(job)->exists(c "
                "| not c.evaluatedOn(models[model])) IMPLIES raise DetectorBoxesNeverEvaluated"
            ),
        ),
        Clause.postcondition(
            "Q1",
            "The model replaces the job's earlier current model.",
            ocl="the_field^replace_currentModel(models[model])",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The comparison slot is empty when the model it held became current.",
            ocl="the_field^remove_comparisonModel()",
            guard="the model was the job's comparison model (I-39; UC-26 V2.5)",
        ),
    ),
)

TestContract = CONTRACT.tests()
