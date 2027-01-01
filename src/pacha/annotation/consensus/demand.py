"""What the consensus rule demands of a field's vote before the field becomes Final.

The general rule demands the ordinary target and three agreeing people, an expert counting as
two, and a sensitive species' species field also demands experts among those who agree (D-691,
D-741). An individual demands one expert among them (D-286). Each demand also counts the further
agreeing answers, annotators or experts, that would meet it, which limit the people of a batch
(D-541, D-545). The judgement of a field picks the demand of its case
(pacha.annotation.consensus.judgement).
"""

from dataclasses import dataclass

from pacha.annotation.consensus.rule import PEOPLE_OF_AN_EXPERT, Points, Standing


@dataclass(frozen=True)
class Mix:
    """One mix of further agreeing answers that would make a field Final (UC-16 main.2).

    Attributes:
        experts: The further agreeing experts or specialists.
        annotators: The further agreeing annotators beside them.
    """

    experts: int
    annotators: int


@dataclass(frozen=True)
class ExpertsDemand:
    """The experts that a field needs among those who agree on its leader.

    A sensitive species' species field needs them (D-741), and so does an individual (D-286).

    Attributes:
        experts: The agreeing experts that suffice alone; a specialist counts as one (D-786).
        annotators_beside_one_expert: The agreeing annotators that suffice beside one expert.
    """

    experts: int
    annotators_beside_one_expert: int

    def met_by(self, standing: Standing) -> bool:
        """Tell whether the experts and annotators who agree on the leader suffice.

        Args:
            standing: The standing of the field's vote.

        Returns:
            True with enough agreeing experts, or with one beside enough agreeing annotators.
        """
        beside = self.annotators_beside_one_expert
        return standing.experts >= self.experts or (
            standing.experts >= 1 and standing.annotators >= beside
        )

    def waits_for_expert(self, standing: Standing) -> bool:
        """Tell whether every mix of experts and annotators still needs one more expert.

        One expert beside enough annotators suffices, so once an expert or a specialist agrees
        on the leader, annotators can make the field Final beside her. The scenario of UC-16's
        main flow gives the expert's margay «a second expert or a specialist who answers margay,
        or two annotators who agree with her».

        Args:
            standing: The standing of the field's vote.

        Returns:
            True while fewer experts agree on the leader than the smaller mix needs.
        """
        return standing.experts < min(self.experts, 1)

    def takes_over(self, leader: Standing, agreed: int) -> bool:
        """Tell whether the field goes to the experts with the reason «Especie sensible».

        Once as many annotators as the rule asks beside one expert agree on the species, the
        field goes to the experts and waits there until an expert agrees (D-944, D-741). Those
        annotators still agree when later answers for other species lead the vote. A waived
        expert leaves no demand of experts, so such a field waits for the experts only once it
        becomes Final under the waiver (D-273).

        Args:
            leader: The standing of the field's leading option.
            agreed: The most annotators who have agreed on one species of the field.

        Returns:
            True while enough annotators agreed and too few experts agree on the leader.
        """
        enough = max(leader.annotators, agreed) >= self.annotators_beside_one_expert
        return enough and self.waits_for_expert(leader)


