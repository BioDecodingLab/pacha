"""The base of the kernel's Pydantic models: frozen, strict and closed.

Pydantic 2 in strict mode checks the data at every boundary of PACHA (D-1047), so a
model refuses a value of the wrong type instead of converting it. A frozen model is a value:
nobody changes it after it is made, and it can sit in a set (C8 of D-1066).
"""

from pydantic import BaseModel, ConfigDict


class FrozenModel(BaseModel):
    """A frozen, strict Pydantic model that refuses unknown fields."""

    model_config = ConfigDict(strict=True, frozen=True, extra="forbid")
