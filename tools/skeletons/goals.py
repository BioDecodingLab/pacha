"""Keep from a contract's goal only the facts that the operation's summary leaves out.

An operation's docstring opens with the catalog's first sentence, and the contract's goal
states the same act again, often from its actor's side: «The coordinator creates a survey
with its name, period, design and contributors.» The writing directive, binding on every
docstring (D-1063), forbids a rehash (channel 2, rule 7). The goal therefore first loses its
actor, which lets its verb open it as a summary's verb does. The goal's words are then
compared with those of the summary, its rest and the contract's sections, without articles,
pronouns, hyphens or word endings, under the following rules:

1. A goal that adds no word to the docstring leaves it.
2. A goal that holds every word of the summary and opens with the summary's verb takes the
   summary's place, unless it names its dropped actor by a pronoun.
3. A clause of the goal, between semicolons, that adds no word leaves. The other clauses stay
   when none opens with a pronoun and none holds a pronoun whose noun may have left with a
   dropped clause.
4. A goal that still shares one word in four with the summary takes the text that goals.json
   gives it, which states only the facts that the goal adds. The command names each such goal
   that lacks its text and writes nothing.
"""

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from tools.skeletons.tables import TextTable

GOALS: Final = Path(__file__).resolve().parent / "goals.json"

# The actors that open the contracts' goals, such as «The ML practitioner» or «An expert or a
# coordinator». A verb in the third person must follow, so the words dropped are the subject.
_ACTOR: Final = re.compile(
    r"^(?:(?:The|An?) (?:ML practitioner|coordinator|person|expert|annotator|member|founder"
    r"|author|invited person)(?: or an? (?:coordinator|expert|specialist))?|PACHA) "
    r"(?=[a-z]+s\b)",
)
# Words that carry no fact of their own: articles, prepositions, conjunctions and pronouns.
# «No», «not» and «only» stay, since each changes what a sentence states.
_FILLER: Final = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "been",
        "but",
        "by",
        "each",
        "every",
        "for",
        "from",
        "he",
        "her",
        "hers",
        "herself",
        "him",
        "himself",
        "his",
        "if",
        "in",
        "into",
        "is",
        "it",
        "its",
        "itself",
        "of",
        "on",
        "or",
        "own",
        "she",
        "so",
        "than",
        "that",
        "the",
        "their",
        "them",
        "then",
        "these",
        "they",
        "this",
        "those",
        "to",
        "was",
        "were",
        "when",
        "whether",
        "which",
        "while",
        "who",
        "whom",
        "whose",
        "with",
    }
)
# A pronoun that names the actor, which a goal loses when its verb opens it.
_PERSONAL: Final = frozenset(
    {"he", "her", "hers", "herself", "him", "himself", "his", "itself", "she"},
)
# A pronoun that refers back to a noun, which may sit in a clause that leaves.
_BACK_PRONOUNS: Final = _PERSONAL | {"it", "its", "their", "them", "they"}
_OPENING_PRONOUNS: Final = _BACK_PRONOUNS | {"this"}
# The endings that one word takes in the design texts, removed in this order, so «counts»,
# «counting» and «counted» compare as one word, and «categories» as «category».
_ENDINGS: Final = (("ies", "y"), ("ing", ""), ("ed", ""), ("es", ""), ("s", ""), ("e", ""))
_SHORTEST_STEM: Final = 3
_MOST_SHARED: Final = 0.25
"""The share of a goal's words in its summary from which the goal reads as a rehash.

From this share on, a person writes in goals.json what the goal adds; below it, the goal
states other facts and stays whole.
"""


def _stem(word: str) -> str:
    for ending, replacement in _ENDINGS:
        if word.endswith(ending) and len(word) - len(ending) >= _SHORTEST_STEM:
            return word[: -len(ending)] + replacement
    return word


def words_of(text: str) -> frozenset[str]:
    """Give the words of a text that carry facts, each reduced to its stem.

    Args:
        text: A sentence or a clause.

    Returns:
        The stems, without articles, prepositions, conjunctions or pronouns, and with
        possessives and hyphens read as plain words.
    """
    folded = unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode()
    folded = re.sub(r"'s?\b", "", folded).replace("-", " ")
    return frozenset(_stem(w) for w in re.findall(r"[a-z0-9_]+", folded) if w not in _FILLER)


