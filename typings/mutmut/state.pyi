# The part of mutmut 3.8.1's state that its timing fills and tools/mutation_run.py merges.

from collections import defaultdict

class MutmutState:
    duration_by_test: defaultdict[str, float]
    tests_by_mangled_function_name: defaultdict[str, set[str]]
    function_dependencies: defaultdict[str, set[str]]

def state() -> MutmutState: ...
