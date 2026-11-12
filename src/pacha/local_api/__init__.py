"""The local API: the one door between the Electron window and the Python core.

The local API answers only on the computer, over HTTP and WebSocket, and refuses every
request that lacks the key of the launch (ADR-0013, ADR-0025, D-1049, S9 of D-1061). The
API sits above the seven modules, and each address routes its call to the module that owns
the operation.
"""