def without_actor(goal: str) -> tuple[str, bool]:
    """Drop the actor that opens a goal, so its verb opens it as a summary's verb does.

    Args:
        goal: The goal, such as «The coordinator creates a survey».

    Returns:
        The goal without its actor, such as «Creates a survey», and whether it had one.
    """
    found = _ACTOR.match(goal)
    if found is None:
        return goal, False
    rest = goal[found.end() :]
    return f"{rest[0].upper()}{rest[1:]}", True


def _first_word(text: str) -> str:
    return text.split(" ", 1)[0].lower()


def _share(text: str, known: frozenset[str]) -> float:
    """Give the share of a text's words that the summary already holds, its actor aside."""
    found = words_of(without_actor(text)[0])
    return len(found & known) / len(found) if found else 1.0


def _holds(text: str, pronouns: frozenset[str]) -> bool:
    return bool(set(re.findall(r"[a-z]+", text.lower())) & pronouns)


def _new_clauses(goal: str, known: frozenset[str]) -> str | None:
    """Keep the clauses of a goal that add a word, or give None when they cannot stand alone.

    The first clause is compared without its actor and kept with it, so a kept clause reads
    as a whole sentence. None also comes when no clause leaves, or when a kept clause opens
    with a pronoun or holds one whose noun may sit in a clause that left.
    """
    clauses = goal.rstrip(".").split("; ")
    kept: list[str] = []
    seen = set(known)
    for index, clause in enumerate(clauses):
        found = words_of(without_actor(clause)[0] if index == 0 else clause)
        if found <= seen:
            continue
        kept.append(clause)
        seen |= found
    if not kept or len(kept) == len(clauses) or _first_word(kept[0]) in _OPENING_PRONOUNS:
        return None
    text = "; ".join(kept)
    if _holds(text, _BACK_PRONOUNS):
        return None
    return f"{text[0].upper()}{text[1:]}."


@dataclass(frozen=True, slots=True)
class Statement:
    """What an operation's docstring states before its use-case steps.

    Attributes:
        summary: The sentence that opens the docstring.
        goal: The paragraph that the goal adds, or an empty text when it adds nothing.
    """

    summary: str
    goal: str


class GoalTable(TextTable):
    """The texts written by hand for the goals that repeat part of their summary.

    Each text, kept under its goal, states only the facts that the goal adds; an empty text
    means that the goal adds no fact that the docstring lacks.
    """

    def statement(self, summary: str, rest: str, goal: str, sections: str) -> Statement:
        """Merge an operation's summary with its contract's goal, stating each fact once.

        Args:
            summary: The catalog's first sentence of the operation.
            rest: The rest that summaries.json adds to that sentence, if any.
            goal: The contract's goal, as one sentence.
            sections: The texts of the docstring's sections: the contract's conditions,
                outcomes, effects, records and the origins of its result's fields.

        Returns:
            The summary to open the docstring and what the goal adds to it.
        """
        known = words_of(f"{summary} {rest}")
        stated = known | words_of(sections)
        bare, had_actor = without_actor(goal)
        found = words_of(bare)
        if found <= stated:
            return Statement(summary, "")
        same_verb = _first_word(bare) == _first_word(summary)
        names_actor = had_actor and _holds(bare, _PERSONAL)
        if same_verb and words_of(summary) <= found and not names_actor:
            return Statement(bare, "")
        kept = _new_clauses(goal, stated)
        text = goal if kept is None else kept
        if _share(text, known) < _MOST_SHARED:
            return Statement(summary, text)
        written = self.texts.get(goal)
        if written is None:
            self.missing.add(goal)
            return Statement(summary, text)
        self.used.add(goal)
        return Statement(summary, written)


TABLE: Final = GoalTable.load(GOALS)
"""The table that every operation's docstring of a run reads; the command reports what it misses."""
