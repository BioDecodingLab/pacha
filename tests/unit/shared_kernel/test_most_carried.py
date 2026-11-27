"""Unit and property tests of the rule that gives the name most files of a card carry (D-623).

The import's preview and Media's view of a camera's last card both use the rule, so a camera's
make, model and serial number read alike on both screens (UC-14 main.2, UC-12 V6.1).
"""

from collections import Counter

from hypothesis import given
from hypothesis import strategies as st

from pacha.shared_kernel.values import most_carried

# A few invented names and the files that name nothing, so that ties and gaps come often.
_NAMES = st.lists(st.one_of(st.none(), st.sampled_from(["ACME", "BUSHNELL", "Bushnell", "TR-1"])))


def test_the_name_that_most_files_carry_wins() -> None:
    names = ["BUSHNELL", None, "BUSHNELL", "ACME"]

    assert most_carried(names) == "BUSHNELL"


def test_a_tie_goes_to_the_name_that_sorts_first() -> None:
    # Three files name nothing, which outnumbers each name but counts for none.
    names = ["BUSHNELL", "ACME", None, "BUSHNELL", None, "ACME", None]

    assert most_carried(names) == "ACME"


def test_files_that_name_nothing_give_no_name() -> None:
    assert (most_carried([None, None]), most_carried([])) == (None, None)


def test_a_name_counts_as_the_file_writes_it() -> None:
    # The Field register compares names without case; the rule keeps each spelling apart.
    names = ["Bushnell", "BUSHNELL", "BUSHNELL"]

    assert most_carried(names) == "BUSHNELL"


@given(_NAMES.flatmap(lambda names: st.tuples(st.just(names), st.permutations(names))))
def test_the_order_of_the_files_changes_nothing(
    names_and_shuffled: tuple[list[str | None], list[str | None]],
) -> None:
    names, shuffled = names_and_shuffled

    assert most_carried(shuffled) == most_carried(names)


@given(_NAMES)
def test_the_name_given_is_one_that_no_other_name_outnumbers(names: list[str | None]) -> None:
    counts = Counter(name for name in names if name is not None)

    chosen = most_carried(names)

    if not counts:
        assert chosen is None
    else:
        assert chosen is not None
        assert counts[chosen] == max(counts.values())
        assert chosen == min(name for name, count in counts.items() if count == counts[chosen])
