"""The contract tests of update_consensus_rule, an operation of Annotation.

A coordinator confirms new values of the consensus rule; the rule becomes a new signed version that
applies from its arrival. The generator tools/contract_tests wrote this file from the operation's
design contract, so a change of the contract reaches the file only through the generator; a coder's
pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation import errors
from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="update_consensus_rule",
    query=False,
    definitions=(
        Definition(
            "rule_in_force",
            ocl="consensusRules->any(r | r.replacedBy->isEmpty())",
            reads="own store",
        ),
        Definition(
            "the_organisation",
            ocl="PeopleView[coordinator].organisation",
            reads="BC2 view",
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
            "The version of the rule that the new one replaces exists (UC-37 main.3).",
            ocl="consensusRules->exists(r | r.number = replaces)",
            param="replaces",
        ),
        Clause.precondition(
            "P3",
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
            errors.RuleChangedMeanwhile,
            "Another coordinator changed the rule after the version she read (UC-37 E2, D-370).",
            ocl="rule_in_force.number <> replaces IMPLIES raise RuleChangedMeanwhile",
        ),
        Clause.exception(
            "X3",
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
        Clause.postcondition(
            "Q1",
            "A new version of the consensus rule exists.",
            ocl="new_rule.new_instance_of(ConsensusRule)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The version records when the coordinator signed it.",
            ocl="new_rule^set_signedAt(TrustedClock.now())",
            guard=None,
        ),
        Clause.postcondition(
            "Q3",
            (
                "The version takes its arrival time, the later of the two notary stamps of its "
                "record file or a coordinator's witness while no notary answers, from which it is "
                "in force (D-371, D-908)."
            ),
            ocl="new_rule^set_arrivedAt(CloudStamp.of(new_rule))",
            guard="the cloud store stamps the record on arrival (D-370)",
        ),
        Clause.postcondition(
            "Q4",
            "The version carries the confidence an ordinary field needs to become Final.",
            ocl="new_rule^set_ordinaryTarget(parameters.ordinary_target)",
            guard=None,
        ),
        Clause.postcondition(
            "Q5",
            "The version carries the confidence a sensitive species needs.",
            ocl="new_rule^set_sensitiveTarget(parameters.sensitive_target)",
            guard=None,
        ),
        Clause.postcondition(
            "Q6",
            "The version carries the reliability an annotator starts with.",
            ocl=(
                "new_rule^set_annotatorStartingReliability(parameters.annotator_starting_reliabilit"
                "y)"
            ),
            guard=None,
        ),
        Clause.postcondition(
            "Q7",
            "The version carries the reliability an expert or a specialist starts with.",
            ocl="new_rule^set_expertStartingReliability(parameters.expert_starting_reliability)",
            guard=None,
        ),
        Clause.postcondition(
            "Q8",
            "The version carries the people who must agree.",
            ocl="new_rule^set_minimumAgreeingPeople(parameters.minimum_agreeing_people)",
            guard=None,
        ),
        Clause.postcondition(
            "Q9",
            "The version carries the weight of an animal answer.",
            ocl="new_rule^set_animalAnswerWeight(parameters.animal_answer_weight)",
            guard=None,
        ),
        Clause.postcondition(
            "Q10",
            "The version carries the weight of a blank answer.",
            ocl="new_rule^set_blankAnswerWeight(parameters.blank_answer_weight)",
            guard=None,
        ),
        Clause.postcondition(
            "Q11",
            "The version carries the annotators who must answer blank.",
            ocl="new_rule^set_blankMinimumAnnotators(parameters.blank_minimum_annotators)",
            guard=None,
        ),
        Clause.postcondition(
            "Q12",
            "The version carries the detector's vote on a blank.",
            ocl="new_rule^set_detectorBlankWeight(parameters.detector_blank_weight)",
            guard=None,
        ),
        Clause.postcondition(
            "Q13",
            "The version carries the answers after which a field goes to the experts.",
            ocl="new_rule^set_answersBeforeExperts(parameters.answers_before_experts)",
            guard=None,
        ),
        Clause.postcondition(
            "Q14",
            "The version carries the experts a sensitive species needs.",
            ocl="new_rule^set_sensitiveSpeciesExperts(parameters.sensitive_species_experts)",
            guard=None,
        ),
        Clause.postcondition(
            "Q15",
            "The version carries the annotators beside one expert.",
            ocl="new_rule^set_annotatorsBesideOneExpert(parameters.annotators_beside_one_expert)",
            guard=None,
        ),
        Clause.postcondition(
            "Q16",
            "The version carries whether the individual field needs an expert.",
            ocl="new_rule^set_individualNeedsExpert(parameters.individual_needs_expert)",
            guard=None,
        ),
        Clause.postcondition(
            "Q17",
            "The version carries the share within which counts agree.",
            ocl="new_rule^set_countToleranceShare(parameters.count_tolerance_share)",
            guard=None,
        ),
        Clause.postcondition(
            "Q18",
            "The version carries the share of Final blanks drawn for the audit.",
            ocl="new_rule^set_blankAuditShare(parameters.blank_audit_share)",
            guard=None,
        ),
        Clause.postcondition(
            "Q19",
            "The version carries the line the audit models must pass.",
            ocl="new_rule^set_auditLine(parameters.audit_line)",
            guard=None,
        ),
        Clause.postcondition(
            "Q20",
            "The version carries the share of Final sequences drawn for the random check.",
            ocl="new_rule^set_randomCheckShare(parameters.random_check_share)",
            guard=None,
        ),
        Clause.postcondition(
            "Q21",
            "The version carries the overlap at which boxes match.",
            ocl="new_rule^set_boxMatchOverlap(parameters.box_match_overlap)",
            guard=None,
        ),
        Clause.postcondition(
            "Q22",
            "The version belongs to the organisation.",
            ocl="new_rule^add_organisation(the_organisation)",
            guard=None,
        ),
        Clause.postcondition(
            "Q23",
            "The version names the coordinator who signed it.",
            ocl="new_rule^add_signedBy(coordinator)",
            guard=None,
        ),
        Clause.postcondition(
            "Q24",
            "The version names the version it replaces.",
            ocl="new_rule^add_replaces(rule_in_force)",
            guard=None,
        ),
        Clause.postcondition(
            "Q25",
            "The version gives each number field its range and its tolerance.",
            ocl=(
                "parameters.number_field_limits->forAll(l | "
                "new_rule^add_numberFields(observationFields[l.field]) and "
                "new_rule.numberFieldSetting[observationFields[l.field]]^set_range(interval(l.range"
                "_low, "
                "l.range_high)) and "
                "new_rule.numberFieldSetting[observationFields[l.field]]^set_tolerance(l.tolerance)"
                ")"
            ),
            guard="the rule has number fields",
        ),
        Clause.postcondition(
            "Q26",
            "The version gives each restricted field the agreeing answers it needs.",
            ocl=(
                "parameters.restricted_field_agreements->forAll(a | "
                "new_rule^add_fields(observationFields[a.field]) and "
                "new_rule.fieldConsensusSetting[observationFields[a.field]]^set_agreeingAnswers(a.a"
                "greeing_answers))"
            ),
            guard="the rule has restricted fields",
        ),
        Clause.postcondition(
            "Q27",
            "The version gives each species group its accepted rank.",
            ocl=(
                "parameters.accepted_ranks->forAll(a | "
                "new_rule^add_speciesGroups(speciesGroups[a.species_group]) and "
                "new_rule.groupConsensusSetting[speciesGroups[a.species_group]]^set_acceptedRank(a."
                "rank))"
            ),
            guard=None,
        ),
        Clause.postcondition(
            "Q28",
            "The version gives each species its threat categories and its sensitive mark.",
            ocl=(
                "parameters.threat_categories->forAll(t | new_rule^add_species(species[t.species]) "
                "and new_rule.speciesConsensusSetting[species[t.species]]^set_iucnCategory(t.iucn) "
                "and "
                "new_rule.speciesConsensusSetting[species[t.species]]^set_nationalCategory(t.nation"
                "al) "
                "and "
                "new_rule.speciesConsensusSetting[species[t.species]]^set_sensitive(parameters.sens"
                "itive_species->includes(t.species)))"
            ),
            guard="the rule has species settings",
        ),
        Clause.postcondition(
            "Q29",
            "The version takes in each threat category proposal that the coordinator accepted.",
            ocl=(
                "parameters.accepted_proposals->forAll(p | "
                "new_rule^add_acceptedProposals(threatCategoryProposals[p]))"
            ),
            guard="she accepted proposals",
        ),
    ),
)

TestContract = CONTRACT.tests()
