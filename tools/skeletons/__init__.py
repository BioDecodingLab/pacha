"""Write the skeletons of PACHA's operations, classes and types from the design files.

The generator reads the operations catalog, the bounded contexts, the design contracts, the
design class diagrams and the conceptual model. It writes each of the 668 operations as a
method of its module's service class, with the catalog's signature and its contract in its
docstring, and a body that raises NotImplementedError. Every later task then fills a body
instead of inventing an interface (D-1114).

The design files stay outside the repository, because they hold private material (C22 of
D-1066), so the generator takes their folder as an argument. Run it from the root of the
repository::

    python -m tools.skeletons --design ~/path/to/design

A file that someone changed after the generator wrote it stays as it is: the ledger
generated.json keeps the fingerprint of each file the generator wrote, and the generator
writes over a file only while the file still matches its fingerprint. The generator also
writes operations.json, the list of operations that the tests check the code against, so
the tests run where the design files are absent.
"""
