"""The table of ports and adapters names one adapter for every port of the module.

The core's start-up composes the module from this table, so a port without its adapter would
leave an operation without its outside service (C12 and C13 of D-1066).
"""

import dataclasses
import inspect
import typing

from pacha.shared_kernel.services import TrustedClock
from pacha.synchronisation import ports
from pacha.synchronisation.adapters import ADAPTERS, PortsAndAdapters


def _protocols_of_ports() -> set[type]:
    return {
        member
        for _, member in inspect.getmembers(ports, inspect.isclass)
        if member.__module__ == ports.__name__ and typing.Protocol in member.__bases__
    }


def test_every_port_has_one_field_in_the_table() -> None:
    hints = typing.get_type_hints(PortsAndAdapters)
    served = [typing.get_args(hints[field.name])[0] for field in dataclasses.fields(ADAPTERS)]

    assert sorted(served, key=str) == sorted(_protocols_of_ports() | {TrustedClock}, key=str)


def test_each_adapter_is_a_class_of_its_port() -> None:
    hints = typing.get_type_hints(PortsAndAdapters)

    for field in dataclasses.fields(ADAPTERS):
        port = typing.get_args(hints[field.name])[0]
        adapter = getattr(ADAPTERS, field.name)
        # The protocols are not runtime-checkable, so the test reads the adapter's own bases.
        assert port in adapter.__mro__, f"{adapter.__name__} does not serve {port.__name__}"
        assert adapter.__module__.startswith("pacha.synchronisation.adapters.")
