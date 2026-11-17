"""Write the tables of each module's own SQLite file from the class diagrams (D-1057).

Run ``python -m tools.module_tables --design PATH`` after the class diagrams change. The
command writes tools/module_tables/design.json, the extract of the diagrams that the tests read,
then each module's generated ``tables.py``, and raises a module's version only when its tables
change.
"""
