"""Publication and analysis (BC6): reads the whole corpus at a chosen evidence level.

Publication and analysis computes the survey figures and publishes packages in Camtrap DP
and tables for camtrapR. The module's transaction scripts read the other modules' files
through DuckDB, opened read-only (ADR-0014, ADR-0021, D-1050, D-1057).
"""
