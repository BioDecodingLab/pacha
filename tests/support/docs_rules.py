"""The decision history and the sentences that the tests of the writing rules share."""

from tools.docs_rules import DecisionIndex, read_decisions

DECISIONS = """# Decision history

## Phase 1.1: the business model, August to September 2026

The following decisions of Phase 1.1 still govern the software:

| Decision | What it decided | Why |
| --- | --- | --- |
| D-032, D-033 | The research is the source. | The project needs software. |

## Rules of the code

The following decisions of Phase 5 govern every change to the code:

| Decision | What it decided | Why |
| --- | --- | --- |
| D-1063 | Every comment states its reason. | A developer reads only the code. |
| D-1066 | Twenty points. | Each applies one chapter. |
"""
PHASE_ONE = "phase-11-the-business-model-august-to-september-2026"
RULES = "rules-of-the-code"
INDEX: DecisionIndex = read_decisions(DECISIONS)


def paragraph(sentences: int) -> str:
    """Write a paragraph of the given number of short sentences.

    Args:
        sentences: How many sentences the paragraph holds.

    Returns:
        The sentences, each of a different length, joined by single spaces.
    """
    return " ".join(f"Sentence {'x' * number}." for number in range(1, sentences + 1))
