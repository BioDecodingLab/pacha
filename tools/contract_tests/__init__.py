"""Write one operation contract test per operation from the design contracts.

The generator reads one module's design contracts and writes, for each operation, a test file
that holds the contract's clauses as data and binds the shared checks of
tests/contracts/operations/contract.py to them. The tests exist before the code, report
pending while an operation keeps its skeleton body, and fail once a filled body breaks its
contract (D-1114, D-1119).

The design files stay outside the repository, because they hold private material (C22 of
D-1066), so the generator takes their folder as an argument. Run it from the repository's root
for one or more contracts files::

    python -m tools.contract_tests --design ~/path/to/design --module BC1a

Each module's folder holds only generated files: the generator writes the files that changed
and removes the test of an operation that the contracts no longer hold.
"""
