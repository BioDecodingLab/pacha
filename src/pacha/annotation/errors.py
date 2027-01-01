"""The exceptions that the contracts of Annotation name.

Each exception keeps the contract's name, which the local API sends to the window with its status
code.
"""

from pacha.shared_kernel.dtos import FrameRef
from pacha.shared_kernel.errors import ContractError, RefusedFileError


class BatchNothingLeftForHolder(ContractError):
    """The batch has no work left for this person.

    Nothing remains for her, or the batch already has the people its consensus rule needs (UC-01
    E2).
    """


class HolderMayNotTake(ContractError):
    """The person was set inactive, or lost the role the batch needs (UC-01 E4)."""


class NoRoomForBatchMedia(ContractError):
    """The local store lacks room for the batch's media above the 2 GB it keeps free (UC-01 E5)."""


class NoRoomForAnswers(ContractError):
    """The computer has less than 500 MB free, so PACHA takes no new answer (UC-10 E7, D-593)."""


class BatchNoLongerOnOffer(ContractError):
    """A coordinator deleted, cancelled or changed the batch, or is changing it (UC-01 E7)."""


class AssignmentStillOpen(ContractError):
    """The person already holds an unfinished assignment of the kind she asks for (UC-01 E1)."""


class AssignmentNoLongerOpen(ContractError):
    """The assignment was closed or its batch cancelled while the person worked.

    Another computer replaced, cancelled or handed back the assignment (UC-02 E4, UC-02 E9, UC-02
    E13, UC-05 E2).
    """


class SequenceNoLongerInBatch(ContractError):
    """The sequence left the batch while the person worked, because a coordinator freed it.

    Sources: UC-02 E10.
    """


class FieldNoLongerAsked(ContractError):
    """A field of the answer is no longer the person's to answer in the batch.

    The batch no longer asks the field, or her roles may no longer answer it (UC-02 E15).
    """


class FieldWithoutAnswer(ContractError):
    """A field that the batch asks for has no value, no not visible and no flag (UC-02 E8)."""


class AssignmentAlreadyComplete(ContractError):
    """The assignment is Complete, so nothing is left to hand back or change in it (UC-05 E1)."""


class LevelLockedByAnotherCoordinator(ContractError):
    """Another coordinator holds a lock on a level that the request shares (UC-06 E3)."""


class PartitionLockLapsed(ContractError):
    """The coordinator's partition lock no longer holds when she accepts.

    The coordinator's computer stopped answering for 10 minutes (UC-06 E6).
    """


class NothingCanEnterBatch(ContractError):
    """Nothing in the request can enter a batch.

    The request ends with the count of what stays out for each reason (UC-06 E1).
    """


class PersonMayNotHoldBatch(ContractError):
    """A person named cannot receive an assignment of the batch.

    The person is inactive, lacks the role the batch needs, has lost her access, or may not see a
    field the batch asks (UC-07 E2).
    """


class PersonAlreadyHoldsBatch(ContractError):
    """A person named already holds the batch (UC-07 E3)."""


class PersonHasNothingLeftInBatch(ContractError):
    """The batch asks no field that a person named could still answer.

    She has a counted answer on every field still open in the batch (UC-07 E6), or she may not
    answer the others. Those are Final fields that wait for an expert, and she is a specialist
    (UC-16 V9), or fields whose answers she showed as a coordinator while another expert is active
    (UC-16 E9).
    """


class TooManyPeopleForBatch(ContractError):
    """The people named would be more than the consensus rule needs on a sequence.

    The count assumes that everyone agrees (UC-07 E7).
    """


class NobodyCanTakeBatches(ContractError):
    """Nobody active holds the role that the selected batches need (UC-07 E1)."""


class ReviewBatchNothingLeft(ContractError):
    """The review batch holds nothing left to review.

    Its fields became Final and none of them waits for an expert, or their doubts left with answers
    that a coordinator discarded (UC-07 E4, UC-06 V5).
    """


