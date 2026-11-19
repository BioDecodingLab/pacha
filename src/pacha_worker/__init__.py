"""The models worker: a process of its own that runs models from job sheets.

The core starts the worker when a job arrives and stops it when none waits (S9 of D-1061). The
worker reads job sheets from its standard input and writes its results to its standard output,
one message of strict JSON per line (D-1050). It reads media files and weights, never opens a
database, and leaves every record to the core (D-1058, S10 of D-1061). The installer carries the
worker with ONNX Runtime only (C49 of D-1075).
"""

import os
from typing import Final

TELEMETRY_SWITCH: Final = "ORT_DISABLE_TELEMETRY"
"""The variable that keeps ONNX Runtime's telemetry off when it is set before the library loads."""

# ONNX Runtime 1.32 starts Microsoft's telemetry unless this variable is set before the library
# loads: the telemetry keeps a SQLite store in the user's cache folder and sends usage events.
# The worker opens no database and sends nothing off the computer (D-1058), and this package's
# own module runs before any of its modules imports ONNX Runtime, so the switch is set here.
os.environ[TELEMETRY_SWITCH] = "1"