@dataclass(frozen=True)
class Demand:
    """What the rule demands of a standing for its field to become Final.

    Attributes:
        target: The lead the leader needs.
        minimum_people: The people who must agree on the leader, an expert counting as two.
        per_annotator: What one more agreeing annotator adds to the lead.
        per_expert: What one more agreeing expert or specialist adds to the lead.
        experts: The experts a sensitive species' species field or an individual needs, or None.
    """

    target: Points
    minimum_people: int
    per_annotator: Points
    per_expert: Points
    experts: ExpertsDemand | None = None

    def met_by(self, standing: Standing) -> bool:
        """Tell whether a standing meets the demand.

        Args:
            standing: The standing of one contest of the field.

        Returns:
            True at or above the target, with enough people and, where the demand names them,
            enough experts.
        """
        enough = standing.lead >= self.target and standing.people >= self.minimum_people
        return enough and (self.experts is None or self.experts.met_by(standing))

    def still_for(self, standing: Standing) -> int:
        """Count the further agreeing answers that would make a standing meet the demand.

        Without experts in the demand, the count is of annotators, each at her starting
        reliability. A sensitive species' species field cannot become Final on annotators
        alone, so its count takes the fewer of the two mixes that D-741 allows: enough experts,
        or one expert beside enough annotators. UC-16 main.2 shows the expert both: «an
        expert's and an annotator's, or two from experts».

        Args:
            standing: The standing of one contest of the field.

        Returns:
            The fewest further agreeing answers; 0 when the standing meets the demand already.
        """
        if self.experts is None:
            return self._annotators_short(standing.lead, standing.people)
        experts = self.experts
        mixes = {max(experts.experts - standing.experts, 0), max(1 - standing.experts, 0)}
        return min(self._answers_with(added, standing, experts) for added in mixes)

    def annotators_for(self, standing: Standing) -> int:
        """Count the further agreeing annotators that an annotation batch takes for a standing.

        Without experts in the demand, the annotators alone make the field Final. A sensitive
        species' species field goes to the experts once as many annotators as the rule asks
        beside one expert agree on its leader, whatever its lead, and takes no annotator until
        an expert agrees (D-944). By the rule's defaults that is two annotators, as UC-07 step 3
        says. Once an expert or a specialist agrees, annotators may make it Final beside her
        (D-741).

        Args:
            standing: The standing of one contest of the field.

        Returns:
            The annotators; 0 when the standing needs only experts or nothing more.
        """
        experts = self.experts
        if experts is None:
            return self._annotators_short(standing.lead, standing.people)
        if experts.waits_for_expert(standing):
            return max(experts.annotators_beside_one_expert - standing.annotators, 0)
        return self._answers_with(0, standing, experts)

    def experts_for(self, standing: Standing) -> int:
        """Count the further agreeing experts that would make a standing meet the demand.

        A review batch takes experts and specialists, and a specialist's answer weighs as an
        expert's (D-511, D-545). Each further expert adds her points to the lead and counts as
        two agreeing people, as D-691 counts an expert and D-990 a specialist. A sensitive
        species' species field also needs its experts among those who agree: one beside enough
        annotators, or all that the rule asks (D-741).

        Args:
            standing: The standing of one contest of the field.

        Returns:
            The experts; 0 when the standing meets the demand already.
        """
        needed = max(
            answers_for(self.target - standing.lead, self.per_expert),
            answers_for(self.minimum_people - standing.people, PEOPLE_OF_AN_EXPERT),
        )
        if self.experts is None:
            return needed
        experts = self.experts
        beside = standing.annotators >= experts.annotators_beside_one_expert
        wanted = min(experts.experts, 1) if beside else experts.experts
        return max(needed, wanted - standing.experts)

    def mixes_for(self, standing: Standing, *, annotators: int, experts: int) -> tuple[Mix, ...]:
        """List the mixes of further agreeing answers that would make a standing meet the demand.

        Without experts in the demand, annotators alone or experts alone suffice, so there are
        up to two mixes. A sensitive species' species field also needs its experts, so each mix
        names the experts it adds and the annotators beside them, as ``still_for`` counts them:
        «an expert's and an annotator's, or two from experts» (UC-16 main.2, D-741).

        Args:
            standing: The standing of the neediest contest of the field.
            annotators: The annotators that an annotation batch takes; 0 while the field waits
                for an expert, whose answer alone ends the hold (D-246).
            experts: The experts that a review batch takes, at least one.

        Returns:
            The mixes, the fewest experts first; never empty.
        """
        if self.experts is None:
            alone = Mix(experts=experts, annotators=0)
            return (Mix(experts=0, annotators=annotators), alone) if annotators else (alone,)
        demanded = self.experts
        added = sorted({max(demanded.experts - standing.experts, 0), max(1 - standing.experts, 0)})
        return tuple(
            Mix(experts=each, annotators=self._answers_with(each, standing, demanded) - each)
            for each in added
        )

    def _annotators_short(self, lead: Points, people: int) -> int:
        return max(
            answers_for(self.target - lead, self.per_annotator), self.minimum_people - people
        )

    def _answers_with(self, added: int, standing: Standing, experts: ExpertsDemand) -> int:
        # The added experts agree too, so at least one expert agrees in either mix.
        lead = Points(standing.lead + added * self.per_expert)
        people = standing.people + PEOPLE_OF_AN_EXPERT * added
        beside = 0
        if standing.experts + added < experts.experts:
            beside = experts.annotators_beside_one_expert - standing.annotators
        return added + max(self._annotators_short(lead, people), beside)


def answers_for(missing: int, per_answer: int) -> int:
    """Count the answers that make up what is missing, each worth the same.

    Args:
        missing: The points short of a lead, or the people short of a minimum.
        per_answer: What one more agreeing answer adds.

    Returns:
        The fewest answers; 0 when nothing is missing.
    """
    # Integer division rounded up, so no floating point decides the count. The share is the
    # points of one answer for a lead, or the people of one answer for a minimum of people.
    return -(-max(0, missing) // per_answer)