class AnswererLostRole(ContractError):
    """PACHA saves nothing more as the person's.

    The person lost the role that the act needs, or her access ended (UC-16 E7, UC-18 E6).
    """


class AnswerLocked(ContractError):
    """The person's answer on the field is locked, and she may only comment.

    The person already answered the field and saw the earlier answers (UC-16 V12, UC-18 E5).
    """


class RecipientCannotReceive(ContractError):
    """The person named cannot receive the field.

    The person lacks the expert or specialist role, is inactive, may not see the field, or already
    answered or flagged it (UC-19 E1, UC-19 E2, UC-19 E6).
    """


class FieldNoLongerHeld(ContractError):
    """The person no longer holds the field she acts on.

    The person's assignment closed, the field left her batch or became Final, or she acted from
    another computer (UC-19 E4).
    """


class NoCurrentSpeciesModel(ContractError):
    """The organisation has no species model that is current, so nothing can be ranked by one.

    Sources: UC-20 E1.
    """


class NothingToPrioritise(ContractError):
    """The scope holds no unannotated sequence that PACHA can rank (UC-20 E2)."""


class SequencesLackResults(ContractError):
    """Some sequences of the scope carry no stored result of the current models.

    The ranking was not limited to sequences with proposals (UC-20 E3).
    """


class ConversationNotReadable(ContractError):
    """The person may not read the conversation of the sequence.

    The person is an expert or specialist who answered none of its fields, an annotator, an ML
    practitioner, an inactive person or one whose access ended (UC-45 E1). A coordinator meets it
    on a field whose answers stay hidden from her until she shows them on purpose (UC-52 V7,
    D-744, D-1018).
    """


class AddresseeCannotRead(ContractError):
    """The person a message is for cannot read the messages about its field (UC-45 E3)."""


class MessageCarriesPrivateData(ContractError):
    """The message text holds data that may not leave the coordinators' folder.

    The data are coordinates, a phone number or an e-mail address (UC-45 E6).
    """


class AnotherCalibrationArrived(ContractError):
    """Another coordinator's calibration reached this computer before the coordinator accepted.

    The other calibration replaces the same calibration as hers (UC-47 E6).
    """


class AnswersChangedSincePreview(ContractError):
    """Answers arrived or changed after PACHA computed the values of the preview (UC-47 E5)."""


class CharacteristicAlreadyListed(ContractError):
    """The list of the species already holds a characteristic with this wording (UC-49 V4.1)."""


class DependencyCircle(ContractError):
    """The change would make the field depend on itself, through the fields it depends on.

    Sources: UC-43 E9, I-14.
    """


class DependentFieldsNotRestricted(ContractError):
    """Other current fields depend on the field to restrict and are not restricted too.

    Each dependent field must be restricted too, with the same readers (UC-43 E12).
    """


class FieldChangedMeanwhile(ContractError):
    """Someone else changed the observation field after the version the actor read (UC-43 E4)."""


class FieldHasCurrentDependents(ContractError):
    """Other current fields depend on the field that is to be retired or deleted (UC-43 E11)."""


class FieldOrValueInUse(ContractError):
    """Answers use the field or the value, so it can be retired but not deleted (UC-43 E3)."""


class IndividualChangedMeanwhile(ContractError):
    """Someone else changed the individual after the version the expert read (UC-49 E3)."""


class IndividualCodeTaken(ContractError):
    """The code is taken, since a code is never given twice.

    An individual of the catalogue holds the code, or held it before it was merged or deleted (UC-49
    E1, I-16).
    """


class PhotoUnreadable(RefusedFileError):
    """A photo that the expert gives cannot be read as an image, so the act saves nothing.

    A damaged file, a file cut short and a file of another kind have no pixels to keep, so the
    catalogue would hold a photo that nobody can look at (UC-49 E5, E7).
    """


