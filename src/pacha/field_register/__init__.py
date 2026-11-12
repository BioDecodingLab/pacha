"""Field register (BC4): keeps the record of the field work.

The Field register holds cameras, stations, surveys and deployments, rebuilds deployments
from the visits logged in Epicollect5, and counts the sampling effort in trap-nights. The
module uses active records with Peewee behind a service layer (ADR-0014, D-1050).
"""
