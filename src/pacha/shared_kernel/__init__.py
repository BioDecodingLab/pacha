"""The shared kernel: the contracts that cross the boundaries between modules.

The kernel holds the typed identifiers, the record envelope, the verdict and the data
structures of the read-only views, as Pydantic models in strict mode (ADR-0002, D-1038,
D-1050). Every module may import the kernel, and the kernel imports no module. A module
never imports another module's code and reads another module's file only through a view,
opened read-only (ADR-0021, D-1057).
"""