class IndividualMergedOrDeleted(ContractError):
    """The individual the person chose was merged into another, or deleted, after she chose it.

    Sources: UC-48 E5.
    """


class IndividualOnTwoTracks(ContractError):
    """The individual the person chose already names another track of the same sequence.

    The naming comes from her own answers (UC-48 E4, I-52).
    """


class IndividualStillCounted(ContractError):
    """Sightings or answers that still count name the individual, so an expert cannot delete it.

    Sources: UC-49 E2.
    """


class IndividualsCannotMerge(ContractError):
    """The two individuals cannot be one animal.

    The individuals are of different species, or appear together on two tracks of one sequence
    (UC-49 E4, I-17).
    """


class NameAlreadyHeld(ContractError):
    """Another observation field or value already holds the name.

    The holder is another field, or another value of the field, current or retired; the name counts
    in any of its languages, whatever its capitals. For a species, another value holds its
    scientific name (UC-43 E1, I-72).
    """


class NothingToLearn(ContractError):
    """No expert has confirmed an answer yet, so a calibration has nothing to learn (UC-47 E1)."""


class ParameterOutsideRange(ContractError):
    """A value of the rule lies outside its allowed range.

    The range is its parameter's own, or one that depends on another value (UC-37 E1, I-36, D-700).
    """


class RestrictionWarningNotConfirmed(ContractError):
    """The field to restrict already has answers.

    The actor has not yet confirmed the warning about them (UC-43 E8).
    """


class RuleChangedDuringReview(ContractError):
    """The consensus rule changed after PACHA computed the calibration the coordinator reviews.

    Sources: UC-47 E3.
    """


class RuleChangedMeanwhile(ContractError):
    """Another coordinator changed the consensus rule after the version the coordinator read.

    Sources: UC-37 E2.
    """


class SensitiveSpeciesStaysSensitive(ContractError):
    """A species listed as vulnerable or worse cannot leave the sensitive species.

    The listing may come from either list of the species table (UC-37 E5, I-62, D-696).
    """


class ValueTableLacksColumn(ContractError):
    """The table of values lacks a column that each row needs.

    The column is the name, or the scientific name of a species (UC-43 E7).
    """


class IdleDaysBelowOne(ContractError):
    """The days an assignment may stay silent are not a whole number of at least 1 (UC-07 E9)."""


class AnswerHoldsPersonOrVehicle(ContractError):
    """A current answer for the medium's sequence still holds a person or a vehicle.

    The mark therefore stays (UC-11 V5.2).
    """


class NothingToMeasure(ContractError):
    """No agreement can be measured on the scope.

    No sequence has answers from more than one person in annotation batches on the fields chosen
    (UC-09 E1).
    """


class ProposalNoLongerPending(ContractError):
    """The threat category proposal was answered after the person chose it.

    A rule version took the proposal in, or a coordinator rejected it (UC-37 E2, I-75).
    """


class IndividualFieldAlreadyExists(ContractError):
    """The organisation already has its one individual field.

    Another computer may have created the field while the person wrote hers (I-50).
    """


class FrameAlreadyBoxed(ContractError):
    """The receiving animal already holds the person's box on a frame that the act gives it.

    An animal has one box on a frame, so PACHA moves nothing and names the frames (UC-02 V7.4,
    D-440, D-442).

    Attributes:
        frames: The frames where both animals hold her box, in the camera's order.
    """

    def __init__(self, frames: tuple[FrameRef, ...]) -> None:
        """Keep the frames that refuse the act.

        The frames have no default, because every refusal names them (UC-02 V7.4, C10 of
        D-1066). The local API sends only the exception's name, so the window names the frames
        from the boxes it already shows; the frames serve the code that calls the service.

        Args:
            frames: The frames where both animals hold her box.
        """
        super().__init__(f"the receiving animal holds her box on {len(frames)} of the given frames")
        self.frames = frames
