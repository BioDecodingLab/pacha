"""Write the tables of each module's own SQLite file from the class diagrams (D-1057).

Run ``python -m tools.module_tables --design PATH`` after the class diagrams change. The
command writes tools/module_tables/design.json, the extract of the diagrams that the tests read,
then each module's generated ``tables.py``. After a change of the additions alone, or a merge,
``--extract`` writes the tables from the committed extract. The version of a module's tables
follows its statements, so no file keeps a number that two changes could both raise.
"""
