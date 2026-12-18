# The part of networkx that PACHA uses, since networkx ships no type information (D-1063). The box
# score of Annotation pairs left-over tracks with its maximum matching (UC-09 main.2). A name that
# the code starts to use joins this stub first.

from collections.abc import Hashable, Iterable

# An undirected graph, built here from its edges alone.
class Graph:
    # Adds each pair of nodes as an edge, and the nodes that the pairs name.
    def add_edges_from(self, ebunch_to_add: Iterable[tuple[Hashable, Hashable]]) -> None: ...

# The edges of a largest matching, none of them sharing a node. With maxcardinality, it holds as
# many edges as any matching can.
def max_weight_matching(
    graph: Graph, /, maxcardinality: bool = False, weight: str = "weight"
) -> set[tuple[Hashable, Hashable]]: ...
